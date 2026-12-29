"""Guild Raid set buffs for Hail to the Lord! and Peace of Mind (Feature 03.17).

This is a datatable-only feature for the two Dark Fortress-only set effects:

* **Hail to the Lord!** (set group ``3107``): the 2-piece Final Skill Power buff
  rises from 3% to 5%; the 3-piece effect rises from 800 to 8,000 Attack and
  from 8% to 10% Guild Raid Clearance Score.
* **Peace of Mind** (set group ``4113``): the 2-piece Defense buff is replaced by
  ignoring 30,000 enemy Defense, and the 3-piece effect keeps its +2 maximum
  Guild Raid turns while adding 40% damage reflection.

All eight localized ``skilleffecttable*.unity3d`` and ``skilldata*.unity3d``
bundles are updated. The effect tooltips for Hail use value placeholders and
need no string changes; Peace's tooltips are rewritten in every locale whose
stock rows carry real text. German and Spanish stock rows contain the ``-1``
placeholder and keep it.

No native code, code cave, server table, DEX byte or set-item row is involved.
"""
from __future__ import annotations

import copy
import math
import re
import struct
import zipfile
from typing import Any

SKILLEFFECT_PATH_RE = re.compile(
    r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d"
)
SKILLDATA_PATH_RE = re.compile(
    r"files/Resources/datatable/skilldata[a-z]*\.unity3d"
)
EXPECTED_BUNDLES = 8

# Set groups (only used by the documentation and tests; the set rows are stock).
HAIL_SET_GROUP_ID = 3107
PEACE_SET_GROUP_ID = 4113

# Hail to the Lord! effect and skill IDs.
HAIL_PIECE2_SKILL_ID = 12595289
HAIL_PIECE3_SKILL_ID = 12595296
HAIL_PIECE2_EFFECT_ID = 154145081
HAIL_PIECE3_ATTACK_EFFECT_ID = 154145088
HAIL_PIECE3_SCORE_EFFECT_ID = 154145089
HAIL_PIECE2_STOCK_VALUE = 0.03
HAIL_PIECE2_TARGET_VALUE = 0.05
HAIL_PIECE3_ATTACK_STOCK_VALUE = 800.0
HAIL_PIECE3_ATTACK_TARGET_VALUE = 8000.0
HAIL_PIECE3_SCORE_STOCK_VALUE = 0.08
HAIL_PIECE3_SCORE_TARGET_VALUE = 0.10

# Peace of Mind effect and skill IDs.
PEACE_PIECE2_SKILL_ID = 12599408
PEACE_PIECE3_SKILL_ID = 12599409
PEACE_PIECE2_EFFECT_ID = 155193478
PEACE_PIECE3_TURNS_EFFECT_ID = 155193479
PEACE_PIECE3_REFLECT_EFFECT_ID = 155193482
PEACE_TURNS_VALUE = 2.0
PEACE_REFLECT_VALUE = 0.4
PEACE_IGNORE_DEFENSE_VALUE = 3.0

DARK_FORTRESS_PRECONDITION = 74
DARK_FORTRESS_PRECON_VALUE = 7.0

# Donor rows used only for provenance / schema; they are never modified.
FROZEN_IGNORE_DEFENSE_DONOR_ID = 156247318
GO_FISHING_REFLECT_DONOR_ID = 153101433

SUPPORTED_SKILLDATA_LOCALES: frozenset[str] = frozenset(
    {"", "chinese", "english", "german", "japanese", "spanish", "thai", "vietnamese"}
)

