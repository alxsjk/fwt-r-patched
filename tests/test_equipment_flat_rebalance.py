"""Unit and reference-archive checks for Feature 03.18: equipment set flat rebalance."""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import PatchOptions
from core.equipment_flat_rebalance import (
    ABSENT_ROWS,
    EXPECTED_BUNDLES,
    EXPECTED_ROW_SPEC,
    FLAT_CLONES,
    FLAT_TARGETS,
    SKILL_REPOINTS,
    SKILLDATA_PATH_RE,
    SKILLEFFECT_PATH_RE,
    STOCK_BOUND_SKILLS,
    TOOLTIP_LITERALS,
    _literal_pattern,
    _mutate_effect_rows,
    _mutate_skill_rows,
    _rewrite_tooltip,
    inspect_equipment_flat_rebalance_assets,
    prepare_equipment_flat_rebalance_assets,
)

SUFFIXES = ["", "chinese", "english", "german", "japanese", "spanish", "thai", "vietnamese"]


def _effect_path(locale: str) -> str:
    return f"files/Resources/datatable/skilleffecttable{locale}.unity3d"


def _skill_path(locale: str) -> str:
    return f"files/Resources/datatable/skilldata{locale}.unity3d"


def _stock_effect_rows(locale: str = "english") -> list[dict[str, Any]]:
    absent = ABSENT_ROWS.get(locale, frozenset())
    rows: list[dict[str, Any]] = []
    for effect_id, (stock, _target, stock_cap, _target_cap) in FLAT_TARGETS.items():
        if effect_id in absent:
            continue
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


def _english_tooltips() -> dict[int, str]:
    return {
        12587074: (
            "Increases Attack by [41FF3A]{0}[FFFFFF] (up to 1,000) for "
            "[00D4FF]every[FFFFFF] tile it travels@1-3"
        ),
        12597286: (
            "Increases Dodge by [41FF3A]{0}[FFFFFF] for every enemy in a 1-tile range "
            "(up to [41FF3A]3,200[FFFFFF])@1-3"
        ),
    }


def _stock_skill_rows(*, placeholders: bool = False) -> list[dict[str, Any]]:
    tips = _english_tooltips()
    rows: list[dict[str, Any]] = []
    skill_ids: set[int] = set(SKILL_REPOINTS) | set(STOCK_BOUND_SKILLS) | set(TOOLTIP_LITERALS)
    for skill_id in sorted(skill_ids):
        row: dict[str, Any] = {
            "_skillId": skill_id,
            "_effect01": -1,
            "_effect02": -1,
            "_effect03": -1,
            "_effect04": -1,
            "_tooltip": "-1" if placeholders else tips.get(skill_id, "-1"),
        }
        for fields in SKILL_REPOINTS.get(skill_id, {}).items():
            row[fields[0]] = fields[1][0]
        for field, effect_id in STOCK_BOUND_SKILLS.get(skill_id, {}).items():
            row[field] = effect_id
        rows.append(row)
    return rows


def _skill(rows: list[dict[str, Any]], skill_id: int) -> dict[str, Any]:
    return next(row for row in rows if row["_skillId"] == skill_id)


def test_flat_rows_are_scaled_with_their_caps_and_clones_created() -> None:
    rows = _stock_effect_rows()
    changed = _mutate_effect_rows(rows, _effect_path("english"))
    by_id = {row["_skillEffectId"]: row for row in rows}
    for effect_id in (154145088, 155193478):
        assert effect_id not in FLAT_TARGETS  # 03.17 owns these two rows
    for effect_id, (_stock, target, _stock_cap, target_cap) in FLAT_TARGETS.items():
        assert by_id[effect_id]["_effectValue"] == pytest.approx(target, rel=1e-6)
        assert by_id[effect_id]["_maxParameterValue"] == pytest.approx(target_cap, rel=1e-6)
    for clone_id, (source_id, target, target_cap) in FLAT_CLONES.items():
        assert by_id[clone_id]["_effectValue"] == pytest.approx(target, rel=1e-6)
        assert by_id[clone_id]["_maxParameterValue"] == pytest.approx(target_cap, rel=1e-6)
        assert by_id[clone_id]["_skillEffectType"] == by_id[source_id]["_skillEffectType"]
    noop = sum(
        1
        for stock, target, _stock_cap, _target_cap in FLAT_TARGETS.values()
        if abs(stock - target) < 1e-6
    )
    capped_changed = sum(
        1
        for _stock, _target, stock_cap, target_cap in FLAT_TARGETS.values()
        if stock_cap >= 0 and abs(stock_cap - target_cap) >= 1e-6
    )
    assert changed == len(FLAT_TARGETS) - noop + capped_changed + len(FLAT_CLONES)
    assert by_id[152047703]["_effectValue"] == pytest.approx(4700.0)
    assert by_id[152047703]["_maxParameterValue"] == pytest.approx(46900.0)
    assert by_id[154144818]["_effectValue"] == pytest.approx(58700.0)
    assert by_id[158928897]["_effectValue"] == pytest.approx(126600.0)


