"""Equipment set Mastery and Counter-attack flat-attribute rebalance (Feature 03.19).

Issue #23: the three flat equipment-set families left out of 03.18 -- Mastery
(``_skillEffectType`` 90), Counter-attack rate (83) and Counter-attack damage (85).

Rule: ``new = current x 2 x star factor``, then rounded up to the next multiple of 50 in
display units (``_effectValueType`` 4 is raw x10,000).  The x2 multiplier is the same tier
used for Defense / Crit rate / Dodge in issue #21, and the star factor is the issue #15
rule: 3-star and 4-star 0.60, 5-star 0.75, 6-star 1.00; Platinum and Soul Gear 1.00.

Scope: 27 flat effect rows in 19 sets across the eight localized ``skilleffecttable*``
bundles, plus one stacking cap (``152047652`` Mastery 1,000 -> 1,500).  All eight locales
ship the same 27 rows with identical values.  Row ``152047700`` is shared by three 6-star
sets at the same tier, so no clones, skill repoints or tooltip edits are needed.  The two
percentage Counter-attack damage rows (``Iron Fist from the East`` 3pc 40% and
``Outer Space!`` 2pc 50%) stay stock.

Every stock value is asserted before the edit and the patched bundle is re-read to prove
``decoded == expected`` (``core.alex_rebalance._save_and_verify_bundle``).
"""
from __future__ import annotations

import re
import struct
import zipfile
from typing import Any

SKILLEFFECT_PATH_RE = re.compile(
    r"files/Resources/datatable/skilleffecttable([a-z]*)\.unity3d"
)
EXPECTED_BUNDLES = 8

SUPPORTED_LOCALES: frozenset[str] = frozenset(
    {"", "chinese", "english", "german", "japanese", "spanish", "thai", "vietnamese"}
)

#: effect_id -> (stock value, patched value, stock cap, patched cap).  Cap -1.0 = none.
#: Patched values and caps are rounded up to the next multiple of 50 in display units
#: (value type 4 is raw x10,000) after the x2 multiplier and star factor.
MASTERY_COUNTER_TARGETS: dict[int, tuple[float, float, float, float]] = {
    152047700: (0.5, 1.0, -1.0, -1.0),  # CounterRate Iron Fist from the East 2pc (shared by 3 6-star sets)
    152080405: (0.00800000037997961, 0.01, -1.0, -1.0),  # CounterRate Dogged Recruit's Combat Equipment 2pc
    152080406: (0.012000000104308128, 0.015, -1.0, -1.0),  # CounterRate Dogged Recruit's Combat Equipment 3pc
    153128981: (0.009999999776482582, 0.015, -1.0, -1.0),  # CounterRate Dogged Soldier Combat Equipment 2pc
    153128982: (0.014999999664723873, 0.02, -1.0, -1.0),  # CounterRate Dogged Soldier Combat Equipment 3pc
    154144805: (0.800000011920929, 1.2, -1.0, -1.0),  # CounterRate Outer Space! 3pc
    154177557: (0.012000000104308128, 0.015, -1.0, -1.0),  # CounterRate Dogged Cadet Combat Equipment 2pc
    154177558: (0.017999999225139618, 0.025, -1.0, -1.0),  # CounterRate Dogged Cadet Combat Equipment 3pc
    155226133: (0.014000000432133675, 0.02, -1.0, -1.0),  # CounterRate Dogged Sergeant Combat Equipment 2pc
    155226134: (0.020999999716877937, 0.03, -1.0, -1.0),  # CounterRate Dogged Sergeant Combat Equipment 3pc
    156242019: (-1.899999976158142, -3.8, -1.0, -1.0),  # CounterRate Oblivious Past 3pc
    156274709: (0.01600000075995922, 0.02, -1.0, -1.0),  # CounterRate Dogged Officer Combat Equipment 2pc
    156274710: (0.024000000208616257, 0.03, -1.0, -1.0),  # CounterRate Dogged Officer Combat Equipment 3pc
    152047716: (0.10000000149011612, 0.12, -1.0, -1.0),  # CounterDamage Survival of the Fittest 3pc
    152080407: (0.0560000017285347, 0.07, -1.0, -1.0),  # CounterDamage Vengeful Recruit's Combat Equipment 2pc
    152080408: (0.08399999886751175, 0.105, -1.0, -1.0),  # CounterDamage Vengeful Recruit's Combat Equipment 3pc
    153128983: (0.057999998331069946, 0.07, -1.0, -1.0),  # CounterDamage Vengeful Soldier Combat Equipment 2pc
    153128984: (0.08699999749660492, 0.105, -1.0, -1.0),  # CounterDamage Vengeful Soldier Combat Equipment 3pc
    154177559: (0.06599999964237213, 0.08, -1.0, -1.0),  # CounterDamage Vengeful Cadet Combat Equipment 2pc
    154177560: (0.0989999994635582, 0.12, -1.0, -1.0),  # CounterDamage Vengeful Cadet Combat Equipment 3pc
    155226135: (0.07400000095367432, 0.09, -1.0, -1.0),  # CounterDamage Vengeful Sergeant Combat Equipment 2pc
    155226136: (0.11100000143051147, 0.135, -1.0, -1.0),  # CounterDamage Vengeful Sergeant Combat Equipment 3pc
    156274711: (0.0820000022649765, 0.1, -1.0, -1.0),  # CounterDamage Vengeful Officer Combat Equipment 2pc
    156274712: (0.12300000339746475, 0.15, -1.0, -1.0),  # CounterDamage Vengeful Officer Combat Equipment 3pc
    152047652: (0.10000000149011612, 0.15, 0.10000000149011612, 0.15),  # Mastery Super Ranger: Yellow 3pc
    153096311: (0.2150000035762787, 0.325, -1.0, -1.0),  # Mastery Hot Hot Summer 2pc
    26284034: (0.20000000298023224, 0.4, -1.0, -1.0),  # Mastery Past-seeking Traveler 1pc
}

