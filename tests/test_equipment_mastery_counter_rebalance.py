"""Unit and reference-archive checks for Feature 03.19: Mastery / Counter-attack rebalance."""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import PatchOptions
from core.equipment_flat_rebalance import FLAT_TARGETS
from core.equipment_mastery_counter_rebalance import (
    EXPECTED_BUNDLES,
    EXPECTED_ROW_SPEC,
    MASTERY_COUNTER_TARGETS,
    SKILLEFFECT_PATH_RE,
    _mutate_effect_rows,
    inspect_equipment_mastery_counter_rebalance_assets,
    prepare_equipment_mastery_counter_rebalance_assets,
)

SUFFIXES = ["", "chinese", "english", "german", "japanese", "spanish", "thai", "vietnamese"]


def _effect_path(locale: str) -> str:
    return f"files/Resources/datatable/skilleffecttable{locale}.unity3d"


def _stock_effect_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for effect_id, (stock, _target, stock_cap, _target_cap) in MASTERY_COUNTER_TARGETS.items():
        effect_type, kind, value_type = EXPECTED_ROW_SPEC[effect_id]
        rows.append(
            {
                "_skillEffectId": effect_id,
                "_skillEffectType": effect_type,
                "_parameterKind": kind,
                "_effectValueType": value_type,
                "_effectValue": stock,
                "_maxParameterValue": stock_cap,
                "_effectValueFactor": 0.0,
                "_effectName": "flat row",
            }
        )
    rows.append(
        {"_skillEffectId": 99999999, "_skillEffectType": 0, "_maxParameterValue": -1.0}
    )
    return rows


def test_flat_rows_are_scaled_and_the_mastery_cap_is_raised() -> None:
    rows = _stock_effect_rows()
    changed = _mutate_effect_rows(rows, _effect_path("english"))
    by_id = {row["_skillEffectId"]: row for row in rows}
    for effect_id, (_stock, target, _stock_cap, target_cap) in MASTERY_COUNTER_TARGETS.items():
        assert by_id[effect_id]["_effectValue"] == pytest.approx(target, rel=1e-6)
        assert by_id[effect_id]["_maxParameterValue"] == pytest.approx(target_cap, rel=1e-6)
    assert changed == len(MASTERY_COUNTER_TARGETS) + 1  # every row plus the Mastery cap
    # Requested base-50 examples.
    assert by_id[152080405]["_effectValue"] == pytest.approx(0.01)  # 80 -> 96 -> 100
    assert by_id[152080406]["_effectValue"] == pytest.approx(0.015)  # 120 -> 144 -> 150
    assert by_id[153096311]["_effectValue"] == pytest.approx(0.325)  # 2,150 -> 3,225 -> 3,250
    assert by_id[152080407]["_effectValue"] == pytest.approx(0.07)  # 560 -> 672 -> 700
    assert by_id[152047652]["_maxParameterValue"] == pytest.approx(0.15)  # cap 1,000 -> 1,500
    assert by_id[152047700]["_effectValue"] == pytest.approx(1.0)  # shared 6★ row 5,000 -> 10,000
    assert by_id[156242019]["_effectValue"] == pytest.approx(-3.8)  # -19,000 -> -38,000


def test_every_target_and_cap_is_rounded_up_to_base_50() -> None:
    def assert_base_50(value: float) -> None:
        shown = value * 10000.0  # all 27 rows are value type 4
        assert abs(shown / 50.0 - round(shown / 50.0)) < 1e-4, (value, shown)

    for _stock, target, stock_cap, target_cap in MASTERY_COUNTER_TARGETS.values():
        assert_base_50(target)
        if stock_cap >= 0:
            assert_base_50(target_cap)
        else:
            assert target_cap == -1.0


def test_effect_mutation_is_idempotent() -> None:
    rows = _stock_effect_rows()
    _mutate_effect_rows(rows, _effect_path("english"))
    snapshot = copy.deepcopy(rows)
    assert _mutate_effect_rows(rows, _effect_path("english")) == 0
    assert rows == snapshot