# Target shapes for the rows the inspector must find. All target rows keep the
# Dark Fortress precondition; the reflection row additionally carries the donor
# metadata used by the game's buff UI.
_TARGET_EFFECT_SHAPES: dict[int, dict[str, Any]] = {
    HAIL_PIECE2_EFFECT_ID: {
        "_skillEffectType": 68,
        "_effectTarget": 0,
        "_effectValueType": 2,
        "_effectValue": HAIL_PIECE2_TARGET_VALUE,
        "_effectValueFactor": 0.0,
    },
    HAIL_PIECE3_ATTACK_EFFECT_ID: {
        "_skillEffectType": 17,
        "_effectTarget": 0,
        "_effectValueType": 1,
        "_effectValue": HAIL_PIECE3_ATTACK_TARGET_VALUE,
        "_effectValueFactor": 0.0,
    },
    HAIL_PIECE3_SCORE_EFFECT_ID: {
        "_skillEffectType": 135,
        "_effectTarget": 0,
        "_effectValueType": 2,
        "_effectValue": HAIL_PIECE3_SCORE_TARGET_VALUE,
        "_effectValueFactor": 0.0,
    },
    PEACE_PIECE2_EFFECT_ID: {
        "_skillEffectType": 36,
        "_effectTarget": 0,
        "_parameterKind": 255,
        "_effectValueType": 4,
        "_effectValue": PEACE_IGNORE_DEFENSE_VALUE,
        "_effectValueFactor": 0.0,
        "_effectOverlap": 1,
    },
    PEACE_PIECE3_TURNS_EFFECT_ID: {
        "_skillEffectType": 189,
        "_effectTarget": 0,
        "_effectValueType": 1,
        "_effectValue": PEACE_TURNS_VALUE,
        "_effectValueFactor": 0.0,
    },
    PEACE_PIECE3_REFLECT_EFFECT_ID: {
        "_skillEffectType": 24,
        "_effectTarget": 0,
        "_precondition": DARK_FORTRESS_PRECONDITION,
        "_parameterKind": 255,
        "_effectValueType": 2,
        "_effectValue": PEACE_REFLECT_VALUE,
        "_effectValueFactor": 0.0,
        "_maxParameterValue": -1.0,
        "_effectChance": -1.0,
        "_effectChanceFactor": -1.0,
        "_skillAffectedType": 3,
        "_panelType": 1,
        "_effectDuplicate": 255,
        "_effectOverlap": 1,
        "_effectIcon": "B_SkillIcon_24",
        "_effectFxPrefab": "ETC_Buff_01",
        "_dispelAllow": 255,
        "_effectString": "Reflect Damage",
    },
}

_PEACE_PIECE2_TOOLTIPS: dict[str, str] = {
    "": "적 방어력 [FF0000]{0}[FFFFFF]무시@1-3",
    "chinese": "無視敵人防禦力[FF0000]{0}[FFFFFF]@1-3",
    "english": "Ignores enemy Defense by [FF0000]{0}[FFFFFF]@1-3",
    "japanese": "敵の防御力[FF0000]{0}[FFFFFF]無視@1-3",
    "thai": "ข้ามพลังป้องกันของศัตรู [FF0000]{0}[FFFFFF]@1-3",
    "vietnamese": "Bỏ qua phòng thủ của kẻ địch [FF0000]{0}[FFFFFF]@1-3",
}

_PEACE_PIECE3_TOOLTIPS: dict[str, str] = {
    "": (
        "길드 레이드 최대 턴수 [41FF3A]{0}[FFFFFF] 증가, "
        "모든 피해 반사 [41FF3A]{1}%[FFFFFF]@1-3@2-3"
    ),
    "chinese": (
        "公會副本最大回合數增加[41FF3A]{0}[FFFFFF]，"
        "所有傷害反射[41FF3A]{1}%[FFFFFF]@1-3@2-3"
    ),
    "english": (
        "Increases Max Guild Raid turns by [41FF3A]{0}[FFFFFF] and reflects "
        "[41FF3A]{1}%[FFFFFF] of all damage@1-3@2-3"
    ),
    "japanese": (
        "ギルドレイド最大ターン数[41FF3A]{0}[FFFFFF]増加、"
        "すべてのダメージ反射[41FF3A]{1}%[FFFFFF]@1-3@2-3"
    ),
    "thai": (
        "เพิ่มจำนวนตาสูงสุดของกิลด์เรด [41FF3A]{0}[FFFFFF] ตา และสะท้อน"
        "ความเสียหายทั้งหมด [41FF3A]{1}%[FFFFFF]@1-3@2-3"
    ),
    "vietnamese": (
        "Số hiệp tối đa PB Guild tăng [41FF3A]{0}[FFFFFF] và phản lại "
        "[41FF3A]{1}%[FFFFFF] toàn bộ sát thương@1-3@2-3"
    ),
}