def test_every_target_and_cap_is_rounded_up_to_its_base() -> None:
    def display(value: float, value_type: int) -> float:
        return value * 10000.0 if value_type == 4 else value

    def uses_base_10(effect_id: int) -> bool:
        effect_type, kind, _value_type = EXPECTED_ROW_SPEC[effect_id]
        return effect_type in (47, 88) or (effect_type == 56 and kind == 1)

    def assert_base(value: float, value_type: int, step: float) -> None:
        shown = display(value, value_type)
        assert abs(shown / step - round(shown / step)) < 1e-4, (value, value_type, step)

    for effect_id, (_stock, target, stock_cap, target_cap) in FLAT_TARGETS.items():
        value_type = EXPECTED_ROW_SPEC[effect_id][2]
        step = 10.0 if uses_base_10(effect_id) else 50.0
        assert_base(target, value_type, step)
        if stock_cap >= 0:
            assert_base(target_cap, value_type, step)
    for _clone_id, (source_id, target, target_cap) in FLAT_CLONES.items():
        value_type = EXPECTED_ROW_SPEC[source_id][2]
        step = 10.0 if uses_base_10(source_id) else 50.0
        assert_base(target, value_type, step)
        if target_cap >= 0:
            assert_base(target_cap, value_type, step)

    # Requested examples from issue #21.
    assert FLAT_TARGETS[151130113][1] == pytest.approx(11900.0)  # 11,887.50 -> 11,900
    assert FLAT_TARGETS[152047703][1] == pytest.approx(4700.0)  # 4,687.50 -> 4,700
    assert FLAT_TARGETS[152047703][3] == pytest.approx(46900.0)  # cap 46,875 -> 46,900
    assert FLAT_TARGETS[152080416][1] == pytest.approx(5950.0)  # 5,943.75 -> 5,950

    # Flat MP and MP regen use base 10, not base 50.
    assert FLAT_TARGETS[152047718][1] == pytest.approx(60.0)  # 56.25 -> 60 (not 100)
    assert FLAT_TARGETS[152080387][1] == pytest.approx(20.0)  # 10.80 -> 20
    assert FLAT_TARGETS[134221849][1] == pytest.approx(20.0)  # 18 -> 20
    assert FLAT_TARGETS[25759748][1] == pytest.approx(80.0)  # 75 -> 80
    assert FLAT_TARGETS[154145152][1] == pytest.approx(30.0)  # MP regen 20.25 -> 30
    assert FLAT_TARGETS[160703575][1] == pytest.approx(210.0)  # MP regen 210 stays
    assert FLAT_TARGETS[156241959][1] == pytest.approx(10.0)  # Mantra 9 -> 10
    assert FLAT_TARGETS[156241959][3] == pytest.approx(90.0)  # cap 90 stays
    assert FLAT_CLONES[161026103][1] == pytest.approx(30.0)  # shared MP clone 25.2 -> 30


def test_effect_mutation_is_idempotent() -> None:
    rows = _stock_effect_rows()
    _mutate_effect_rows(rows, _effect_path("english"))
    snapshot = copy.deepcopy(rows)
    assert _mutate_effect_rows(rows, _effect_path("english")) == 0
    assert rows == snapshot


@pytest.mark.parametrize(
    "mutation",
    [
        lambda rows: rows[0].update(_effectValue=123.0),
        lambda rows: rows.pop(0),
        lambda rows: rows[0].update(_skillEffectType=58),
        lambda rows: rows[0].update(_maxParameterValue=9.0),
        lambda rows: [row.update(_maxParameterValue=5.0) for row in rows[:400]
                      if row.get("_maxParameterValue") == -1.0][:1],
    ],
)
def test_effect_mutation_rejects_unexpected_baselines(mutation: Any) -> None:
    rows = _stock_effect_rows()
    mutation(rows)
    with pytest.raises(
        ValueError, match="unexpected|appears|missing|shape|grew a cap|supported flat row"
    ):
        _mutate_effect_rows(rows, _effect_path("english"))


def test_sparse_locales_may_ship_without_the_absent_rows() -> None:
    for locale in ("german", "spanish", "thai", "vietnamese"):
        rows = _stock_effect_rows(locale)
        assert len(rows) < len(FLAT_TARGETS) + 1
        changed = _mutate_effect_rows(rows, _effect_path(locale))
        assert changed > 0
    # A row that exists in English must not be silently dropped there.
    rows = [row for row in _stock_effect_rows() if row["_skillEffectId"] != 152047703]
    with pytest.raises(ValueError, match="missing"):
        _mutate_effect_rows(rows, _effect_path("english"))