#: effect_id -> (_skillEffectType, _parameterKind, _effectValueType).
EXPECTED_ROW_SPEC: dict[int, tuple[int, int, int]] = {
    152047700: (83, 255, 4),
    152080405: (83, 255, 4),
    152080406: (83, 255, 4),
    153128981: (83, 255, 4),
    153128982: (83, 255, 4),
    154144805: (83, 255, 4),
    154177557: (83, 255, 4),
    154177558: (83, 255, 4),
    155226133: (83, 255, 4),
    155226134: (83, 255, 4),
    156242019: (83, 255, 4),
    156274709: (83, 255, 4),
    156274710: (83, 255, 4),
    152047716: (85, 255, 4),
    152080407: (85, 255, 4),
    152080408: (85, 255, 4),
    153128983: (85, 255, 4),
    153128984: (85, 255, 4),
    154177559: (85, 255, 4),
    154177560: (85, 255, 4),
    155226135: (85, 255, 4),
    155226136: (85, 255, 4),
    156274711: (85, 255, 4),
    156274712: (85, 255, 4),
    152047652: (90, 255, 4),
    153096311: (90, 255, 4),
    26284034: (90, 255, 4),
}


def _f32(value: float) -> float:
    return float(struct.unpack("<f", struct.pack("<f", value))[0])


def _close(actual: Any, expected: float) -> bool:
    try:
        value = float(actual)
    except (TypeError, ValueError):
        return False
    return abs(value - expected) <= max(1e-6, abs(expected) * 1e-6)


def _locale_suffix(path: str) -> str:
    match = SKILLEFFECT_PATH_RE.fullmatch(path)
    if match is None or match.group(1) not in SUPPORTED_LOCALES:
        raise ValueError(f"Unsupported bundle path: {path}")
    return match.group(1)


def _assert_supported_row(row: dict[str, Any], effect_id: int, path: str) -> None:
    """Assert the row is still the exact flat row this feature expects."""
    expected = EXPECTED_ROW_SPEC.get(effect_id)
    if expected is None:
        raise ValueError(f"unknown flat effect {effect_id} in {path}")
    shape = (
        row.get("_skillEffectType"),
        row.get("_parameterKind"),
        row.get("_effectValueType"),
    )
    if shape != expected:
        raise ValueError(
            f"flat effect {effect_id} in {path} is no longer a supported flat row "
            f"(shape={shape!r}, expected {expected!r})"
        )


