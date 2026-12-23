"""Unit and reference-archive checks for Feature 03.20: standard set ticket completion."""
from __future__ import annotations

import copy
import io
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import PatchOptions
from core.equipment_book_visibility import (
    ICON_LESS_HIDDEN_SET_CODES,
    VISIBLE_HIDDEN_SET_CODES,
)
from core.hero_exclusive_set_tickets import HERO_EXCLUSIVE_SETS_BY_STAR
from core.set_ticket_completion import (
    AUDITED_MISSING_SETS_BY_STAR,
    EQUIP_SELECT_PATH,
    MISSING_SETS_BY_STAR,
    TICKET_LISTS_BY_STAR,
    _load_rows,
    _mutate_select_rows,
    _mutate_ticket_rows,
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


def _bcd_group(code: int) -> int:
    """Decodes a BCD-hex table value back to its decimal set group id."""
    return int(f"{code:x}")


def test_standard_scope_excludes_hero_exclusive_and_iconless_sets() -> None:
    assert {star: len(groups) for star, groups in MISSING_SETS_BY_STAR.items()} == {
        4: 7,
        5: 18,
        6: 2,
    }
    assert sum(len(groups) for groups in MISSING_SETS_BY_STAR.values()) == 27
    assert {
        star: len(groups) for star, groups in HERO_EXCLUSIVE_SETS_BY_STAR.items()
    } == {
        4: 1,
        5: 5,
        6: 0,
    }
    assert sum(len(groups) for groups in HERO_EXCLUSIVE_SETS_BY_STAR.values()) == 6
    assert {
        star: len(groups) for star, groups in AUDITED_MISSING_SETS_BY_STAR.items()
    } == {
        4: 8,
        5: 23,
        6: 2,
    }
    assert sum(len(groups) for groups in AUDITED_MISSING_SETS_BY_STAR.values()) == 33
    standard = {g for groups in MISSING_SETS_BY_STAR.values() for g in groups}
    hero = {g for groups in HERO_EXCLUSIVE_SETS_BY_STAR.values() for g in groups}
    audited = {g for groups in AUDITED_MISSING_SETS_BY_STAR.values() for g in groups}
    assert standard.isdisjoint(hero)
    assert standard | hero == audited
    # Hero-exclusive examples must not be part of the default 03.20 scope.
    for group_id in (2105, 3504, 3521):
        assert group_id in hero
        assert group_id not in standard
    # 5141/5142/4107 have no shop row at all: they are default ticket rows now.
    for group_id in (4107, 5141, 5142):
        assert group_id in standard
        assert group_id not in hero
    # Icon-less cut-content sets from the original audit must be gone.
    for cut_group in (1106, 2107, 3119, 3148, 4801):
        assert cut_group not in audited
    # 1504 is sold in the Gemstone Shop; 3118's old Event Shop rows are replaced
    # by 02.12 Gemstones, so 3118 stays in the ticket scope.
    assert 1504 not in audited
    assert 1504 not in standard
    # The standard set list contains every remaining icon-bearing group.
    for group_id in (2501, 2504, 2505, 3508, 4503, 5503, 5504):
        assert group_id in standard
    for group_id in (
        1502, 1503, 1505, 1506, 1507, 2106, 2503, 3118, 3501, 3503, 3801, 4009,
        4108, 4502, 4504, 5107, 5502,
    ):
        assert group_id in standard
    assert TICKET_LISTS_BY_STAR == {
        4: (10001, 10004),
        5: (10002, 10005),
        6: (10003, 10006),
    }
    assert len(required_ticket_rows()) == 54
    assert 4028 not in audited


def test_new_rows_land_inside_their_slot_block() -> None:
    """Regression for the blank ticket pages: rows must not be appended.

    The stock six-ticket lists are ordered in descending slot blocks (V..I) and
    the ticket window pages through them, so a row appended at the end of the
    table breaks the block arithmetic and the list renders empty pages.
    """
    slots = {
        5005: 5, 4001: 4, 3006: 3, 2001: 2, 1005: 1,
        2501: 2, 2504: 2, 2505: 2, 3508: 3, 4503: 4, 5503: 5, 5504: 5,
    }
    rows = [
        {"_equipListId": list_id, "_equipCode": encode_select_code(group)}
        for list_id in (10001, 10004)
        for group in (5005, 4001, 3006, 2001, 1005)
    ]
    # A row appended by another feature (the Sacred Lands restore does this)
    # must be pulled back into its own block as well.
    rows.append({"_equipListId": 10001, "_equipCode": encode_select_code(5005)})
    changed = _mutate_ticket_rows(
        rows, {4: (2501, 2504, 2505, 3508, 4503, 5503, 5504)}, slot_by_group=slots
    )
    assert changed == 14
    for list_id in (10001, 10004):
        got = [
            slots[int(format(row["_equipCode"], "x"))]
            for row in rows
            if row["_equipListId"] == list_id
        ]
        esperado = [5, 5, 5, 4, 4, 3, 3, 2, 2, 2, 2, 1]
        assert got == (esperado if list_id == 10004 else [5, 5, 5, 5, 4, 4, 3, 3, 2, 2, 2, 2, 1])


def test_select_codes_use_bcd_hex_group_ids() -> None:
    assert encode_select_code(1002) == 0x1002
    assert encode_select_code(5005) == 20485
    assert encode_select_code(5142) == 0x5142
    with pytest.raises(ValueError, match="not decimal"):
        encode_select_code(-1)


def test_mutation_adds_only_the_standard_rows_and_keeps_existing_rows() -> None:
    rows = _sample_rows()
    changed = _mutate_select_rows(rows)
    assert changed == 54
    assert len(rows) == 56
    existing = {(row["_equipListId"], row["_equipCode"]) for row in rows}
    assert (10001, 20485) in existing
    assert (10004, 4028) in existing
    assert (10001, encode_select_code(2501)) in existing
    assert (10005, encode_select_code(5107)) in existing
    assert (10001, encode_select_code(1504)) not in existing
    assert (10001, encode_select_code(1106)) not in existing
    assert (10005, encode_select_code(4801)) not in existing
    # Existing rows stay at the front; added rows are appended in group-id order.
    assert rows[:2] == _sample_rows()
    assert rows[2:4] == [
        {"_equipListId": 10001, "_equipCode": encode_select_code(2501)},
        {"_equipListId": 10001, "_equipCode": encode_select_code(2504)},
    ]
    for hero_group in (2105, 3504, 3521):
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


@pytest.mark.integration
def test_every_exposed_set_has_icon_art_and_cut_sets_do_not(
    reference_apk: Path,
) -> None:
    with (
        zipfile.ZipFile(reference_apk) as apk,
        zipfile.ZipFile(apk.open("assets/fwt_resources_v1.zip")) as archive,
    ):
        names = set(archive.namelist())
        equip_rows = _load_rows(
            archive.read("files/Resources/datatable/equiptableenglish.unity3d")
        )
    by_group: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in equip_rows:
        group_id = row.get("_setgroupid", -1)
        if isinstance(group_id, int) and group_id >= 0:
            by_group[group_id].append(row)

    def missing_icons(group_id: int) -> list[str]:
        return [
            row["_itemImage"]
            for row in by_group.get(group_id, [])
            if f"files/Resources/illust/item/{str(row['_itemImage']).lower()}.unity3d"
            not in names
        ]

    exposed_groups = {
        group
        for groups in MISSING_SETS_BY_STAR.values()
        for group in groups
    } | {
        group
        for groups in HERO_EXCLUSIVE_SETS_BY_STAR.values()
        for group in groups
    } | {_bcd_group(code) for code in VISIBLE_HIDDEN_SET_CODES}
    assert len(exposed_groups) == 35  # 24 standard + 9 hero + 5 newly visible - 3 shared
    for group_id in sorted(exposed_groups):
        assert len(by_group.get(group_id, [])) == 15, f"set {group_id} incomplete"
        assert not missing_icons(group_id), (
            f"exposed set {group_id} is missing icon bundles: {missing_icons(group_id)}"
        )

    cut_groups = {_bcd_group(code) for code in ICON_LESS_HIDDEN_SET_CODES}
    assert cut_groups == {1106, 2107, 3119, 3148, 4801}
    for group_id in sorted(cut_groups):
        assert len(by_group.get(group_id, [])) == 15
        assert missing_icons(group_id), (
            f"cut-content set {group_id} unexpectedly has every icon bundle"
        )
