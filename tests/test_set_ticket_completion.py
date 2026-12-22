"""Unit and reference-archive checks for Feature 03.20: standard set ticket completion."""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import PatchOptions
from core.set_ticket_completion import (
    AUDITED_MISSING_SETS_BY_STAR,
    EQUIP_SELECT_PATH,
    HERO_EXCLUSIVE_SETS_BY_STAR,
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


def test_standard_scope_excludes_the_81_hero_exclusive_sets() -> None:
    assert {star: len(groups) for star, groups in MISSING_SETS_BY_STAR.items()} == {
        4: 11,
        5: 13,
        6: 0,
    }
    assert sum(len(groups) for groups in MISSING_SETS_BY_STAR.values()) == 24
    assert {star: len(groups) for star, groups in HERO_EXCLUSIVE_SETS_BY_STAR.items()} == {
        4: 1,
        5: 11,
        6: 69,
    }
    assert sum(len(groups) for groups in HERO_EXCLUSIVE_SETS_BY_STAR.values()) == 81
    assert {star: len(groups) for star, groups in AUDITED_MISSING_SETS_BY_STAR.items()} == {
        4: 12,
        5: 24,
        6: 69,
    }
    assert sum(len(groups) for groups in AUDITED_MISSING_SETS_BY_STAR.values()) == 105
    standard = {g for groups in MISSING_SETS_BY_STAR.values() for g in groups}
    hero = {g for groups in HERO_EXCLUSIVE_SETS_BY_STAR.values() for g in groups}
    audited = {g for groups in AUDITED_MISSING_SETS_BY_STAR.values() for g in groups}
    assert standard.isdisjoint(hero)
    assert standard | hero == audited
    # Hero-exclusive examples must not be part of the default 03.20 scope.
    for group_id in (2105, 3101, 3521, 5557):
        assert group_id in hero
        assert group_id not in standard
    assert TICKET_LISTS_BY_STAR == {
        4: (10001, 10004),
        5: (10002, 10005),
        6: (10003, 10006),
    }
    assert len(required_ticket_rows()) == 48
    assert 4028 not in audited


def test_select_codes_use_bcd_hex_group_ids() -> None:
    assert encode_select_code(1002) == 0x1002
    assert encode_select_code(5005) == 20485
    assert encode_select_code(5557) == 0x5557
    with pytest.raises(ValueError, match="not decimal"):
        encode_select_code(-1)


def test_mutation_adds_only_the_standard_rows_and_keeps_existing_rows() -> None:
    rows = _sample_rows()
    changed = _mutate_select_rows(rows)
    assert changed == 48
    assert len(rows) == 50
    existing = {(row["_equipListId"], row["_equipCode"]) for row in rows}
    assert (10001, 20485) in existing
    assert (10004, 4028) in existing
    assert (10001, encode_select_code(1106)) in existing
    assert (10005, encode_select_code(5107)) in existing
    # Existing rows stay at the front; added rows are appended in group-id order.
    assert rows[:2] == _sample_rows()
    assert rows[2:4] == [
        {"_equipListId": 10001, "_equipCode": encode_select_code(1106)},
        {"_equipListId": 10001, "_equipCode": encode_select_code(1504)},
    ]
    for hero_group in (2105, 3101, 3521, 5557):
        code = encode_select_code(hero_group)
        assert (10001, code) not in existing
        assert (10002, code) not in existing
        assert (10003, code) not in existing
        assert (10004, code) not in existing
        assert (10005, code) not in existing
        assert (10006, code) not in existing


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
        "Set Selection Ticket Completion (issue #19 standard missing sets)"
    )
    assert "hero_exclusive_set_tickets" not in keys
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