# These stock tooltip rows are the untranslated placeholder; do not invent text.
_PLACEHOLDER_TOOLTIP = "-1"


def _f32(value: float) -> float:
    """Round a Python float to IEEE-754 float32 precision."""
    return float(struct.unpack("<f", struct.pack("<f", value))[0])


def _is_close(actual: Any, expected: float, tol: float = 1e-5) -> bool:
    try:
        return math.isclose(float(actual), expected, rel_tol=0.0, abs_tol=tol)
    except (TypeError, ValueError):
        return False


def _value_matches(row: dict[str, Any], field: str, expected: Any) -> bool:
    actual = row.get(field)
    if isinstance(expected, bool):
        return actual is expected
    if isinstance(expected, float):
        return _is_close(actual, expected)
    if isinstance(expected, int):
        if actual is None:
            return False
        try:
            return int(actual) == expected
        except (TypeError, ValueError):
            return False
    return bool(actual == expected)


def _unique_row(
    rows: list[dict[str, Any]],
    field: str,
    target: Any,
    path: str,
    label: str,
) -> dict[str, Any]:
    matches = [row for row in rows if row.get(field) == target]
    if len(matches) != 1:
        raise ValueError(
            f"{label} row {target!r} appears {len(matches)} times in {path}"
        )
    return matches[0]


def _validate_dark_fortress(row: dict[str, Any], path: str, label: str) -> None:
    if not _value_matches(row, "_precondition", DARK_FORTRESS_PRECONDITION):
        raise ValueError(
            f"{label} in {path} has precondition {row.get('_precondition')!r}, "
            f"expected {DARK_FORTRESS_PRECONDITION}"
        )
    if not _is_close(
        row.get("_preconValue"), DARK_FORTRESS_PRECON_VALUE
    ):
        raise ValueError(
            f"{label} in {path} has _preconValue {row.get('_preconValue')!r}, "
            f"expected {DARK_FORTRESS_PRECON_VALUE}"
        )


def _validate_effect_shape(
    row: dict[str, Any], effect_id: int, path: str
) -> None:
    _validate_dark_fortress(row, path, f"effect {effect_id}")
    for field, expected in _TARGET_EFFECT_SHAPES[effect_id].items():
        if not _value_matches(row, field, expected):
            raise ValueError(
                f"effect {effect_id} in {path} has unexpected {field}="
                f"{row.get(field)!r} (expected {expected!r})"
            )


def _validate_hail_stock(row: dict[str, Any], effect_id: int, path: str) -> None:
    _validate_dark_fortress(row, path, f"effect {effect_id}")
    if not _value_matches(row, "_effectTarget", 0):
        raise ValueError(f"effect {effect_id} in {path} must target all allies")
    stock_values = {
        HAIL_PIECE2_EFFECT_ID: (68, HAIL_PIECE2_STOCK_VALUE, 2),
        HAIL_PIECE3_ATTACK_EFFECT_ID: (17, HAIL_PIECE3_ATTACK_STOCK_VALUE, 1),
        HAIL_PIECE3_SCORE_EFFECT_ID: (135, HAIL_PIECE3_SCORE_STOCK_VALUE, 2),
    }
    effect_type, stock_value, value_type = stock_values[effect_id]
    if not _value_matches(row, "_skillEffectType", effect_type):
        raise ValueError(
            f"effect {effect_id} in {path} is type {row.get('_skillEffectType')!r}, "
            f"expected {effect_type}"
        )
    if not _value_matches(row, "_effectValueType", value_type):
        raise ValueError(
            f"effect {effect_id} in {path} has value type "
            f"{row.get('_effectValueType')!r}, expected {value_type}"
        )
    value = row.get("_effectValue")
    if _is_close(value, stock_values[effect_id][1]):
        return
    if _is_close(value, _TARGET_EFFECT_SHAPES[effect_id]["_effectValue"]):
        return
    raise ValueError(
        f"effect {effect_id} in {path} has unexpected value {value!r} "
        f"(stock {stock_value}, target "
        f"{_TARGET_EFFECT_SHAPES[effect_id]['_effectValue']})"
    )