def test_skill_rows_repoint_and_rewrite_the_hardcoded_caps() -> None:
    rows = _stock_skill_rows()
    changed = _mutate_skill_rows(rows, _skill_path("english"))
    by_id = {row["_skillId"]: row for row in rows}
    for skill_id, repoints in SKILL_REPOINTS.items():
        for field, (_stock, clone) in repoints.items():
            assert by_id[skill_id][field] == clone
    for skill_id, fields in STOCK_BOUND_SKILLS.items():
        for field, expected in fields.items():
            assert by_id[skill_id][field] == expected
    assert "up to 46,900" in by_id[12587074]["_tooltip"]
    assert "2,000" in by_id[12597286]["_tooltip"]
    assert "3,200" not in by_id[12597286]["_tooltip"]
    assert changed == sum(len(v) for v in SKILL_REPOINTS.values()) + len(TOOLTIP_LITERALS)


def test_skill_mutation_is_idempotent() -> None:
    rows = _stock_skill_rows()
    _mutate_skill_rows(rows, _skill_path("english"))
    snapshot = copy.deepcopy(rows)
    assert _mutate_skill_rows(rows, _skill_path("english")) == 0
    assert rows == snapshot


def test_placeholder_locales_only_repoint() -> None:
    rows = _stock_skill_rows(placeholders=True)
    changed = _mutate_skill_rows(rows, _skill_path("german"))
    assert changed == sum(len(v) for v in SKILL_REPOINTS.values())
    for skill_id in TOOLTIP_LITERALS:
        assert _skill(rows, skill_id)["_tooltip"] == "-1"


def test_literal_rewrite_keeps_the_locale_digit_style() -> None:
    pairs = TOOLTIP_LITERALS[12587074]
    assert _rewrite_tooltip("(최대 2500)", pairs) == "(최대 46900)"
    assert _rewrite_tooltip("(สูงสุด 1,000)", pairs) == "(สูงสุด 46,900)"
    assert _literal_pattern(2500).search("(최대 2500)")
    assert not _literal_pattern(2500).search("(최대 125000)")
    assert _rewrite_tooltip("(최대 125000)", pairs) == "(최대 125000)"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda rows: _skill(rows, 12603440).update(_effect01=12345),
        lambda rows: _skill(rows, 12603657).update(_effect01=161026104),
        lambda rows: rows.remove(_skill(rows, 12603441)),
        lambda rows: rows.remove(_skill(rows, 12603664)),
    ],
)
def test_skill_mutation_rejects_unexpected_baselines(mutation: Any) -> None:
    rows = _stock_skill_rows()
    mutation(rows)
    with pytest.raises(ValueError, match="skill|binds"):
        _mutate_skill_rows(rows, _skill_path("english"))


def test_bundle_patterns_match_only_the_eight_localized_tables() -> None:
    for suffix in SUFFIXES:
        assert SKILLEFFECT_PATH_RE.fullmatch(_effect_path(suffix))
        assert SKILLDATA_PATH_RE.fullmatch(_skill_path(suffix))
    assert not SKILLDATA_PATH_RE.fullmatch(_skill_path("english") + ".bak")
    assert not SKILLEFFECT_PATH_RE.fullmatch(
        "files/Resources/datatable/skilleffecttable.asset"
    )
    assert not SKILLEFFECT_PATH_RE.fullmatch(
        "files/Resources/datatable/crystalskilldataenglish.unity3d"
    )
    assert EXPECTED_BUNDLES == 8


def test_wiring_requests_the_resource_archive_and_the_inspector_key() -> None:
    from core.apk_tooling import needs_resource_archive_patch
    from core.patch_inspector import expected_feature_keys

    options = PatchOptions(equipment_flat_rebalance=True)
    assert needs_resource_archive_patch(options) is True
    keys = expected_feature_keys(options)
    assert keys["equipment_flat_rebalance"] == (
        "Equipment Flat-Attribute Rebalance (sets ×25/×28/×2/×1.5/×3/×50)"
    )
    assert needs_resource_archive_patch(PatchOptions()) is False


def test_inspector_rejects_an_archive_without_the_target_bundles() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("files/Resources/datatable/skilldata.unity3d", b"placeholder")
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_equipment_flat_rebalance_assets(archive)
    assert not active
    assert "skilleffecttable" in details


@pytest.mark.integration
def test_reference_archive_round_trip_and_idempotence(reference_apk: Path) -> None:
    with zipfile.ZipFile(reference_apk) as apk:
        raw = apk.read("assets/fwt_resources_v1.zip")

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        active, details = inspect_equipment_flat_rebalance_assets(archive)
        assert not active, details
        patched = prepare_equipment_flat_rebalance_assets(archive)
        assert len(patched) == 16

    patched_buffer = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(raw)) as source,
        zipfile.ZipFile(patched_buffer, "w") as target,
    ):
        for info in source.infolist():
            target.writestr(info, patched.get(info.filename, source.read(info.filename)))

    with zipfile.ZipFile(io.BytesIO(patched_buffer.getvalue())) as archive:
        active, details = inspect_equipment_flat_rebalance_assets(archive)
        assert active, details
        assert prepare_equipment_flat_rebalance_assets(archive) == {}
