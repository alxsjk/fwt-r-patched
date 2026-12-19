"""Unit and reference-archive checks for Feature 13.07: HP-percent buff caps (x25 / x2)."""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.hp_percent_caps import (
    CAP_TARGETS,
    CLONE_ROWS,
    EXPECTED_BUNDLES,
    EXPECTED_ROW_TYPES,
    SKILLDATA_PATH_RE,
    SKILLEFFECT_PATH_RE,
    STOCK_BOUND_SKILLS,
    TOOLTIP_CAPS,
    UNTOUCHED_CAPS,
    _mutate_effect_rows,
    _mutate_skill_rows,
    _rewrite_tooltip,
    inspect_hp_percent_cap_assets,
    prepare_hp_percent_cap_assets,
)


def _stock_effect_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for effect_id, (stock, _target) in CAP_TARGETS.items():
        rows.append(
            {
                "_skillEffectId": effect_id,
                "_skillEffectType": EXPECTED_ROW_TYPES[effect_id],
                "_maxParameterValue": stock,
                "_effectValue": 0.05,
                "_effectValueFactor": 0.0,
                "_effectName": "cap row",
            }
        )
    for effect_id, stock in UNTOUCHED_CAPS.items():
        rows.append(
            {
                "_skillEffectId": effect_id,
                "_skillEffectType": EXPECTED_ROW_TYPES[effect_id],
                "_maxParameterValue": stock,
                "_effectValue": 0.05,
                "_effectValueFactor": 0.0,
                "_effectName": "untouched row",
            }
        )
    rows.append({"_skillEffectId": 99999999, "_skillEffectType": 0, "_maxParameterValue": -1.0})
    return rows


def _english_tooltips() -> dict[int, str]:
    return {
        1050387: "increases Lucas's Attack by [41FF3A]{2}%[FFFFFF] MAX HP for 2 turns, [00D4FF]up to 15,000[FFFFFF].",
        1051025: "increases his Attack by [00D4FF]{1}%[FFFFFF] of his Max HP. (Up to [00D4FF]10000[FFFFFF])",
        1052785: "rises his attack by [00D4FF]{0}%[FFFFFF] of his MAX HP. ([00D4FF]（up to 10000）[FFFFFF] ).",
        1050113: "by [00D4FF]{0}%[FFFFFF] of current HP. (Attack up to [00D4FF]15,000[FFFFFF] and Defense up to [00D4FF]5,000[FFFFFF])",
        12603459: "Defense by [41FF3A]{0}%[FFFFFF] Max HP (Up to [41FF3A]6,000[FFFFFF])@1-3",
        12603460: "Attack by [41FF3A]{0}%[FFFFFF] Max HP (Up to [41FF3A]10,000[FFFFFF])@1-3",
    }


def _stock_skill_rows(*, german: bool = False) -> list[dict[str, Any]]:
    tips = _english_tooltips()
    bindings: dict[int, dict[str, int]] = {
        1050387: {"_effect01": 17174625, "_effect02": 37163009, "_effect03": 36769794, "_effect04": 16848467},
        1051025: {"_effect01": 35983381, "_effect02": 37163010, "_effect03": 36180018},
        1052785: {"_effect01": 37163012, "_effect02": 18157586, "_effect03": 36180037, "_effect04": 50925569},
        1050113: {"_effect01": 37031937, "_effect02": 37097473},
        12603459: {"_effect01": 156242020},
        12603460: {"_effect01": 156242021},
        1083155: {"_effect01": 17174625, "_effect02": 37163009, "_effect03": 36769794, "_effect04": 16848467},
        2299025: {"_effect01": 37031937, "_effect02": 37097473},
    }
    rows: list[dict[str, Any]] = []
    for skill_id in list(tips) + [1083155, 2299025]:
        row = {
            "_skillId": skill_id,
            "_effect01": -1,
            "_effect02": -1,
            "_effect03": -1,
            "_effect04": -1,
            "_tooltip": "-1" if german or skill_id in {1083155, 2299025} else tips.get(skill_id, "-1"),
        }
        row.update(bindings.get(skill_id, {}))
        rows.append(row)
    return rows