def _mutate_effect_rows(rows: list[dict[str, Any]], path: str) -> int:
    """Rescale the 27 flat Mastery / Counter-attack rows and the one cap."""
    _locale_suffix(path)
    changed = 0
    for effect_id, (stock, target, stock_cap, target_cap) in MASTERY_COUNTER_TARGETS.items():
        matches = [row for row in rows if row.get("_skillEffectId") == effect_id]
        if not matches:
            raise ValueError(f"flat effect {effect_id} missing in {path}")
        if len(matches) != 1:
            raise ValueError(
                f"flat effect {effect_id} appears {len(matches)} times in {path}"
            )
        row = matches[0]
        _assert_supported_row(row, effect_id, path)
        current = row.get("_effectValue")
        if not _close(current, target):
            if not _close(current, stock):
                raise ValueError(
                    f"unexpected stock value for flat effect {effect_id} in {path}: "
                    f"{current!r}"
                )
            row["_effectValue"] = _f32(target)
            changed += 1
        cap = row.get("_maxParameterValue")
        if stock_cap >= 0:
            if not _close(cap, target_cap):
                if not _close(cap, stock_cap):
                    raise ValueError(
                        f"unexpected stock cap for flat effect {effect_id} in {path}: "
                        f"{cap!r}"
                    )
                row["_maxParameterValue"] = _f32(target_cap)
                changed += 1
        elif not _close(cap, -1.0):
            raise ValueError(f"flat effect {effect_id} in {path} grew a cap: {cap!r}")
    return changed


def prepare_equipment_mastery_counter_rebalance_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare the eight localized effect tables for feature 03.19."""
    from core.alex_rebalance import _save_and_verify_bundle

    names = archive.namelist()
    effect_paths = sorted(p for p in names if SKILLEFFECT_PATH_RE.fullmatch(p))
    if len(effect_paths) != EXPECTED_BUNDLES:
        raise ValueError(
            f"Expected {EXPECTED_BUNDLES} localized skilleffecttable bundles, "
            f"found {len(effect_paths)}"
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

        patched = _save_and_verify_bundle(path, read_source(path), mutate_effects)
        if patched is not None:
            replacements[path] = patched
    return replacements


def _load_rows(source: bytes) -> list[dict[str, Any]]:
    import UnityPy

    from core.apk_tooling import _decrypt_datatable

    clear, _key, _iv = _decrypt_datatable(source)
    objects = [o for o in UnityPy.load(clear).objects if o.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count: {len(objects)}")
    return objects[0].read_typetree().get("_data") or []


def inspect_equipment_mastery_counter_rebalance_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verify feature 03.19 across the eight localized effect bundles."""
    try:
        names = archive.namelist()
        effect_paths = sorted(p for p in names if SKILLEFFECT_PATH_RE.fullmatch(p))
        if len(effect_paths) != EXPECTED_BUNDLES:
            return False, (
                f"expected {EXPECTED_BUNDLES} skilleffecttable bundles, "
                f"found {len(effect_paths)}"
            )
        for path in effect_paths:
            _locale_suffix(path)
            rows = _load_rows(archive.read(path))
            by_id: dict[int, dict[str, Any]] = {
                int(row["_skillEffectId"]): row
                for row in rows
                if row.get("_skillEffectId") is not None
            }
            for effect_id, (_stock, target, stock_cap, target_cap) in (
                MASTERY_COUNTER_TARGETS.items()
            ):
                row = by_id.get(effect_id)
                if row is None:
                    return False, f"flat effect {effect_id} missing in {path}"
                try:
                    _assert_supported_row(row, effect_id, path)
                except ValueError as exc:
                    return False, str(exc)
                if not _close(row.get("_effectValue"), target):
                    return False, (
                        f"flat effect {effect_id} is {row.get('_effectValue')!r} in {path}"
                    )
                expected_cap = target_cap if stock_cap >= 0 else -1.0
                if not _close(row.get("_maxParameterValue"), expected_cap):
                    return False, (
                        f"flat effect {effect_id} cap is "
                        f"{row.get('_maxParameterValue')!r} in {path}"
                    )
        return True, (
            "8 bundles verified: 27 flat set rows + 1 cap rescaled, rounded up to 50"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"Equipment Mastery/Counter rebalance check failed: {exc}"
