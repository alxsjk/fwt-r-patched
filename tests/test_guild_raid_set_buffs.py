"""Unit and reference-APK checks for Feature 03.17: Guild Raid set buffs."""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.guild_raid_set_buffs import (
    _PEACE_PIECE2_TOOLTIPS,
    _PEACE_PIECE3_TOOLTIPS,
    EXPECTED_BUNDLES,
    HAIL_PIECE2_EFFECT_ID,
    HAIL_PIECE2_SKILL_ID,
    HAIL_PIECE2_TARGET_VALUE,
    HAIL_PIECE3_ATTACK_EFFECT_ID,
    HAIL_PIECE3_ATTACK_TARGET_VALUE,
    HAIL_PIECE3_SCORE_EFFECT_ID,
    HAIL_PIECE3_SCORE_TARGET_VALUE,
    HAIL_PIECE3_SKILL_ID,
    PEACE_PIECE2_EFFECT_ID,
    PEACE_PIECE2_SKILL_ID,
    PEACE_PIECE3_REFLECT_EFFECT_ID,
    PEACE_PIECE3_SKILL_ID,
    PEACE_PIECE3_TURNS_EFFECT_ID,
    SKILLDATA_PATH_RE,
    SKILLEFFECT_PATH_RE,
    _mutate_effect_rows,
    _mutate_skill_rows,
    inspect_guild_raid_set_buff_assets,
    prepare_guild_raid_set_buff_assets,
)


def _stock_effect_rows() -> list[dict[str, Any]]:
    return [
        {
            "_skillEffectId": HAIL_PIECE2_EFFECT_ID,
            "_skillEffectType": 68,
            "_effectTarget": 0,
            "_precondition": 74,
            "_preconValue": 7.0,
            "_effectValueType": 2,
            "_effectValue": 0.03,
            "_effectValueFactor": 0.0,
        },
        {
            "_skillEffectId": HAIL_PIECE3_ATTACK_EFFECT_ID,
            "_skillEffectType": 17,
            "_effectTarget": 0,
            "_precondition": 74,
            "_preconValue": 7.0,
            "_effectValueType": 1,
            "_effectValue": 800.0,
            "_effectValueFactor": 0.0,
        },
        {
            "_skillEffectId": HAIL_PIECE3_SCORE_EFFECT_ID,
            "_skillEffectType": 135,
            "_effectTarget": 0,
            "_precondition": 74,
            "_preconValue": 7.0,
            "_effectValueType": 2,
            "_effectValue": 0.08,
            "_effectValueFactor": 0.0,
        },
        {
            "_skillEffectId": PEACE_PIECE2_EFFECT_ID,
            "_skillEffectType": 56,
            "_effectTarget": 0,
            "_precondition": 74,
            "_preconValue": 7.0,
            "_parameterKind": 3,
            "_effectValueType": 4,
            "_effectValue": 0.10,
            "_effectValueFactor": 0.0,
            "_effectOverlap": 5,
        },
        {
            "_skillEffectId": PEACE_PIECE3_TURNS_EFFECT_ID,
            "_skillEffectType": 189,
            "_effectTarget": 0,
            "_precondition": 74,
            "_preconValue": 7.0,
            "_effectValueType": 1,
            "_effectValue": 2.0,
            "_effectValueFactor": 0.0,
        },
    ]