def _row(rows: list[dict[str, Any]], skill_id: int) -> dict[str, Any]:
    return next(row for row in rows if row["_skillId"] == skill_id)


def test_caps_are_multiplied_and_clones_created() -> None:
    rows = _stock_effect_rows()
    changed = _mutate_effect_rows(rows, "skilleffecttableenglish.unity3d")
    by_id = {row["_skillEffectId"]: row for row in rows}
    for effect_id, (_stock, target) in CAP_TARGETS.items():
        assert by_id[effect_id]["_maxParameterValue"] == pytest.approx(target)
    for clone_id, (source_id, target) in CLONE_ROWS.items():
        assert by_id[clone_id]["_maxParameterValue"] == pytest.approx(target)
        assert by_id[clone_id]["_skillEffectType"] == by_id[source_id]["_skillEffectType"]
    for effect_id, stock in UNTOUCHED_CAPS.items():
        assert by_id[effect_id]["_maxParameterValue"] == pytest.approx(stock)
    assert changed == len(CAP_TARGETS) + len(CLONE_ROWS)


def test_effect_mutation_is_idempotent() -> None:
    rows = _stock_effect_rows()
    _mutate_effect_rows(rows, "skilleffecttableenglish.unity3d")
    snapshot = copy.deepcopy(rows)
    assert _mutate_effect_rows(rows, "skilleffecttableenglish.unity3d") == 0
    assert rows == snapshot


@pytest.mark.parametrize(
    "mutation",
    [
        lambda rows: rows[0].update(_maxParameterValue=12345.0),
        lambda rows: rows.pop(0),
        lambda rows: rows[0].update(_skillEffectType=42),
        lambda rows: [
            row.update(_maxParameterValue=31000.0)
            for row in rows
            if row["_skillEffectId"] in UNTOUCHED_CAPS
        ],
    ],
)
def test_effect_mutation_rejects_unexpected_baselines(mutation: Any) -> None:
    rows = _stock_effect_rows()
    mutation(rows)
    with pytest.raises(ValueError, match="unexpected|appears|Untouched|untouched|changed"):
        _mutate_effect_rows(rows, "skilleffecttableenglish.unity3d")


def test_skill_rows_repoint_and_rewrite_english_tooltips() -> None:
    rows = _stock_skill_rows()
    changed = _mutate_skill_rows(rows, "skilldataenglish.unity3d")
    by_id = {row["_skillId"]: row for row in rows}
    assert by_id[1050387]["_effect02"] == 37163013
    assert by_id[1050113]["_effect01"] == 37031938
    assert by_id[1050113]["_effect02"] == 37097474
    assert "up to 375,000" in by_id[1050387]["_tooltip"]
    assert "375,000" in by_id[1050113]["_tooltip"]
    assert "10,000" in by_id[1050113]["_tooltip"]
    assert "250,000" in by_id[12603460]["_tooltip"]
    assert "12,000" in by_id[12603459]["_tooltip"]
    for skill_id, fields in STOCK_BOUND_SKILLS.items():
        for field, expected in fields.items():
            assert by_id[skill_id][field] == expected
    assert changed == 3 + 6


def test_skill_mutation_is_idempotent() -> None:
    rows = _stock_skill_rows()
    _mutate_skill_rows(rows, "skilldataenglish.unity3d")
    snapshot = copy.deepcopy(rows)
    assert _mutate_skill_rows(rows, "skilldataenglish.unity3d") == 0
    assert rows == snapshot


def test_german_placeholders_stay_placeholders_but_bindings_change() -> None:
    rows = _stock_skill_rows(german=True)
    _mutate_skill_rows(rows, "skilldatagerman.unity3d")
    by_id = {row["_skillId"]: row for row in rows}
    assert by_id[1050387]["_effect02"] == 37163013
    for skill_id in TOOLTIP_CAPS:
        if skill_id in by_id:
            assert by_id[skill_id]["_tooltip"] == "-1"