def _mutate_effect_rows(rows: list[dict[str, Any]], path: str) -> int:
    """Patch the Hail and Peace effect rows; return the number of changes."""
    changed = 0

    # Hail to the Lord!: three existing effect rows only change their values.
    hail_values = {
        HAIL_PIECE2_EFFECT_ID: HAIL_PIECE2_TARGET_VALUE,
        HAIL_PIECE3_ATTACK_EFFECT_ID: HAIL_PIECE3_ATTACK_TARGET_VALUE,
        HAIL_PIECE3_SCORE_EFFECT_ID: HAIL_PIECE3_SCORE_TARGET_VALUE,
    }
    for effect_id, target_value in hail_values.items():
        row = _unique_row(
            rows, "_skillEffectId", effect_id, path, "Hail to the Lord! effect"
        )
        if _is_close(
            row.get("_effectValue"),
            _TARGET_EFFECT_SHAPES[effect_id]["_effectValue"],
        ):
            _validate_effect_shape(row, effect_id, path)
            continue
        _validate_hail_stock(row, effect_id, path)
        row["_effectValue"] = _f32(target_value)
        _validate_effect_shape(row, effect_id, path)
        changed += 1

    # Peace of Mind 2-piece: replace the Defense buff with ignore-Defense.
    peace2 = _unique_row(
        rows,
        "_skillEffectId",
        PEACE_PIECE2_EFFECT_ID,
        path,
        "Peace of Mind 2-piece effect",
    )
    _validate_dark_fortress(peace2, path, "Peace of Mind 2-piece effect")
    if _value_matches(peace2, "_skillEffectType", 36):
        _validate_effect_shape(peace2, PEACE_PIECE2_EFFECT_ID, path)
    elif _value_matches(peace2, "_skillEffectType", 56):
        if not (
            _value_matches(peace2, "_effectTarget", 0)
            and _value_matches(peace2, "_parameterKind", 3)
            and _value_matches(peace2, "_effectValueType", 4)
            and _is_close(peace2.get("_effectValue"), 0.10)
            and _is_close(peace2.get("_effectValueFactor"), 0.0)
            and _value_matches(peace2, "_effectOverlap", 5)
        ):
            raise ValueError(
                f"Peace of Mind 2-piece effect in {path} has an unexpected "
                "stock Defense shape"
            )
        peace2.update(
            {
                "_skillEffectType": 36,
                "_effectTarget": 0,
                "_precondition": DARK_FORTRESS_PRECONDITION,
                "_preconValue": _f32(DARK_FORTRESS_PRECON_VALUE),
                "_preconValue2": -1,
                "_linkSkillType": 255,
                "_linkSkillId": -1,
                "_parameterKind": 255,
                "_effectValueType": 4,
                "_effectValue": _f32(PEACE_IGNORE_DEFENSE_VALUE),
                "_effectValueFactor": _f32(0.0),
                "_maxParameterValue": _f32(-1.0),
                "_effectChance": _f32(-1.0),
                "_effectChanceFactor": _f32(-1.0),
                "_skillAffectedType": 3,
                "_panelType": 1,
                "_effectDuplicate": 255,
                "_effectOverlap": 1,
                "_effectIcon": "-1",
                "_effectFxPrefab": "-1",
                "_dispelAllow": 255,
                "_effectString": "-1",
            }
        )
        _validate_effect_shape(peace2, PEACE_PIECE2_EFFECT_ID, path)
        changed += 1
    else:
        raise ValueError(
            f"Peace of Mind 2-piece effect in {path} is type "
            f"{peace2.get('_skillEffectType')!r}, expected stock 56 or patched 36"
        )

    # Peace of Mind 3-piece: the +2 turns row is kept, but its shape is checked.
    peace3_turns = _unique_row(
        rows,
        "_skillEffectId",
        PEACE_PIECE3_TURNS_EFFECT_ID,
        path,
        "Peace of Mind 3-piece turns effect",
    )
    _validate_effect_shape(
        peace3_turns, PEACE_PIECE3_TURNS_EFFECT_ID, path
    )

    # A dedicated reflection row keeps Dark Fortress gating and is present even
    # in sparse localized effect tables where the Go Fishing donor is absent.
    matches = [
        row
        for row in rows
        if row.get("_skillEffectId") == PEACE_PIECE3_REFLECT_EFFECT_ID
    ]
    if len(matches) > 1:
        raise ValueError(
            f"reflection effect {PEACE_PIECE3_REFLECT_EFFECT_ID} appears "
            f"{len(matches)} times in {path}"
        )
    if matches:
        _validate_effect_shape(
            matches[0], PEACE_PIECE3_REFLECT_EFFECT_ID, path
        )
    else:
        donor = next(
            (
                row
                for row in rows
                if row.get("_skillEffectId") == GO_FISHING_REFLECT_DONOR_ID
            ),
            peace3_turns,
        )
        reflection = copy.deepcopy(donor)
        reflection.update(
            {
                "_skillEffectId": PEACE_PIECE3_REFLECT_EFFECT_ID,
                "_effectName": "Reflect 40% of all damage (Dark Fortress)",
                "_skillEffectType": 24,
                "_effectTarget": 0,
                "_precondition": DARK_FORTRESS_PRECONDITION,
                "_preconValue": _f32(DARK_FORTRESS_PRECON_VALUE),
                "_preconValue2": -1,
                "_linkSkillType": 255,
                "_linkSkillId": -1,
                "_parameterKind": 255,
                "_effectValueType": 2,
                "_effectValue": _f32(PEACE_REFLECT_VALUE),
                "_effectValueFactor": _f32(0.0),
                "_maxParameterValue": _f32(-1.0),
                "_effectChance": _f32(-1.0),
                "_effectChanceFactor": _f32(-1.0),
                "_skillAffectedType": 3,
                "_panelType": 1,
                "_effectDuplicate": 255,
                "_effectOverlap": 1,
                "_effectIcon": "B_SkillIcon_24",
                "_effectFxPrefab": "ETC_Buff_01",
                "_dispelAllow": 255,
                "_effectString": "Reflect Damage",
            }
        )
        rows.append(reflection)
        changed += 1

    return changed