def _stock_skill_rows(
    english: bool = True,
    german: bool = False,
) -> list[dict[str, Any]]:
    if german:
        peace2_tooltip = "-1"
        peace3_tooltip = "-1"
    elif english:
        peace2_tooltip = "Increase all allies' Defense by [41FF3A]{0}[FFFFFF]@1-3"
        peace3_tooltip = (
            "Increases Max Guild Raid turns by [41FF3A]{0}[FFFFFF] @1-3"
        )
    else:
        raise AssertionError("test helper only implements English and German stock rows")
    return [
        {
            "_skillId": HAIL_PIECE2_SKILL_ID,
            "_effect01": HAIL_PIECE2_EFFECT_ID,
            "_effect02": -1,
            "_effect03": -1,
            "_effect04": -1,
            "_tooltip": "Increases Final Skill Power by [41FF3A]{0}%[FFFFFF]",
        },
        {
            "_skillId": HAIL_PIECE3_SKILL_ID,
            "_effect01": HAIL_PIECE3_ATTACK_EFFECT_ID,
            "_effect02": HAIL_PIECE3_SCORE_EFFECT_ID,
            "_effect03": -1,
            "_effect04": -1,
            "_tooltip": "Increases all allies' Attack by [41FF3A]{0}[FFFFFF]",
        },
        {
            "_skillId": PEACE_PIECE2_SKILL_ID,
            "_effect01": PEACE_PIECE2_EFFECT_ID,
            "_effect02": -1,
            "_effect03": -1,
            "_effect04": -1,
            "_tooltip": peace2_tooltip,
        },
        {
            "_skillId": PEACE_PIECE3_SKILL_ID,
            "_effect01": PEACE_PIECE3_TURNS_EFFECT_ID,
            "_effect02": -1,
            "_effect03": -1,
            "_effect04": -1,
            "_tooltip": peace3_tooltip,
        },
    ]


def _english_path() -> str:
    return "files/Resources/datatable/skilldataenglish.unity3d"


def _german_path() -> str:
    return "files/Resources/datatable/skilldatagerman.unity3d"


def test_stock_effects_are_buffed_and_reflection_row_is_created() -> None:
    rows = _stock_effect_rows()
    assert _mutate_effect_rows(rows, "skilleffecttableenglish.unity3d") == 5

    by_id = {row["_skillEffectId"]: row for row in rows}
    assert by_id[HAIL_PIECE2_EFFECT_ID]["_effectValue"] == pytest.approx(
        HAIL_PIECE2_TARGET_VALUE
    )
    assert by_id[HAIL_PIECE3_ATTACK_EFFECT_ID]["_effectValue"] == pytest.approx(
        HAIL_PIECE3_ATTACK_TARGET_VALUE
    )
    assert by_id[HAIL_PIECE3_SCORE_EFFECT_ID]["_effectValue"] == pytest.approx(
        HAIL_PIECE3_SCORE_TARGET_VALUE
    )

    peace2 = by_id[PEACE_PIECE2_EFFECT_ID]
    assert peace2["_skillEffectType"] == 36
    assert peace2["_effectValueType"] == 4
    assert peace2["_effectValue"] == pytest.approx(3.0)
    assert peace2["_parameterKind"] == 255
    assert peace2["_effectOverlap"] == 1
    assert peace2["_precondition"] == 74
    assert peace2["_preconValue"] == pytest.approx(7.0)

    reflection = by_id[PEACE_PIECE3_REFLECT_EFFECT_ID]
    assert reflection["_skillEffectType"] == 24
    assert reflection["_effectTarget"] == 0
    assert reflection["_effectValueType"] == 2
    assert reflection["_effectValue"] == pytest.approx(0.4)
    assert reflection["_precondition"] == 74
    assert reflection["_preconValue"] == pytest.approx(7.0)
    assert reflection["_effectString"] == "Reflect Damage"


def test_effect_mutation_is_idempotent() -> None:
    rows = _stock_effect_rows()
    _mutate_effect_rows(rows, "skilleffecttableenglish.unity3d")
    snapshot = copy.deepcopy(rows)
    assert _mutate_effect_rows(rows, "skilleffecttableenglish.unity3d") == 0
    assert rows == snapshot


def test_effect_mutation_preserves_the_go_fishing_donor() -> None:
    rows = _stock_effect_rows()
    donor = {
        "_skillEffectId": 153101433,
        "_skillEffectType": 24,
        "_effectTarget": 0,
        "_precondition": 255,
        "_preconValue": -1.0,
        "_effectValueType": 2,
        "_effectValue": 0.4,
        "_effectValueFactor": 0.0,
        "_effectName": "피해 반사 30%",
        "_effectIcon": "B_SkillIcon_24",
        "_effectFxPrefab": "ETC_Buff_01",
        "_effectString": "Reflect Damage",
    }
    rows.append(donor)
    before = copy.deepcopy(donor)
    _mutate_effect_rows(rows, "skilleffecttableenglish.unity3d")
    assert donor == before