def test_plain_locale_rewrite_keeps_digit_style() -> None:
    rows = _stock_skill_rows()
    rows[0]["_tooltip"] = "최대 15000"
    row = next(r for r in rows if r["_skillId"] == 1050113)
    row["_tooltip"] = "(공격력 최대 15000까지, 방어력 최대 5000까지)"
    _mutate_skill_rows(rows, "skilldata.unity3d")
    assert rows[0]["_tooltip"] == "최대 375000"
    assert row["_tooltip"] == "(공격력 최대 375000까지, 방어력 최대 10000까지)"


def test_tooltip_rewrite_does_not_corrupt_longer_numbers() -> None:
    text = "(Attack up to [00D4FF]15,000[FFFFFF] and Defense up to [00D4FF]5,000[FFFFFF])"
    rewritten = _rewrite_tooltip(text, TOOLTIP_CAPS[1050113])
    assert rewritten == (
        "(Attack up to [00D4FF]375,000[FFFFFF] and Defense up to [00D4FF]10,000[FFFFFF])"
    )


def test_optional_set_skills_may_be_absent() -> None:
    rows = [
        row for row in _stock_skill_rows() if row["_skillId"] not in TOOLTIP_CAPS
        or row["_skillId"] in {1050387, 1050113, 1051025, 1052785, 12603459, 12603460}
    ]
    _mutate_skill_rows(rows, "skilldatavietnamese.unity3d")
    assert {r["_skillId"] for r in rows} >= {1050387, 1050113}


@pytest.mark.parametrize(
    "mutation",
    [
        lambda rows: _row(rows, 1050387).update(_effect02=12345),
        lambda rows: _row(rows, 1083155).update(_effect02=37031938),
        lambda rows: rows.remove(_row(rows, 1050113)),
        lambda rows: _row(rows, 1051025).update(_tooltip="unexpected text 999"),
    ],
)
def test_skill_mutation_rejects_unexpected_baselines(mutation: Any) -> None:
    rows = _stock_skill_rows()
    mutation(rows)
    with pytest.raises(ValueError, match="skill|Missing|tooltip|binds"):
        _mutate_skill_rows(rows, "skilldataenglish.unity3d")


def test_bundle_patterns_match_only_the_eight_localized_tables() -> None:
    suffixes = ["", "chinese", "english", "german", "japanese", "spanish", "thai", "vietnamese"]
    for suffix in suffixes:
        assert SKILLDATA_PATH_RE.fullmatch(
            f"files/Resources/datatable/skilldata{suffix}.unity3d"
        )
        assert SKILLEFFECT_PATH_RE.fullmatch(
            f"files/Resources/datatable/skilleffecttable{suffix}.unity3d"
        )
    assert not SKILLDATA_PATH_RE.fullmatch(
        "files/Resources/datatable/skilldataenglish.unity3d.bak"
    )
    assert not SKILLEFFECT_PATH_RE.fullmatch(
        "files/Resources/datatable/skilleffecttable.asset"
    )
    assert EXPECTED_BUNDLES == 8


def test_inspector_rejects_an_archive_without_the_target_bundles() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("files/Resources/datatable/skilldata.unity3d", b"placeholder")
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_hp_percent_cap_assets(archive)
    assert not active
    assert "skilleffecttable" in details


@pytest.mark.integration
def test_reference_archive_round_trip_and_idempotence(reference_apk: Path) -> None:
    with zipfile.ZipFile(reference_apk) as apk:
        raw = apk.read("assets/fwt_resources_v1.zip")

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        active, details = inspect_hp_percent_cap_assets(archive)
        assert not active, details
        patched = prepare_hp_percent_cap_assets(archive)
        assert len(patched) == 16

    patched_buffer = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(raw)) as source,
        zipfile.ZipFile(patched_buffer, "w") as target,
    ):
        for info in source.infolist():
            target.writestr(info, patched.get(info.filename, source.read(info.filename)))

    with zipfile.ZipFile(io.BytesIO(patched_buffer.getvalue())) as archive:
        active, details = inspect_hp_percent_cap_assets(archive)
        assert active, details
        assert prepare_hp_percent_cap_assets(archive) == {}
