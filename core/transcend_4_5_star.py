"""4★ and 5★ equipment transcendence past +15 to +26 (Feature 03.31, issue #18).

Stock ``transcendtable.unity3d`` caps ``_equipType == 1`` with ``_secretGrade``
``0``/``1``/``2`` (3★/4★/5★) at ``_transcendMax == 10`` while ``_secretGrade == 3``
(6★) reaches ``16``.  Likewise, ``transcendenchant.unity3d`` only carries
``+16..+26`` stat rows for ``_secretgrade == 3`` (594 rows: 54 weapon-kind/grade
pairs across levels 16..26).

In the stock ``+11..+15`` rows, 4★ (``_secretgrade == 1``) scales every stat by
``0.60`` relative to 6★ and 5★ (``_secretgrade == 2``) scales every stat by
``0.75``.  This module raises ``_transcendMax`` from ``10`` to ``16`` for
``_secretGrade`` ``1`` and ``2`` and clones the 594 ``+16..+26`` 6★ rows at the
same ``0.60`` / ``0.75`` factors (1,188 new rows, total 3,132), preserving
monotonic ``4★ <= 5★ <= 6★`` progression without touching 3★, Runes, or 6★.
``transcendovertable.unity3d`` is already keyed solely by level (15..25 -> 16..26)
and needs no change.  The patch is idempotent and fails closed on unexpected data.
"""
from __future__ import annotations

import struct
import zipfile
from typing import Any

TRANSCEND_TABLE_PATH = "files/Resources/datatable/transcendtable.unity3d"
TRANSCEND_ENCHANT_PATH = "files/Resources/datatable/transcendenchant.unity3d"

TARGET_SECRET_GRADES: tuple[int, ...] = (1, 2)
TIER_SCALE_FACTORS: dict[int, float] = {1: 0.60, 2: 0.75}

STOCK_LOWER_TRANSCEND_MAX = 10
TARGET_TRANSCEND_MAX = 16
STOCK_RUNE_TRANSCEND_MAX = 2
OVER_ENCHANT_MIN = 16
OVER_ENCHANT_MAX = 26

INT_STAT_FIELDS: tuple[str, ...] = ("_ap", "_hp", "_cp")
FLOAT_STAT_FIELDS: tuple[str, ...] = (
    "_mastery",
    "_cr",
    "_dr",
    "_dgr",
    "_hr",
    "_car",
    "_cadr",
)
_FLOAT_TOLERANCE = 1e-6


def _f32(value: float) -> float:
    return float(struct.unpack("<f", struct.pack("<f", value))[0])


def _row_key(row: dict[str, Any]) -> tuple[int, int, int, int, int]:
    return (
        int(row["_equipType"]),
        int(row["_weaponKind"]),
        int(row["_grade"]),
        int(row["_secretgrade"]),
        int(row["_enchantNum"]),
    )


def _scale_transcend_row(
    donor: dict[str, Any], target_secret_grade: int
) -> dict[str, Any]:
    factor = TIER_SCALE_FACTORS[target_secret_grade]
    row = dict(donor)
    row["_secretgrade"] = target_secret_grade
    for field in INT_STAT_FIELDS:
        row[field] = int(round(int(donor[field]) * factor))
    for field in FLOAT_STAT_FIELDS:
        row[field] = _f32(round(float(donor[field]) * factor, 4))
    return row