@pytest.mark.parametrize(
    "mutation",
    [
        lambda rows: rows[0].update(_effectValue=0.99),
        lambda rows: rows[0].update(_precondition=1),
        lambda rows: rows[3].update(_skillEffectType=55),
        lambda rows: rows.pop(4),
    ],
)
def test_effect_mutation_rejects_unexpected_baselines(mutation: Any) -> None:
    rows = _stock_effect_rows()
    mutation(rows)
    with pytest.raises(ValueError, match="unexpected|appears|precondition|expected"):
        _mutate_effect_rows(rows, "skilleffecttableenglish.unity3d")


def test_english_skill_rows_bind_reflection_and_rewrite_tooltips() -> None:
    rows = _stock_skill_rows(english=True)
    assert _mutate_skill_rows(rows, _english_path()) == 3
    by_id = {row["_skillId"]: row for row in rows}

    assert by_id[PEACE_PIECE3_SKILL_ID]["_effect02"] == PEACE_PIECE3_REFLECT_EFFECT_ID
    assert by_id[PEACE_PIECE2_SKILL_ID]["_tooltip"] == _PEACE_PIECE2_TOOLTIPS["english"]
    assert by_id[PEACE_PIECE3_SKILL_ID]["_tooltip"] == _PEACE_PIECE3_TOOLTIPS["english"]
    # Hail tooltips are placeholder-driven and stay untouched.
    assert by_id[HAIL_PIECE2_SKILL_ID]["_tooltip"].endswith(
        "[41FF3A]{0}%[FFFFFF]"
    )
    assert by_id[HAIL_PIECE3_SKILL_ID]["_tooltip"].endswith(
        "[41FF3A]{0}[FFFFFF]"
    )


def test_skill_mutation_is_idempotent() -> None:
    rows = _stock_skill_rows(english=True)
    _mutate_skill_rows(rows, _english_path())
    snapshot = copy.deepcopy(rows)
    assert _mutate_skill_rows(rows, _english_path()) == 0
    assert rows == snapshot


def test_german_placeholders_stay_placeholders_but_effect_binding_changes() -> None:
    rows = _stock_skill_rows(german=True)
    assert _mutate_skill_rows(rows, _german_path()) == 1
    by_id = {row["_skillId"]: row for row in rows}
    assert by_id[PEACE_PIECE2_SKILL_ID]["_tooltip"] == "-1"
    assert by_id[PEACE_PIECE3_SKILL_ID]["_tooltip"] == "-1"
    assert by_id[PEACE_PIECE3_SKILL_ID]["_effect02"] == PEACE_PIECE3_REFLECT_EFFECT_ID


@pytest.mark.parametrize(
    ("path", "mutation"),
    [
        (
            _english_path(),
            lambda rows: rows[0].update(_effect01=999),
        ),
        (
            _english_path(),
            lambda rows: rows[2].update(_effect02=999),
        ),
        (
            _german_path(),
            lambda rows: rows[2].update(_tooltip="unexpected"),
        ),
    ],
)
def test_skill_mutation_rejects_unexpected_bindings(
    path: str, mutation: Any
) -> None:
    rows = _stock_skill_rows(german=path.endswith("german.unity3d"))
    mutation(rows)
    with pytest.raises(ValueError, match="unexpected|tooltip"):
        _mutate_skill_rows(rows, path)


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
        active, details = inspect_guild_raid_set_buff_assets(archive)
    assert not active
    assert "skilleffecttable" in details


@pytest.mark.integration
def test_reference_archive_round_trip_and_idempotence(
    reference_apk: Path,
) -> None:
    with zipfile.ZipFile(reference_apk) as apk:
        raw = apk.read("assets/fwt_resources_v1.zip")

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        active, details = inspect_guild_raid_set_buff_assets(archive)
        assert not active, details
        patched = prepare_guild_raid_set_buff_assets(archive)
        assert len(patched) == 16

    patched_buffer = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(raw)) as source,
        zipfile.ZipFile(patched_buffer, "w") as target,
    ):
        for info in source.infolist():
            target.writestr(info, patched.get(info.filename, source.read(info.filename)))

    with zipfile.ZipFile(io.BytesIO(patched_buffer.getvalue())) as archive:
        active, details = inspect_guild_raid_set_buff_assets(archive)
        assert active, details
        assert prepare_guild_raid_set_buff_assets(archive) == {}
