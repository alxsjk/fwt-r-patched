"""Unit and reference-archive checks for Feature 03.21: Equipment Book hidden sets."""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import PatchOptions
from core.equipment_book_visibility import (
    EQUIP_HIDE_PATH,
    HIDDEN_SET_CODES,
    ICON_LESS_HIDDEN_SET_CODES,
    VISIBLE_HIDDEN_SET_CODES,
    _mutate_hide_rows,
    inspect_equipment_book_visibility_assets,
    prepare_equipment_book_visibility_assets,
)


def _rows(collection: int = 1) -> list[dict[str, Any]]:
    rows = [
        {"_equipId": code, "_type": 1, "_collection": collection, "_loading": 1}
        for code in sorted(HIDDEN_SET_CODES)
    ]
    rows.append({"_equipId": 99999, "_type": 1, "_collection": 0, "_loading": 1})
    return rows


def test_clears_only_the_icon_bearing_hidden_sets_and_keeps_cut_content_hidden() -> None:
    rows = _rows()
    changed = _mutate_hide_rows(rows)
    assert changed == len(VISIBLE_HIDDEN_SET_CODES) == 5
    assert len(rows) == len(HIDDEN_SET_CODES) + 1
    for row in rows:
        if row["_equipId"] in VISIBLE_HIDDEN_SET_CODES:
            assert row["_collection"] == 0
        elif row["_equipId"] in ICON_LESS_HIDDEN_SET_CODES:
            assert row["_collection"] == 1
        else:
            assert row["_collection"] == 0
        assert row["_loading"] == 1
        assert row["_type"] == 1


def test_mutation_is_idempotent() -> None:
    rows = _rows()
    _mutate_hide_rows(rows)
    snapshot = copy.deepcopy(rows)
    assert _mutate_hide_rows(rows) == 0
    assert rows == snapshot


def test_mutation_rejects_missing_malformed_or_unhidden_cut_rows() -> None:
    rows = _rows()
    rows.pop(0)
    with pytest.raises(ValueError, match="missing hidden set rows"):
        _mutate_hide_rows(rows)
    rows = _rows()
    rows[0]["_collection"] = 2
    with pytest.raises(ValueError, match="unexpected equiphidetable flags"):
        _mutate_hide_rows(rows)
    rows = _rows()
    rows[0]["_type"] = 2
    with pytest.raises(ValueError, match="unexpected equiphidetable row type"):
        _mutate_hide_rows(rows)
    rows = _rows()
    cut_code = next(iter(ICON_LESS_HIDDEN_SET_CODES))
    for row in rows:
        if row["_equipId"] == cut_code:
            row["_collection"] = 0
    with pytest.raises(ValueError, match="icon-less cut-content set row must stay hidden"):
        _mutate_hide_rows(rows)


def test_wiring_requests_the_resource_archive_and_the_inspector_key() -> None:
    from core.apk_tooling import needs_resource_archive_patch
    from core.patch_inspector import expected_feature_keys

    options = PatchOptions(equipment_book_all_sets=True)
    assert needs_resource_archive_patch(options) is True
    keys = expected_feature_keys(options)
    assert keys["equipment_book_all_sets"] == (
        "Equipment Book Hidden-Set Visibility (issue #19)"
    )
    assert needs_resource_archive_patch(PatchOptions()) is False


def test_inspector_rejects_an_archive_without_the_target_bundle() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("files/Resources/datatable/skilldata.unity3d", b"placeholder")
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_equipment_book_visibility_assets(archive)
    assert not active
    assert "equiphidetable" in details


@pytest.mark.integration
def test_reference_archive_round_trip_and_idempotence(reference_apk: Path) -> None:
    with zipfile.ZipFile(reference_apk) as apk:
        stream = apk.open("assets/fwt_resources_v1.zip")
        with zipfile.ZipFile(stream) as archive:
            active, details = inspect_equipment_book_visibility_assets(archive)
            assert not active, details
            patched = prepare_equipment_book_visibility_assets(archive)
            assert set(patched) == {EQUIP_HIDE_PATH}
            assert prepare_equipment_book_visibility_assets(
                archive, existing_replacements=patched
            ) == {}

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(EQUIP_HIDE_PATH, patched[EQUIP_HIDE_PATH])
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_equipment_book_visibility_assets(archive)
        assert active, details
