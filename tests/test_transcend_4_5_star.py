"""Unit and reference-archive checks for Feature 03.31: 4★/5★ transcend to +26."""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import PatchOptions
from core.transcend_4_5_star import (
    FLOAT_STAT_FIELDS,
    INT_STAT_FIELDS,
    OVER_ENCHANT_MAX,
    OVER_ENCHANT_MIN,
    TRANSCEND_ENCHANT_PATH,
    TRANSCEND_TABLE_PATH,
    _mutate_transcend_enchant_rows,
    _mutate_transcend_table_rows,
    inspect_transcend_4_5_star_assets,
    prepare_transcend_4_5_star_assets,
)


def _table_rows() -> list[dict[str, Any]]:
    return [
        {"_equipType": 255, "_secretGrade": 255, "_transcendMax": 0},
        {"_equipType": 1, "_secretGrade": 0, "_transcendMax": 10},
        {"_equipType": 1, "_secretGrade": 1, "_transcendMax": 10},
        {"_equipType": 1, "_secretGrade": 2, "_transcendMax": 10},
        {"_equipType": 1, "_secretGrade": 3, "_transcendMax": 16},
        {"_equipType": 2, "_secretGrade": 255, "_transcendMax": 2},
    ]


def _enchant_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for level in range(OVER_ENCHANT_MIN, OVER_ENCHANT_MAX + 1):
        rows.append(
            {
                "_weaponKind": 1,
                "_grade": 5,
                "_equipType": 1,
                "_secretgrade": 3,
                "_enchantNum": level,
                "_ap": 3000 + (level - 15) * 600,
                "_mastery": 0.0,
                "_cr": 0.0,
                "_dr": 0.0,
                "_hp": 0,
                "_dgr": 0.0,
                "_hr": 0.0134 * (level - 10),
                "_car": 0.0,
                "_cadr": 0.0,
                "_cp": 1120 + (level - 15) * 224,
            }
        )
    return rows


def test_transcend_table_mutation_updates_only_4_and_5_star_and_is_idempotent() -> None:
    rows = _table_rows()
    assert _mutate_transcend_table_rows(rows) == 2
    by_key = {(r["_equipType"], r["_secretGrade"]): r["_transcendMax"] for r in rows}
    assert by_key == {
        (255, 255): 0,
        (1, 0): 10,
        (1, 1): 16,
        (1, 2): 16,
        (1, 3): 16,
        (2, 255): 2,
    }
    snapshot = copy.deepcopy(rows)
    assert _mutate_transcend_table_rows(rows) == 0
    assert rows == snapshot


def test_transcend_table_mutation_fails_closed_on_missing_or_unexpected_rows() -> None:
    rows = _table_rows()
    rows.pop(2)  # drop secretGrade 1
    with pytest.raises(ValueError, match="missing target secretGrade"):
        _mutate_transcend_table_rows(rows)

    rows = _table_rows()
    rows[2]["_transcendMax"] = 12
    with pytest.raises(ValueError, match="unexpected _transcendMax"):
        _mutate_transcend_table_rows(rows)

    rows = _table_rows()
    rows[1]["_transcendMax"] = 16
    with pytest.raises(ValueError, match="unexpected 3-star _transcendMax"):
        _mutate_transcend_table_rows(rows)


def test_transcend_enchant_mutation_scales_60_75_monotonically_and_is_idempotent() -> None:
    rows = _enchant_rows()
    donor_count = len(rows)
    added = _mutate_transcend_enchant_rows(rows)
    assert added == donor_count * 2
    assert len(rows) == donor_count * 3

    lookup = {
        (r["_equipType"], r["_weaponKind"], r["_grade"], r["_secretgrade"], r["_enchantNum"]): r
        for r in rows
    }
    for level in range(OVER_ENCHANT_MIN, OVER_ENCHANT_MAX + 1):
        r4 = lookup[(1, 1, 5, 1, level)]
        r5 = lookup[(1, 1, 5, 2, level)]
        r6 = lookup[(1, 1, 5, 3, level)]
        assert r4["_ap"] == round(r6["_ap"] * 0.60)
        assert r5["_ap"] == round(r6["_ap"] * 0.75)
        for field in (*INT_STAT_FIELDS, *FLOAT_STAT_FIELDS):
            assert float(r4[field]) <= float(r5[field]) <= float(r6[field])

    snapshot = copy.deepcopy(rows)
    assert _mutate_transcend_enchant_rows(rows) == 0
    assert rows == snapshot


def test_transcend_enchant_mutation_rejects_mismatched_existing_row() -> None:
    rows = _enchant_rows()
    _mutate_transcend_enchant_rows(rows)
    for row in rows:
        if row["_secretgrade"] == 1 and row["_enchantNum"] == 16:
            row["_ap"] += 1
            break
    with pytest.raises(ValueError, match="mismatch"):
        _mutate_transcend_enchant_rows(rows)


def test_wiring_requests_resource_archive_and_inspector_key() -> None:
    from core.apk_tooling import needs_resource_archive_patch
    from core.patch_inspector import expected_feature_keys

    options = PatchOptions(transcend_4_5_star_26=True)
    assert needs_resource_archive_patch(options) is True
    keys = expected_feature_keys(options)
    assert keys["transcend_4_5_star_26"] == (
        "4★/5★ Equipment Transcend to +26 (issue #18)"
    )


def test_inspector_rejects_archive_missing_transcend_bundles() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("files/Resources/datatable/skilldata.unity3d", b"placeholder")
    buf.seek(0)
    with zipfile.ZipFile(buf) as archive:
        active, details = inspect_transcend_4_5_star_assets(archive)
    assert not active
    assert "transcendtable" in details


@pytest.mark.integration
def test_reference_archive_round_trip_and_idempotence(reference_apk: Path) -> None:
    with zipfile.ZipFile(reference_apk) as apk:
        stream = apk.open("assets/fwt_resources_v1.zip")
        with zipfile.ZipFile(stream) as archive:
            active, details = inspect_transcend_4_5_star_assets(archive)
            assert not active, details
            patched = prepare_transcend_4_5_star_assets(archive)
            assert set(patched) == {TRANSCEND_TABLE_PATH, TRANSCEND_ENCHANT_PATH}
            assert prepare_transcend_4_5_star_assets(
                archive, existing_replacements=patched
            ) == {}

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for path, blob in patched.items():
            archive.writestr(path, blob)
    buf.seek(0)
    with zipfile.ZipFile(buf) as archive:
        active, details = inspect_transcend_4_5_star_assets(archive)
        assert active, details
        assert "594 × 2" in details
