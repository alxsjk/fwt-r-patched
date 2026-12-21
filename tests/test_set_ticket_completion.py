"""Unit and reference-archive checks for Feature 03.20: set selection ticket completion."""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import PatchOptions
from core.set_ticket_completion import (
    EQUIP_SELECT_PATH,
    MISSING_SETS_BY_STAR,
    TICKET_LISTS_BY_STAR,
    _mutate_select_rows,
    encode_select_code,
    inspect_set_ticket_completion_assets,
    prepare_set_ticket_completion_assets,
    required_ticket_rows,
)


def _sample_rows() -> list[dict[str, Any]]:
    return [
        {"_equipListId": 10001, "_equipCode": 20485},  # group 5005, existing
        {"_equipListId": 10004, "_equipCode": 4028},  # Sacred Lands from feature 03.10
    ]


def test_missing_set_groups_and_target_lists_match_the_issue_19_audit() -> None:
    assert {star: len(groups) for star, groups in MISSING_SETS_BY_STAR.items()} == {
        4: 12,
        5: 24,
        6: 69,
    }
    assert sum(len(groups) for groups in MISSING_SETS_BY_STAR.values()) == 105
    assert TICKET_LISTS_BY_STAR == {
        4: (10001, 10004),
        5: (10002, 10005),
        6: (10003, 10006),
    }
    # Every missing group is unique and every group maps to two list rows.
    all_groups = [g for groups in MISSING_SETS_BY_STAR.values() for g in groups]
    assert len(all_groups) == len(set(all_groups))
    assert len(required_ticket_rows()) == 210
    # No Sacred Lands (4028) duplicate: it is covered by 03.10 and the rotation.
    assert 4028 not in all_groups


def test_select_codes_use_bcd_hex_group_ids() -> None:
    assert encode_select_code(1002) == 0x1002
    assert encode_select_code(5005) == 20485
    assert encode_select_code(5557) == 0x5557
    with pytest.raises(ValueError, match="not decimal"):
        encode_select_code(-1)


def test_mutation_adds_every_missing_row_and_keeps_existing_rows() -> None:
    rows = _sample_rows()
    changed = _mutate_select_rows(rows)
    assert changed == 210
    assert len(rows) == 212
    existing = {(row["_equipListId"], row["_equipCode"]) for row in rows}
    assert (10001, 20485) in existing
    assert (10004, 4028) in existing
    assert (10001, encode_select_code(1106)) in existing
    assert (10006, encode_select_code(5557)) in existing
    # Existing rows stay at the front; added rows are appended in group-id order.
    assert rows[:2] == _sample_rows()
    assert rows[2:4] == [
        {"_equipListId": 10001, "_equipCode": encode_select_code(1106)},
        {"_equipListId": 10001, "_equipCode": encode_select_code(1504)},
    ]


def test_mutation_is_idempotent() -> None:
    rows = _sample_rows()
    _mutate_select_rows(rows)
    snapshot = copy.deepcopy(rows)
    assert _mutate_select_rows(rows) == 0
    assert rows == snapshot


def test_mutation_rejects_malformed_rows() -> None:
    with pytest.raises(ValueError, match="unexpected equipselectlist row shape"):
        _mutate_select_rows([{"_equipListId": 10001}])


def test_wiring_requests_the_resource_archive_and_the_inspector_key() -> None:
    from core.apk_tooling import needs_resource_archive_patch
    from core.patch_inspector import expected_feature_keys

    options = PatchOptions(set_ticket_completion=True)
    assert needs_resource_archive_patch(options) is True
    keys = expected_feature_keys(options)
    assert keys["set_ticket_completion"] == (
        "Set Selection Ticket Completion (issue #19 missing sets)"
    )
    assert needs_resource_archive_patch(PatchOptions()) is False


def test_inspector_rejects_an_archive_without_the_target_bundle() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("files/Resources/datatable/skilldata.unity3d", b"placeholder")
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_set_ticket_completion_assets(archive)
    assert not active
    assert "equipselectlist" in details


@pytest.mark.integration
def test_reference_archive_round_trip_and_idempotence(reference_apk: Path) -> None:
    with zipfile.ZipFile(reference_apk) as apk:
        stream = apk.open("assets/fwt_resources_v1.zip")
        with zipfile.ZipFile(stream) as archive:
            active, details = inspect_set_ticket_completion_assets(archive)
            assert not active, details
            patched = prepare_set_ticket_completion_assets(archive)
            assert set(patched) == {EQUIP_SELECT_PATH}
            assert prepare_set_ticket_completion_assets(
                archive, existing_replacements=patched
            ) == {}

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(EQUIP_SELECT_PATH, patched[EQUIP_SELECT_PATH])
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_set_ticket_completion_assets(archive)
        assert active, details
