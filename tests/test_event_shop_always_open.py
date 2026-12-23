"""Unit checks for the always-on Event Shop period fix (08.13)."""
from __future__ import annotations

from core.core_patches import (
    BARE_END_DATE_ORIGINAL,
    BARE_END_DATE_REPLACEMENT,
    EVENT_SHOP_END_DATE_ORIGINAL,
    EVENT_SHOP_END_DATE_REPLACEMENT,
    EVENT_SHOP_START_DATE_ORIGINAL,
    EVENT_SHOP_START_DATE_REPLACEMENT,
    EXPECTED_BARE_END_DATE_ROWS,
    EXPECTED_EVENT_SHOP_END_DATE_ROWS,
    EXPECTED_EVENT_SHOP_START_DATE_ROWS,
    EXPECTED_MAIL_EXPIRE_DATE_ROWS,
    EXPECTED_PATCH_COUNTS,
    IDEMPOTENT_PATCHES,
    MAIL_EXPIRE_DATE_ORIGINAL,
    MAIL_EXPIRE_DATE_REPLACEMENT,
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
    assert len(MAIL_EXPIRE_DATE_ORIGINAL) == len(MAIL_EXPIRE_DATE_REPLACEMENT)
    assert len(BARE_END_DATE_ORIGINAL) == len(BARE_END_DATE_REPLACEMENT)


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


def test_mail_expiry_rows_and_bare_timestamps_are_swept() -> None:
    buf = bytearray(
        b'{"m_kind":0,"mail_count":0,' + MAIL_EXPIRE_DATE_ORIGINAL + b"}"
        b"\x00" + BARE_END_DATE_ORIGINAL + b"\x00WORLDBOSS_RESULT_REPAIR\x00"
        + EVENT_SHOP_END_DATE_ORIGINAL
    )
    original_length = len(buf)
    # one expire_date row, one bare timestamp and the end_date row
    assert apply_event_shop_always_open(buf) == 3
    assert len(buf) == original_length
    assert bytes(buf).count(MAIL_EXPIRE_DATE_REPLACEMENT) == 1
    assert MAIL_EXPIRE_DATE_ORIGINAL not in buf
    assert EVENT_SHOP_END_DATE_ORIGINAL not in buf
    assert BARE_END_DATE_ORIGINAL not in buf
    # The field-specific pass runs first, so the bare sweep only sees what is
    # really left over: the end_date row was not counted twice.  (The bare
    # needle is a substring of the prefixed replacements, hence 3 hits here.)
    assert bytes(buf).count(BARE_END_DATE_REPLACEMENT) == 3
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
        + MAIL_EXPIRE_DATE_REPLACEMENT * EXPECTED_MAIL_EXPIRE_DATE_ROWS
        + BARE_END_DATE_REPLACEMENT * EXPECTED_BARE_END_DATE_ROWS
    )
    active, detail = inspect_event_shop_always_open(patched)
    assert active
    assert "0 stale period rows" in detail
    assert f"{EXPECTED_MAIL_EXPIRE_DATE_ROWS} mail expiry dates" in detail

    partial = (
        EVENT_SHOP_START_DATE_REPLACEMENT * (EXPECTED_EVENT_SHOP_START_DATE_ROWS - 1)
        + EVENT_SHOP_END_DATE_REPLACEMENT * EXPECTED_EVENT_SHOP_END_DATE_ROWS
        + MAIL_EXPIRE_DATE_REPLACEMENT * EXPECTED_MAIL_EXPIRE_DATE_ROWS
    )
    assert not inspect_event_shop_always_open(partial)[0]
    assert not inspect_event_shop_always_open(patched + EVENT_SHOP_END_DATE_ORIGINAL)[0]
    assert not inspect_event_shop_always_open(patched + MAIL_EXPIRE_DATE_ORIGINAL)[0]
    assert not inspect_event_shop_always_open(patched + BARE_END_DATE_ORIGINAL)[0]


def test_expected_count_and_idempotency_registration() -> None:
    assert EXPECTED_PATCH_COUNTS["event_shop_always_open"] == (
        EXPECTED_EVENT_SHOP_START_DATE_ROWS
        + EXPECTED_EVENT_SHOP_END_DATE_ROWS
        + EXPECTED_MAIL_EXPIRE_DATE_ROWS
        + EXPECTED_BARE_END_DATE_ROWS
    )
    assert "event_shop_always_open" in IDEMPOTENT_PATCHES
