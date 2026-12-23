"""Unit and reference-archive checks for Feature 03.26: ★3 set selection ticket."""
from __future__ import annotations

import copy
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import EXPECTED_PATCH_COUNTS, IDEMPOTENT_PATCHES, PatchOptions
from core.set_ticket_completion import (
    EQUIP_SELECT_PATH,
    encode_select_code,
    prepare_set_ticket_completion_assets,
)
from core.three_star_set_ticket import (
    EQUIP_SELECT_DATA_ENGLISH_PATH,
    EQUIP_SELECT_DATA_PATH,
    THREE_STAR_LIST_ID,
    THREE_STAR_SETS,
    THREE_STAR_SETS_BY_SLOT,
    TICKET_DESC,
    TICKET_DESC_EN,
    TICKET_ICON,
    TICKET_NAME,
    TICKET_NAME_EN,
    _classify_shop_row,
    _mutate_description_rows,
    _mutate_three_star_rows,
    apply_three_star_set_ticket_shop,
    inspect_three_star_set_ticket_assets,
    inspect_three_star_set_ticket_shop,
    prepare_three_star_set_ticket_assets,
    required_three_star_rows,
    ticket_description_row,
)

#: Duplicate copy of the Slot III Equipment Summon Scroll offer as stored in the
#: reference ``libfwt_local_server.so`` catalog (1,120 bytes).
SHOP_ROW_STOCK_BYTES = 1120
SHOP_PACKAGE_ROW = (
    b'{"idx":18,"package_code":"100018","shop_code":'
    b'["10033","60009","41302","41302","41302"],'
    b'"reg_date":"2026-06-22 12:00:00","package_img":"-1",'
    b'"package_img_2nd":-1,"main_num":2,"sub_num":2}'
)


def _stock_shop_row() -> dict[str, Any]:
    """Reference row 41302, in the catalog field order."""
    return {
        "idx": 267010,
        "shop_code": "41302",
        "shop_kind": 4,
        "numbering": "",
        "item_count": 1,
        "item_count_bonus": -1,
        "package_code": "",
        "package_group_code": "",
        "item_category": 19,
        "item_code": "1111",
        "first_bonus": -1,
        "gacha_weight_no": 37,
        "gacha_weight_10": -1,
        "price_cash": -1,
        "price_cash_sale": -1,
        "price_jewelry": 60,
        "price_friendship_point": -1,
        "price_coin": -1,
        "price_gold": -1,
        "tab_pos": "4",
        "display_image": "15#UI_75_4100_1",
        "display_order": "11",
        "shop_open": "1",
        "discount_rate": 0.0,
        "frame": 7,
        "icon_tag": 255,
        "sell_country": -1,
        "limit_type": 255,
        "limit_max": 255,
        "limit_hide": 255,
        "tab_id": -1,
        "shop_name": ["Ⅲ슬롯 장비 소환서"] * 5,
        "shop_desc": ["장비를 하나 획득 할 수 있는 소환서 이다."] * 5,
        "reg_date": "2026-06-22 12:00:00",
        "price_item_code": -1,
        "price_item_count": -1,
        "point": -1,
    }