def _skilldata_locale_suffix(path: str) -> str:
    match = re.search(r"files/Resources/datatable/skilldata([a-z]*)\.unity3d$", path)
    if match is None:
        raise ValueError(f"Unsupported skilldata bundle path: {path}")
    suffix = match.group(1)
    if suffix not in SUPPORTED_SKILLDATA_LOCALES:
        raise ValueError(f"Unsupported skilldata locale suffix: {suffix!r}")
    return suffix


def _expected_tooltip(
    suffix: str, tooltips: dict[str, str]
) -> str | None:
    return tooltips.get(suffix)


def _update_tooltip(
    row: dict[str, Any],
    target: str | None,
    path: str,
    label: str,
) -> int:
    current = row.get("_tooltip")
    if target is None:
        if str(current) != _PLACEHOLDER_TOOLTIP:
            raise ValueError(
                f"{label} in {path} has unexpected stock placeholder "
                f"tooltip {current!r}"
            )
        return 0
    if str(current) == target:
        return 0
    row["_tooltip"] = target
    return 1


def _mutate_skill_rows(rows: list[dict[str, Any]], path: str) -> int:
    """Bind the reflection effect and rewrite Peace tooltips; return changes."""
    suffix = _skilldata_locale_suffix(path)
    changed = 0

    hail2 = _unique_row(
        rows, "_skillId", HAIL_PIECE2_SKILL_ID, path, "Hail 2-piece skill"
    )
    if not (
        _value_matches(hail2, "_effect01", HAIL_PIECE2_EFFECT_ID)
        and _value_matches(hail2, "_effect02", -1)
        and _value_matches(hail2, "_effect03", -1)
        and _value_matches(hail2, "_effect04", -1)
    ):
        raise ValueError(f"Hail 2-piece skill in {path} has unexpected effects")

    hail3 = _unique_row(
        rows, "_skillId", HAIL_PIECE3_SKILL_ID, path, "Hail 3-piece skill"
    )
    if not (
        _value_matches(hail3, "_effect01", HAIL_PIECE3_ATTACK_EFFECT_ID)
        and _value_matches(hail3, "_effect02", HAIL_PIECE3_SCORE_EFFECT_ID)
        and _value_matches(hail3, "_effect03", -1)
        and _value_matches(hail3, "_effect04", -1)
    ):
        raise ValueError(f"Hail 3-piece skill in {path} has unexpected effects")

    peace2 = _unique_row(
        rows, "_skillId", PEACE_PIECE2_SKILL_ID, path, "Peace 2-piece skill"
    )
    if not (
        _value_matches(peace2, "_effect01", PEACE_PIECE2_EFFECT_ID)
        and _value_matches(peace2, "_effect02", -1)
        and _value_matches(peace2, "_effect03", -1)
        and _value_matches(peace2, "_effect04", -1)
    ):
        raise ValueError(f"Peace 2-piece skill in {path} has unexpected effects")
    changed += _update_tooltip(
        peace2,
        _expected_tooltip(suffix, _PEACE_PIECE2_TOOLTIPS),
        path,
        "Peace 2-piece skill",
    )

    peace3 = _unique_row(
        rows, "_skillId", PEACE_PIECE3_SKILL_ID, path, "Peace 3-piece skill"
    )
    if not (
        _value_matches(peace3, "_effect01", PEACE_PIECE3_TURNS_EFFECT_ID)
        and _value_matches(peace3, "_effect03", -1)
        and _value_matches(peace3, "_effect04", -1)
    ):
        raise ValueError(f"Peace 3-piece skill in {path} has unexpected effects")
    effect02 = peace3.get("_effect02")
    if not (
        _value_matches(peace3, "_effect02", -1)
        or _value_matches(
            peace3, "_effect02", PEACE_PIECE3_REFLECT_EFFECT_ID
        )
    ):
        raise ValueError(
            f"Peace 3-piece skill in {path} has unexpected _effect02 "
            f"{effect02!r}"
        )
    if _value_matches(peace3, "_effect02", -1):
        peace3["_effect02"] = PEACE_PIECE3_REFLECT_EFFECT_ID
        changed += 1
    changed += _update_tooltip(
        peace3,
        _expected_tooltip(suffix, _PEACE_PIECE3_TOOLTIPS),
        path,
        "Peace 3-piece skill",
    )

    return changed