def _rows_match_stats(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    for field in INT_STAT_FIELDS:
        if int(actual[field]) != int(expected[field]):
            return False
    return all(
        abs(float(actual[field]) - float(expected[field])) <= _FLOAT_TOLERANCE
        for field in FLOAT_STAT_FIELDS
    )


def _assert_transcend_table_row(row: dict[str, Any]) -> tuple[int, int, int]:
    equip_type = row.get("_equipType")
    secret_grade = row.get("_secretGrade")
    transcend_max = row.get("_transcendMax")
    if (
        not isinstance(equip_type, int)
        or not isinstance(secret_grade, int)
        or not isinstance(transcend_max, int)
    ):
        raise ValueError(f"unexpected transcendtable row shape: {row!r}")
    return equip_type, secret_grade, transcend_max


def _mutate_transcend_table_rows(rows: list[dict[str, Any]]) -> int:
    """Raises ``_transcendMax`` from 10 to 16 for 4★/5★ equipment only."""
    seen_targets: set[int] = set()
    changed = 0
    for row in rows:
        equip_type, secret_grade, transcend_max = _assert_transcend_table_row(row)
        if equip_type == 1 and secret_grade == 0:
            if transcend_max != STOCK_LOWER_TRANSCEND_MAX:
                raise ValueError(
                    f"unexpected 3-star _transcendMax: {transcend_max} "
                    f"(expected {STOCK_LOWER_TRANSCEND_MAX})"
                )
        elif equip_type == 1 and secret_grade == 3:
            if transcend_max != TARGET_TRANSCEND_MAX:
                raise ValueError(
                    f"unexpected 6-star _transcendMax: {transcend_max} "
                    f"(expected {TARGET_TRANSCEND_MAX})"
                )
        elif equip_type == 2 and secret_grade == 255:
            if transcend_max != STOCK_RUNE_TRANSCEND_MAX:
                raise ValueError(
                    f"unexpected rune _transcendMax: {transcend_max} "
                    f"(expected {STOCK_RUNE_TRANSCEND_MAX})"
                )
        elif equip_type == 1 and secret_grade in TARGET_SECRET_GRADES:
            seen_targets.add(secret_grade)
            if transcend_max not in (STOCK_LOWER_TRANSCEND_MAX, TARGET_TRANSCEND_MAX):
                raise ValueError(
                    f"unexpected _transcendMax for secretGrade={secret_grade}: {transcend_max}"
                )
            if transcend_max == STOCK_LOWER_TRANSCEND_MAX:
                row["_transcendMax"] = TARGET_TRANSCEND_MAX
                changed += 1
    missing = set(TARGET_SECRET_GRADES) - seen_targets
    if missing:
        raise ValueError(
            f"transcendtable is missing target secretGrade rows: {sorted(missing)}"
        )
    return changed


def _mutate_transcend_enchant_rows(rows: list[dict[str, Any]]) -> int:
    """Clones +16..+26 6★ rows for 4★ (×0.60) and 5★ (×0.75) idempotently."""
    lookup: dict[tuple[int, int, int, int, int], dict[str, Any]] = {}
    for row in rows:
        key = _row_key(row)
        if key in lookup:
            raise ValueError(f"duplicate transcendenchant key: {key!r}")
        lookup[key] = row

    donors = sorted(
        (
            row
            for row in rows
            if int(row["_equipType"]) == 1
            and int(row["_secretgrade"]) == 3
            and OVER_ENCHANT_MIN <= int(row["_enchantNum"]) <= OVER_ENCHANT_MAX
        ),
        key=lambda r: (int(r["_weaponKind"]), int(r["_grade"]), int(r["_enchantNum"])),
    )
    if not donors:
        raise ValueError("transcendenchant has no 6-star +16..+26 donor rows")

    changed = 0
    for target_sg in TARGET_SECRET_GRADES:
        for donor in donors:
            expected = _scale_transcend_row(donor, target_sg)
            key = _row_key(expected)
            existing = lookup.get(key)
            if existing is not None:
                if not _rows_match_stats(existing, expected):
                    raise ValueError(
                        f"existing transcendenchant row mismatch for {key!r}"
                    )
                continue
            rows.append(expected)
            lookup[key] = expected
            changed += 1
    return changed


def prepare_transcend_4_5_star_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepares ``transcendtable.unity3d`` and ``transcendenchant.unity3d`` for 03.31."""
    from core.alex_rebalance import _save_and_verify_bundle

    replacements: dict[str, bytes] = {}
    for path, mutator in (
        (TRANSCEND_TABLE_PATH, _mutate_transcend_table_rows),
        (TRANSCEND_ENCHANT_PATH, _mutate_transcend_enchant_rows),
    ):
        if path not in archive.namelist():
            raise ValueError(f"missing {path} in the resource archive")
        source = archive.read(path)
        if existing_replacements and path in existing_replacements:
            source = existing_replacements[path]

        def mutate(
            rows: list[dict[str, Any]],
            fn: Any = mutator,
        ) -> tuple[bool, list[dict[str, Any]]]:
            return fn(rows) > 0, rows

        patched = _save_and_verify_bundle(path, source, mutate)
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


def inspect_transcend_4_5_star_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verifies 4★/5★ transcend caps and scaled +16..+26 stat rows."""
    try:
        for path in (TRANSCEND_TABLE_PATH, TRANSCEND_ENCHANT_PATH):
            if path not in archive.namelist():
                return False, f"{path} missing from the resource archive"

        table_rows = _load_rows(archive.read(TRANSCEND_TABLE_PATH))
        seen_targets: dict[int, int] = {}
        for row in table_rows:
            equip_type, secret_grade, transcend_max = _assert_transcend_table_row(row)
            if equip_type == 1 and secret_grade == 0 and transcend_max != STOCK_LOWER_TRANSCEND_MAX:
                return False, f"3-star _transcendMax changed unexpectedly: {transcend_max}"
            if equip_type == 1 and secret_grade == 3 and transcend_max != TARGET_TRANSCEND_MAX:
                return False, f"6-star _transcendMax changed unexpectedly: {transcend_max}"
            if equip_type == 2 and secret_grade == 255 and transcend_max != STOCK_RUNE_TRANSCEND_MAX:
                return False, f"rune _transcendMax changed unexpectedly: {transcend_max}"
            if equip_type == 1 and secret_grade in TARGET_SECRET_GRADES:
                seen_targets[secret_grade] = transcend_max

        if set(seen_targets) != set(TARGET_SECRET_GRADES):
            return False, f"transcendtable missing target secretGrade rows: {seen_targets}"
        wrong_caps = {sg: val for sg, val in seen_targets.items() if val != TARGET_TRANSCEND_MAX}
        if wrong_caps:
            return False, f"transcendtable still capped below {TARGET_TRANSCEND_MAX}: {wrong_caps}"

        enchant_rows = _load_rows(archive.read(TRANSCEND_ENCHANT_PATH))
        lookup: dict[tuple[int, int, int, int, int], dict[str, Any]] = {
            _row_key(row): row for row in enchant_rows
        }
        donors = [
            row
            for row in enchant_rows
            if int(row["_equipType"]) == 1
            and int(row["_secretgrade"]) == 3
            and OVER_ENCHANT_MIN <= int(row["_enchantNum"]) <= OVER_ENCHANT_MAX
        ]
        if not donors:
            return False, "transcendenchant missing 6-star +16..+26 donor rows"

        missing = 0
        mismatched = 0
        non_monotonic = 0
        for donor in donors:
            row_4 = lookup.get((1, int(donor["_weaponKind"]), int(donor["_grade"]), 1, int(donor["_enchantNum"])))
            row_5 = lookup.get((1, int(donor["_weaponKind"]), int(donor["_grade"]), 2, int(donor["_enchantNum"])))
            if row_4 is None or row_5 is None:
                missing += int(row_4 is None) + int(row_5 is None)
                continue
            exp_4 = _scale_transcend_row(donor, 1)
            exp_5 = _scale_transcend_row(donor, 2)
            if not _rows_match_stats(row_4, exp_4) or not _rows_match_stats(row_5, exp_5):
                mismatched += 1
                continue
            for field in (*INT_STAT_FIELDS, *FLOAT_STAT_FIELDS):
                if not (float(row_4[field]) <= float(row_5[field]) <= float(donor[field])):
                    non_monotonic += 1
                    break

        if missing or mismatched or non_monotonic:
            return False, (
                f"transcendenchant incomplete: missing={missing}, "
                f"mismatched={mismatched}, non_monotonic={non_monotonic}"
            )
        return True, (
            f"transcendtable + transcendenchant verified "
            f"({len(donors)} × 2 over-transcend rows for 4★/5★)"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"4★/5★ transcend check failed: {exc}"
