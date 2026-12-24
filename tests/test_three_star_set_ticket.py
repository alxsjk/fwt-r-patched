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
    _classify_content_row,
    _classify_row,
    _mutate_description_rows,
    _mutate_three_star_rows,
    apply_three_star_set_ticket_shop,
    inspect_three_star_set_ticket_assets,
    inspect_three_star_set_ticket_shop,
    prepare_three_star_set_ticket_assets,
    required_three_star_rows,
    ticket_description_row,
)

#: The Friendship Point shop row (69960) that used to sell 200 Soul Stones.
SHOP_ROW_STOCK_BYTES = 778
CONTENT_ROW_STOCK_BYTES = 1148


def _stock_shop_row() -> dict[str, Any]:
    """Reference row 69960, in the catalog field order."""
    return {
        "idx": 432480,
        "shop_code": "69960",
        "shop_kind": 6,
        "numbering": "",
        "item_count": 200,
        "item_count_bonus": -1,
        "package_code": "",
        "package_group_code": "",
        "item_category": 17,
        "item_code": "150001",
        "first_bonus": -1,
        "gacha_weight_no": -1,
        "gacha_weight_10": -1,
        "price_cash": -1,
        "price_cash_sale": -1,
        "price_jewelry": -1,
        "price_friendship_point": 1000,
        "price_coin": -1,
        "price_gold": -1,
        "tab_pos": "4",
        "display_image": "-1",
        "display_order": "11",
        "shop_open": "1",
        "discount_rate": -1.0,
        "frame": 255,
        "icon_tag": 255,
        "sell_country": -1,
        "limit_type": 255,
        "limit_max": 255,
        "limit_hide": 255,
        "tab_id": 1305,
        "shop_name": ["소울스톤"] * 5,
        "shop_desc": ["-1"] * 5,
        "reg_date": "2026-06-22 12:00:00",
        "price_item_code": -1,
        "price_item_count": -1,
        "point": -1,
    }


def _stock_content_row() -> dict[str, Any]:
    """Reference package component row 490004 (the ★4 set ticket)."""
    return {
        "idx": 4784132,
        "shop_code": "490004",
        "shop_kind": 49,
        "numbering": "",
        "item_count": 1,
        "item_count_bonus": -1,
        "package_code": "",
        "package_group_code": "",
        "item_category": 50,
        "item_code": "10004",
        "first_bonus": -1,
        "gacha_weight_no": -1,
        "gacha_weight_10": -1,
        "price_cash": -1,
        "price_cash_sale": -1,
        "price_jewelry": -1,
        "price_friendship_point": -1,
        "price_coin": -1,
        "price_gold": -1,
        "tab_pos": "4",
        "display_image": "15#UI_75_5000_4",
        "display_order": "255",
        "shop_open": "1",
        "discount_rate": -1.0,
        "frame": 255,
        "icon_tag": 255,
        "sell_country": -1,
        "limit_type": 255,
        "limit_max": 255,
        "limit_hide": 255,
        "tab_id": -1,
        "shop_name": ["★4 세트 선택권"] * 5,
        "shop_desc": ["완성된 세트 하나를 획득 할 수 있는 선택권이다."] * 5,
        "reg_date": "2026-06-22 12:00:00",
        "price_item_code": -1,
        "price_item_count": -1,
        "point": -1,
    }


def _stock_catalog() -> bytearray:
    offer = json.dumps(
        _stock_shop_row(), ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    content = json.dumps(
        _stock_content_row(), ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    assert len(offer) == SHOP_ROW_STOCK_BYTES
    assert len(content) == CONTENT_ROW_STOCK_BYTES
    return bytearray(b"\x00PAD\x00" + offer + b"\x00" + content + b"\x00" + content + b"\x00")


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


def test_shop_offer_becomes_a_ticket_package() -> None:
    buf = _stock_catalog()
    before = bytes(buf)
    assert inspect_three_star_set_ticket_shop(buf) is False
    assert apply_three_star_set_ticket_shop(buf) == 3
    assert len(buf) == len(before)
    assert inspect_three_star_set_ticket_shop(buf) is True
    assert apply_three_star_set_ticket_shop(buf) == 0

    start = buf.index(b'{"idx":432480,')
    end = buf.index(b"}", start) + 1
    offer = json.loads(buf[start:end])
    assert end - start == SHOP_ROW_STOCK_BYTES
    assert offer["shop_kind"] == 7
    assert offer["package_code"] == "100511"
    assert offer["item_category"] == 255
    assert offer["item_code"] == "-1"
    assert offer["item_count"] == 1
    assert offer["shop_name"] == ["★3"] * 5
    assert offer["display_image"] == TICKET_ICON
    assert offer["price_friendship_point"] == 100
    assert offer["tab_id"] == 1305
    assert offer["display_order"] == "11"
    assert (offer["limit_type"], offer["limit_max"]) == (255, 255)

    start = buf.index(b'{"idx":4784132,')
    end = buf.index(b"}", start) + 1
    content = json.loads(buf[start:end])
    assert end - start == CONTENT_ROW_STOCK_BYTES
    assert content["item_category"] == 50
    assert content["item_code"] == "10014"
    assert content["item_count"] == 1
    assert content["shop_name"] == ["★3 세트 선택권"] * 5
    assert content["display_image"] == TICKET_ICON


def test_shop_row_classification_rejects_unknown_state() -> None:
    row = _stock_shop_row()
    assert _classify_row(row) == "stock"
    with pytest.raises(ValueError, match="Unexpected ★3 ticket shop row state"):
        _classify_row({**row, "shop_kind": 22})
    with pytest.raises(ValueError, match="Unexpected ★3 ticket shop row state"):
        _classify_row({**row, "item_code": "150002"})
    # The 90% campaign-shop discount rewrites 1 000 -> 100 before this patch.
    assert _classify_row({**row, "price_friendship_point": 100}) == "stock"
    with pytest.raises(ValueError, match="Unexpected ★3 ticket shop row state"):
        _classify_row({**row, "price_friendship_point": 999})
    with pytest.raises(ValueError, match="Unexpected ★3 ticket shop row"):
        _classify_row({**row, "shop_code": "69961"})
    content = _stock_content_row()
    assert _classify_content_row(content) == "stock"
    with pytest.raises(ValueError, match="Unexpected ★3 ticket package content state"):
        _classify_content_row({**content, "item_code": "10006"})


def test_shop_rewrite_rejects_a_catalog_without_the_rows() -> None:
    with pytest.raises(ValueError, match=r"Expected 1 copy\(ies\) of the 69960 shop row"):
        apply_three_star_set_ticket_shop(bytearray(b"\x00nothing\x00"))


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
    # The offer row 69960 plus the two copies of package 100511's component row.
    assert apply_three_star_set_ticket_shop(buf) == 3
    assert len(buf) == len(so_bytes)
    assert inspect_three_star_set_ticket_shop(buf) is True
    assert apply_three_star_set_ticket_shop(buf) == 0