def _load_bundle_rows(source: bytes) -> list[dict[str, Any]]:
    import UnityPy

    from core.datatable_io import decrypt_datatable as _decrypt_datatable

    clear, _key, _iv = _decrypt_datatable(source)
    objects = [
        obj for obj in UnityPy.load(clear).objects if obj.type.name == "MonoBehaviour"
    ]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count: {len(objects)}")
    return objects[0].read_typetree().get("_data") or []


def prepare_guild_raid_set_buff_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all eight localized effect and skill tables for feature 03.17."""
    from core.datatable_io import save_and_verify_bundle as _save_and_verify_bundle

    names = archive.namelist()
    effect_paths = sorted(
        path for path in names if SKILLEFFECT_PATH_RE.fullmatch(path)
    )
    skill_paths = sorted(
        path for path in names if SKILLDATA_PATH_RE.fullmatch(path)
    )
    if len(effect_paths) != EXPECTED_BUNDLES:
        raise ValueError(
            f"Expected {EXPECTED_BUNDLES} localized skilleffecttable bundles, "
            f"found {len(effect_paths)}"
        )
    if len(skill_paths) != EXPECTED_BUNDLES:
        raise ValueError(
            f"Expected {EXPECTED_BUNDLES} localized skilldata bundles, "
            f"found {len(skill_paths)}"
        )

    def read_source(path: str) -> bytes:
        if existing_replacements and path in existing_replacements:
            return existing_replacements[path]
        return archive.read(path)

    replacements: dict[str, bytes] = {}

    for path in effect_paths:
        def mutate_effects(
            rows: list[dict[str, Any]], _path: str = path
        ) -> tuple[bool, list[dict[str, Any]]]:
            return _mutate_effect_rows(rows, _path) > 0, rows

        patched = _save_and_verify_bundle(
            path, read_source(path), mutate_effects
        )
        if patched is not None:
            replacements[path] = patched

    for path in skill_paths:
        def mutate_skills(
            rows: list[dict[str, Any]], _path: str = path
        ) -> tuple[bool, list[dict[str, Any]]]:
            return _mutate_skill_rows(rows, _path) > 0, rows

        patched = _save_and_verify_bundle(
            path, read_source(path), mutate_skills
        )
        if patched is not None:
            replacements[path] = patched

    return replacements


def inspect_guild_raid_set_buff_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verify feature 03.17 in all sixteen localized bundles."""
    try:
        names = archive.namelist()
        effect_paths = sorted(
            path for path in names if SKILLEFFECT_PATH_RE.fullmatch(path)
        )
        skill_paths = sorted(
            path for path in names if SKILLDATA_PATH_RE.fullmatch(path)
        )
        if len(effect_paths) != EXPECTED_BUNDLES:
            return False, (
                f"expected {EXPECTED_BUNDLES} skilleffecttable bundles, "
                f"found {len(effect_paths)}"
            )
        if len(skill_paths) != EXPECTED_BUNDLES:
            return False, (
                f"expected {EXPECTED_BUNDLES} skilldata bundles, "
                f"found {len(skill_paths)}"
            )

        for path in effect_paths:
            rows = _load_bundle_rows(archive.read(path))
            for effect_id in _TARGET_EFFECT_SHAPES:
                row = _unique_row(
                    rows,
                    "_skillEffectId",
                    effect_id,
                    path,
                    "Guild Raid set effect",
                )
                _validate_effect_shape(row, effect_id, path)

        for path in skill_paths:
            rows = _load_bundle_rows(archive.read(path))
            suffix = _skilldata_locale_suffix(path)
            for skill_id, effect01, effect02, tooltip_map in (
                (
                    HAIL_PIECE2_SKILL_ID,
                    HAIL_PIECE2_EFFECT_ID,
                    -1,
                    None,
                ),
                (
                    HAIL_PIECE3_SKILL_ID,
                    HAIL_PIECE3_ATTACK_EFFECT_ID,
                    HAIL_PIECE3_SCORE_EFFECT_ID,
                    None,
                ),
                (
                    PEACE_PIECE2_SKILL_ID,
                    PEACE_PIECE2_EFFECT_ID,
                    -1,
                    _PEACE_PIECE2_TOOLTIPS,
                ),
                (
                    PEACE_PIECE3_SKILL_ID,
                    PEACE_PIECE3_TURNS_EFFECT_ID,
                    PEACE_PIECE3_REFLECT_EFFECT_ID,
                    _PEACE_PIECE3_TOOLTIPS,
                ),
            ):
                row = _unique_row(
                    rows, "_skillId", skill_id, path, "Guild Raid set skill"
                )
                if not (
                    _value_matches(row, "_effect01", effect01)
                    and _value_matches(row, "_effect02", effect02)
                    and _value_matches(row, "_effect03", -1)
                    and _value_matches(row, "_effect04", -1)
                ):
                    return False, f"skill {skill_id} has unexpected bindings in {path}"
                if tooltip_map is not None:
                    expected = _expected_tooltip(suffix, tooltip_map)
                    current = row.get("_tooltip")
                    if expected is None:
                        if str(current) != _PLACEHOLDER_TOOLTIP:
                            return False, (
                                f"skill {skill_id} placeholder tooltip changed "
                                f"in {path}: {current!r}"
                            )
                    elif str(current) != expected:
                        return False, (
                            f"skill {skill_id} tooltip mismatch in {path}: "
                            f"{current!r}"
                        )
    except Exception as exc:  # noqa: BLE001
        return False, f"Guild Raid set buffs incomplete: {exc}"

    return (
        True,
        "8 skilleffecttable + 8 skilldata bundles verified "
        "(Hail 5%/8,000/10%; Peace 30,000 Defense ignore + 40% reflect)",
    )
