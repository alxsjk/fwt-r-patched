"""Feature 03.28 -- set selection tickets redeem every set the client lists.

Claiming a select-type mail (``item_type`` 50) runs the chosen pair through
``fwt_equip_select_entry_enabled`` (``0xA3FB60``) before granting anything.  The
stock helper is a compiled whitelist of the stock ticket rows only, so the rows
the set-ticket features add (03.20/03.22) — and the whole ★3 list 10014 — were
answered with ``invalid_selection``.  The patch turns the helper into
``mov w0, #1 ; ret``, which makes the client list authoritative.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from core.core_patches import (
    EXPECTED_PATCH_COUNTS,
    IDEMPOTENT_PATCHES,
    SET_TICKET_WHITELIST_ORIGINAL,
    SET_TICKET_WHITELIST_REPLACEMENT,
    SET_TICKET_WHITELIST_SITE,
    PatchOptions,
    apply_all_patches,
    apply_set_ticket_whitelist,
    seg_offset,
)
from core.patch_inspector import expected_feature_keys, inspect_native_so

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ZIP = PROJECT_ROOT / "source" / "libfwt_local_server_v1574_source.zip"
WHITELIST_HEADER = (
    "fwt_embedded_stub_cpp/include/fwt_equip_select_rules.generated.hpp"
)

#: Sets 03.20 and 03.22 add to the ticket lists; none of them is in the stock
#: whitelist, which is exactly why the claim failed with invalid_selection.
ADDED_GROUPS = (
    "2501", "2504", "2505", "3508", "4503", "5503", "5504",  # 03.20, ★4
    "1503", "2106", "3118", "4504", "5107", "5141", "5142",  # 03.20, ★5/★6
    "2105", "3504", "3505", "3507", "3521", "3522",          # 03.22
)


def test_site_constants() -> None:
    assert len(SET_TICKET_WHITELIST_ORIGINAL) == len(SET_TICKET_WHITELIST_REPLACEMENT) == 8
    assert SET_TICKET_WHITELIST_ORIGINAL != SET_TICKET_WHITELIST_REPLACEMENT
    # mov w0, #1 ; ret
    assert bytes.fromhex("20008052c0035fd6") == SET_TICKET_WHITELIST_REPLACEMENT
    assert EXPECTED_PATCH_COUNTS["set_ticket_whitelist"] == 1
    assert "set_ticket_whitelist" in IDEMPOTENT_PATCHES


@pytest.mark.integration
def test_stock_whitelist_only_knows_the_stock_rows() -> None:
    """Documents the bug: the stock helper refuses the sets 03.20/03.22 added."""
    if not SOURCE_ZIP.is_file():
        pytest.skip("reference server source archive is not present")
    with zipfile.ZipFile(SOURCE_ZIP) as archive:
        text = archive.read(WHITELIST_HEADER).decode("utf-8", "replace")

    assert 'ticket_id == "10001"' in text
    assert 'ticket_id == "10013"' in text
    # The ★3 list is not in the compiled whitelist at all.
    assert 'ticket_id == "10014"' not in text
    # Stock rows are there (ticket 10001 opens with 1005), the added ones are not.
    assert 'selection == "1005"' in text
    for group in ADDED_GROUPS:
        assert f'selection == "{group}"' not in text, (
            f"group {group} is already whitelisted; the 03.28 premise changed"
        )


@pytest.mark.integration
def test_patch_rewrites_the_helper_and_is_idempotent(reference_buffers) -> None:
    so_bytes, _dex = reference_buffers
    buf = bytearray(so_bytes)
    offset = seg_offset(SET_TICKET_WHITELIST_SITE)
    assert bytes(buf[offset:offset + 8]) == SET_TICKET_WHITELIST_ORIGINAL

    assert apply_set_ticket_whitelist(buf) == 1
    assert bytes(buf[offset:offset + 8]) == SET_TICKET_WHITELIST_REPLACEMENT
    assert apply_set_ticket_whitelist(buf) == 0
    # Nothing else moved.
    assert len(buf) == len(so_bytes)
    assert bytes(buf[:offset]) + bytes(buf[offset + 8:]) == (
        so_bytes[:offset] + so_bytes[offset + 8:]
    )


@pytest.mark.integration
def test_patch_option_inspector_and_expected_keys(reference_buffers) -> None:
    so_bytes, dex_bytes = reference_buffers
    options = PatchOptions(set_ticket_whitelist=True, set_ticket_completion=True)
    assert expected_feature_keys(options)["set_ticket_whitelist"] == (
        "Set Tickets Redeem Every Listed Set"
    )
    assert inspect_native_so(so_bytes)["set_ticket_whitelist"].active is False

    result = apply_all_patches(so_bytes, dex_bytes, options)
    assert result.counts["set_ticket_whitelist"] == 1
    assert inspect_native_so(result.so_bytes)["set_ticket_whitelist"].active is True