def _stock_catalog() -> bytearray:
    row = json.dumps(
        _stock_shop_row(), ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    assert len(row) == SHOP_ROW_STOCK_BYTES
    # Two copies of the package row, as in the reference `.so` (one per package
    # list), and one copy of the offer row.
    return bytearray(b"\x00PAD\x00" + row + b"\x00" + SHOP_PACKAGE_ROW + b"\x00"
                     + SHOP_PACKAGE_ROW + b"\x00")


def _slot_map() -> dict[int, int]:
    return {
        group: slot
        for slot, groups in THREE_STAR_SETS_BY_SLOT.items()
        for group in groups
    }


def test_scope_covers_every_three_star_group() -> None:
    assert len(THREE_STAR_SETS) == 47
    assert len(set(THREE_STAR_SETS)) == 47
    assert {slot: len(groups) for slot, groups in THREE_STAR_SETS_BY_SLOT.items()} == {
        5: 9,
        4: 10,
        3: 9,
        2: 9,
        1: 10,
    }
    # The hero-exclusive ★3 group with no other source is in scope.
    assert 4106 in THREE_STAR_SETS
    assert len(required_three_star_rows()) == 47
    assert {list_id for list_id, _ in required_three_star_rows()} == {THREE_STAR_LIST_ID}
    assert THREE_STAR_LIST_ID == 10014


def test_mutation_adds_the_list_in_descending_slot_blocks() -> None:
    slot_by_group = _slot_map()
    rows: list[dict[str, Any]] = [
        {"_equipListId": 10001, "_equipCode": encode_select_code(5005)},
        {"_equipListId": 10004, "_equipCode": encode_select_code(4028)},
    ]
    snapshot = copy.deepcopy(rows)
    assert _mutate_three_star_rows(rows, slot_by_group) == 47
    assert rows[:2] == snapshot
    added = [row for row in rows if row["_equipListId"] == THREE_STAR_LIST_ID]
    assert len(added) == 47
    # Contiguous block at the end of the table.
    assert rows[2:] == added
    slots = [slot_by_group[int(format(row["_equipCode"], "x"))] for row in added]
    assert slots == sorted(slots, reverse=True)
    assert slots.count(5) == 9
    assert slots.count(4) == 10
    assert slots.count(1) == 10
    codes = {row["_equipCode"] for row in added}
    assert encode_select_code(4106) in codes
    # Idempotent: a second pass adds nothing.
    assert _mutate_three_star_rows(rows, slot_by_group) == 0


def test_mutation_without_slot_map_appends_in_scope_order() -> None:
    rows: list[dict[str, Any]] = []
    assert _mutate_three_star_rows(rows) == 47
    assert [row["_equipCode"] for row in rows] == [
        encode_select_code(group) for group in THREE_STAR_SETS
    ]


def test_description_rows_are_localized_and_idempotent() -> None:
    korean = ticket_description_row(english=False)
    english = ticket_description_row(english=True)
    assert korean["_equipListId"] == english["_equipListId"] == THREE_STAR_LIST_ID
    assert korean["_equipSelectType"] == english["_equipSelectType"] == 1
    assert korean["_iconImage"] == english["_iconImage"] == TICKET_ICON
    assert korean["_title"] == TICKET_NAME == "★3 세트 선택권"
    assert english["_title"] == TICKET_NAME_EN == "★3 Set Selection Ticket"
    assert korean["_desc"] == TICKET_DESC
    assert english["_desc"] == TICKET_DESC_EN

    rows: list[dict[str, Any]] = [{"_equipListId": 10004, "_equipSelectType": 1}]
    assert _mutate_description_rows(rows, english=False) == 1
    assert rows[1] == korean
    assert _mutate_description_rows(rows, english=False) == 0
    # A stale title is refreshed, not duplicated.
    rows[1] = {**korean, "_title": "★4 세트 선택권"}
    assert _mutate_description_rows(rows, english=False) == 1
    assert [row["_equipListId"] for row in rows].count(THREE_STAR_LIST_ID) == 1
    assert rows[1] == korean


def test_shop_row_rewrite_keeps_the_record_length() -> None:
    buf = _stock_catalog()
    before = bytes(buf)
    assert inspect_three_star_set_ticket_shop(buf) is False
    assert apply_three_star_set_ticket_shop(buf) == 3
    assert len(buf) == len(before)
    assert inspect_three_star_set_ticket_shop(buf) is True
    # Idempotent second pass.
    assert apply_three_star_set_ticket_shop(buf) == 0
    assert bytes(buf) == bytes(buf)

    start = buf.index(b'{"idx":267010,')
    end = buf.index(b"}", start) + 1
    row = json.loads(buf[start:end])
    assert end - start == SHOP_ROW_STOCK_BYTES
    assert row["shop_kind"] == 6
    assert row["tab_id"] == 1204
    assert row["display_order"] == "6"
    assert row["item_category"] == 50
    assert row["item_code"] == "10014"
    assert row["shop_name"] == [TICKET_NAME_EN] * 5
    assert row["shop_desc"] == [TICKET_DESC_EN] * 5
    assert row["display_image"] == TICKET_ICON
    assert row["gacha_weight_no"] == -1
    assert row["frame"] == 255
    # Price and the unlimited limit are untouched.
    assert row["price_jewelry"] == 60
    assert (row["limit_type"], row["limit_max"]) == (255, 255)
    # The twin keeps the scroll and both package rows were repointed to it.
    assert bytes(buf).count(b'"shop_code":["10033","60009","40302","40302","40302"]') == 2
    assert bytes(buf).count(b'"41302"') == 1  # only the offer row itself
    assert apply_three_star_set_ticket_shop(buf) == 0


def test_shop_row_classification_rejects_unknown_state() -> None:
    row = _stock_shop_row()
    assert _classify_shop_row(row) == "stock"
    with pytest.raises(ValueError, match="Unexpected ★3 ticket shop row state"):
        _classify_shop_row({**row, "shop_kind": 22})
    with pytest.raises(ValueError, match="Unexpected ★3 ticket shop row state"):
        _classify_shop_row({**row, "item_code": "1112"})
    with pytest.raises(ValueError, match="Unexpected ★3 ticket shop row state"):
        _classify_shop_row({**row, "price_jewelry": 70})
    with pytest.raises(ValueError, match="Unexpected ★3 ticket shop row"):
        _classify_shop_row({**row, "shop_code": "41303"})


def test_shop_rewrite_rejects_a_catalog_without_both_rows() -> None:
    with pytest.raises(ValueError, match="Expected one copy of the 41302 shop row"):
        apply_three_star_set_ticket_shop(bytearray(b"\x00nothing\x00"))
    row = json.dumps(
        _stock_shop_row(), ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    with pytest.raises(ValueError, match="Expected two copies of package 100018"):
        apply_three_star_set_ticket_shop(bytearray(b"\x00" + row + b"\x00"))


def test_wiring_and_counts() -> None:
    from core.apk_tooling import needs_resource_archive_patch
    from core.patch_inspector import expected_feature_keys

    options = PatchOptions(three_star_set_ticket=True)
    assert needs_resource_archive_patch(options) is True
    keys = expected_feature_keys(options)
    assert keys["three_star_set_ticket"] == (
        "★3 Set Selection Ticket (list 10014 + shop offer)"
    )
    assert "set_ticket_completion" not in keys
    assert EXPECTED_PATCH_COUNTS["three_star_set_ticket"] == 3
    assert "three_star_set_ticket" in IDEMPOTENT_PATCHES
    assert needs_resource_archive_patch(PatchOptions()) is False


def test_all_enables_the_three_star_ticket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fwt_patcher import build_parser, run_cli

    dummy_in = tmp_path / "in.apk"
    dummy_in.write_bytes(b"PK")
    out_apk = tmp_path / "out.apk"
    called_opts: list[PatchOptions] = []

    class _Stop(RuntimeError):
        pass

    def _fake_repack(**kwargs: Any) -> None:
        called_opts.append(kwargs["options"])
        raise _Stop

    monkeypatch.setattr("fwt_patcher.repack_and_sign_apk", _fake_repack)
    for argv in (
        ["--input", str(dummy_in), "--output", str(out_apk), "--all"],
        [
            "--input",
            str(dummy_in),
            "--output",
            str(out_apk),
            "--set-three-star-ticket",
        ],
    ):
        args = build_parser().parse_args(argv)
        assert run_cli(args) == 1
    assert len(called_opts) == 2
    assert called_opts[0].three_star_set_ticket is True
    assert called_opts[1].three_star_set_ticket is True
    assert called_opts[1].set_ticket_completion is False


def test_inspector_rejects_an_archive_without_the_target_bundles() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("files/Resources/datatable/skilldata.unity3d", b"placeholder")
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_three_star_set_ticket_assets(archive)
    assert not active
    assert "equipselectlist" in details


@pytest.mark.integration
def test_reference_archive_round_trip_and_composition(reference_apk: Path) -> None:
    with zipfile.ZipFile(reference_apk) as apk:
        stream = apk.open("assets/fwt_resources_v1.zip")
        with zipfile.ZipFile(stream) as archive:
            active, details = inspect_three_star_set_ticket_assets(archive)
            assert not active, details
            standard = prepare_set_ticket_completion_assets(archive)
            composed = prepare_three_star_set_ticket_assets(
                archive, existing_replacements=standard
            )
            assert set(composed) == {
                EQUIP_SELECT_PATH,
                EQUIP_SELECT_DATA_PATH,
                EQUIP_SELECT_DATA_ENGLISH_PATH,
            }
            # Second pass over its own output changes nothing.
            assert (
                prepare_three_star_set_ticket_assets(
                    archive, existing_replacements=composed
                )
                == {}
            )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, payload in composed.items():
            archive.writestr(path, payload)
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_three_star_set_ticket_assets(archive)
        assert active, details


@pytest.mark.integration
def test_reference_so_shop_catalog_patch(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    so_bytes, _dex = reference_buffers
    assert inspect_three_star_set_ticket_shop(so_bytes) is False
    buf = bytearray(so_bytes)
    assert apply_three_star_set_ticket_shop(buf) == 3
    assert len(buf) == len(so_bytes)
    assert inspect_three_star_set_ticket_shop(buf) is True
    assert apply_three_star_set_ticket_shop(buf) == 0