def test_shared_row_serves_three_six_star_sets_without_clones() -> None:
    row = MASTERY_COUNTER_TARGETS[152047700]
    assert row == (0.5, 1.0, -1.0, -1.0)
    # 03.18 and 03.19 must not overlap: the three families are a disjoint follow-up.
    assert set(MASTERY_COUNTER_TARGETS).isdisjoint(FLAT_TARGETS)
    assert {spec[0] for spec in EXPECTED_ROW_SPEC.values()} == {83, 85, 90}
    assert len(MASTERY_COUNTER_TARGETS) == 27
    assert sum(1 for _s, _t, cap, _tc in MASTERY_COUNTER_TARGETS.values() if cap >= 0) == 1


@pytest.mark.parametrize(
    "mutation",
    [
        lambda rows: rows[0].update(_effectValue=123.0),
        lambda rows: rows.pop(0),
        lambda rows: rows[0].update(_skillEffectType=58),
        lambda rows: rows[0].update(_parameterKind=0),
        lambda rows: rows[0].update(_effectValueType=2),
        lambda rows: rows[0].update(_maxParameterValue=9.0),
        lambda rows: rows[-2].update(_maxParameterValue=5.0),
    ],
)
def test_effect_mutation_rejects_unexpected_baselines(mutation: Any) -> None:
    rows = _stock_effect_rows()
    mutation(rows)
    with pytest.raises(
        ValueError,
        match="unexpected|appears|missing|grew a cap|no longer a supported flat row",
    ):
        _mutate_effect_rows(rows, _effect_path("english"))


def test_bundle_pattern_matches_only_the_eight_localized_tables() -> None:
    for suffix in SUFFIXES:
        assert SKILLEFFECT_PATH_RE.fullmatch(_effect_path(suffix))
    assert not SKILLEFFECT_PATH_RE.fullmatch(_effect_path("english") + ".bak")
    assert not SKILLEFFECT_PATH_RE.fullmatch(
        "files/Resources/datatable/skilldataenglish.unity3d"
    )
    assert EXPECTED_BUNDLES == 8


def test_wiring_requests_the_resource_archive_and_the_inspector_key() -> None:
    from core.apk_tooling import needs_resource_archive_patch
    from core.patch_inspector import expected_feature_keys

    options = PatchOptions(equipment_mastery_counter_rebalance=True)
    assert needs_resource_archive_patch(options) is True
    keys = expected_feature_keys(options)
    assert keys["equipment_mastery_counter_rebalance"] == (
        "Equipment Mastery & Counter-Attack Flat Rebalance (×2, base-50 rounding)"
    )
    assert needs_resource_archive_patch(PatchOptions()) is False


def test_inspector_rejects_an_archive_without_the_target_bundles() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("files/Resources/datatable/skilldata.unity3d", b"placeholder")
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_equipment_mastery_counter_rebalance_assets(archive)
    assert not active
    assert "skilleffecttable" in details


@pytest.mark.integration
def test_reference_archive_round_trip_and_idempotence(reference_apk: Path) -> None:
    with zipfile.ZipFile(reference_apk) as apk:
        raw = apk.read("assets/fwt_resources_v1.zip")

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        active, details = inspect_equipment_mastery_counter_rebalance_assets(archive)
        assert not active, details
        patched = prepare_equipment_mastery_counter_rebalance_assets(archive)
        assert len(patched) == 8

    patched_buffer = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(raw)) as source,
        zipfile.ZipFile(patched_buffer, "w") as target,
    ):
        for info in source.infolist():
            target.writestr(info, patched.get(info.filename, source.read(info.filename)))

    with zipfile.ZipFile(io.BytesIO(patched_buffer.getvalue())) as archive:
        active, details = inspect_equipment_mastery_counter_rebalance_assets(archive)
        assert active, details
        assert prepare_equipment_mastery_counter_rebalance_assets(archive) == {}
