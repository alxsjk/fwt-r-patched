"""Unit checks for the always-on Event Shop period fix (08.13)."""
from __future__ import annotations

from core.core_patches import (
    EVENT_SHOP_END_DATE_ORIGINAL,
    EVENT_SHOP_END_DATE_REPLACEMENT,
    EVENT_SHOP_START_DATE_ORIGINAL,
    EVENT_SHOP_START_DATE_REPLACEMENT,
    EXPECTED_EVENT_SHOP_END_DATE_ROWS,
    EXPECTED_EVENT_SHOP_START_DATE_ROWS,
    EXPECTED_PATCH_COUNTS,
    IDEMPOTENT_PATCHES,
    apply_event_shop_always_open,
    inspect_event_shop_always_open,
)


def _sample() -> bytearray:
    return bytearray(
        b"prefix"
        + EVENT_SHOP_START_DATE_ORIGINAL
        + b","
        + EVENT_SHOP_END_DATE_ORIGINAL
        + b","
        + EVENT_SHOP_START_DATE_ORIGINAL
        + b","
        + EVENT_SHOP_END_DATE_ORIGINAL
        + b" suffix"
    )


def test_replacements_are_byte_length_preserving() -> None:
    assert len(EVENT_SHOP_START_DATE_ORIGINAL) == len(EVENT_SHOP_START_DATE_REPLACEMENT)
    assert len(EVENT_SHOP_END_DATE_ORIGINAL) == len(EVENT_SHOP_END_DATE_REPLACEMENT)


def test_apply_replaces_all_period_rows_and_is_idempotent() -> None:
    buf = _sample()
    original_length = len(buf)
    assert apply_event_shop_always_open(buf) == 4
    assert len(buf) == original_length
    assert bytes(buf).count(EVENT_SHOP_START_DATE_REPLACEMENT) == 2
    assert bytes(buf).count(EVENT_SHOP_END_DATE_REPLACEMENT) == 2
    assert EVENT_SHOP_START_DATE_ORIGINAL not in buf
    assert EVENT_SHOP_END_DATE_ORIGINAL not in buf
    assert apply_event_shop_always_open(buf) == 0


def test_other_shop_windows_are_untouched() -> None:
    buf = bytearray(
        b'"start_date":"2017-04-05 05:00:00","end_date":"2050-05-11 05:00:00",'
        b'"start_date":"2026-06-30 08:00:00","end_date":"2026-06-30 09:00:00"'
    )
    assert apply_event_shop_always_open(buf) == 0
    assert b"2050-05-11" in buf
    assert b"2026-06-30 09:00:00" in buf


def test_inspect_requires_exact_row_counts_and_no_stale_rows() -> None:
    patched = (
        EVENT_SHOP_START_DATE_REPLACEMENT * EXPECTED_EVENT_SHOP_START_DATE_ROWS
        + EVENT_SHOP_END_DATE_REPLACEMENT * EXPECTED_EVENT_SHOP_END_DATE_ROWS
    )
    active, detail = inspect_event_shop_always_open(patched)
    assert active
    assert "0 stale period rows" in detail

    partial = (
        EVENT_SHOP_START_DATE_REPLACEMENT * (EXPECTED_EVENT_SHOP_START_DATE_ROWS - 1)
        + EVENT_SHOP_END_DATE_REPLACEMENT * EXPECTED_EVENT_SHOP_END_DATE_ROWS
    )
    assert not inspect_event_shop_always_open(partial)[0]
    assert not inspect_event_shop_always_open(patched + EVENT_SHOP_END_DATE_ORIGINAL)[0]


def test_expected_count_and_idempotency_registration() -> None:
    assert EXPECTED_PATCH_COUNTS["event_shop_always_open"] == (
        EXPECTED_EVENT_SHOP_START_DATE_ROWS + EXPECTED_EVENT_SHOP_END_DATE_ROWS
    )
    assert "event_shop_always_open" in IDEMPOTENT_PATCHES
