"""Energy Flask 5-hour claim windows (Feature 06.11, ``--energy-flask-5h``).

Extends both daily Laboratory Energy Flask claim windows from 3 hours
(12:00–15:00 and 18:00–21:00) to 5 hours (12:00–17:00 and 18:00–23:00):

1. **Server (`libfwt_local_server.so`, ``laboratory_use_fields`` at ``0xA64D88``)**:
   - ``0xA65574``: ``cmp w22, #3`` -> ``cmp w22, #5`` (18:00–23:00 window index)
   - ``0xA65580``: ``cmp w19, #3`` -> ``cmp w19, #5`` (12:00–17:00 window index)
   - ``0xA655C8``: ``cmp w22, #2`` -> ``cmp w22, #4`` (18..22 inclusive check)
   - ``0xA655D0``: ``ccmp w19, #2, #0, hi`` -> ``ccmp w19, #4, #0, hi`` (12..16 inclusive check)
2. **Client (`files/Resources/datatable/laboratorytimezone.unity3d`)**:
   - ``_useCount == 1``: ``_startHour = 12, _endHour = 15 -> 17``
   - ``_useCount == 2``: ``_startHour = 18, _endHour = 21 -> 23``
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

LAB_TIMEZONE_ASSET_PATH = "files/Resources/datatable/laboratorytimezone.unity3d"


@dataclass(frozen=True)
class FlaskWindowSite:
    """Single 4-byte ARM64 immediate comparison site in ``laboratory_use_fields``."""

    vaddr: int
    label: str
    original: bytes
    patched: bytes


ENERGY_FLASK_5H_SITES: tuple[FlaskWindowSite, ...] = (
    FlaskWindowSite(0xA65574, "evening window index (<5)", bytes.fromhex("df0e0071"), bytes.fromhex("df160071")),
    FlaskWindowSite(0xA65580, "noon window index (<5)", bytes.fromhex("7f0e0071"), bytes.fromhex("7f160071")),
    FlaskWindowSite(0xA655C8, "evening window active (<=4)", bytes.fromhex("df0a0071"), bytes.fromhex("df120071")),
    FlaskWindowSite(0xA655D0, "noon window active (<=4)", bytes.fromhex("608a427a"), bytes.fromhex("608a447a")),
)

EXPECTED_TIMEZONE_HOURS: dict[int, tuple[int, int, int]] = {
    # _useCount: (start_hour, stock_end_hour, patched_end_hour)
    1: (12, 15, 17),
    2: (18, 21, 23),
}


def apply_energy_flask_5h_so(
    buf: bytearray,
    seg_offset: Callable[[int], int],
) -> int:
    """Patch the 4 Energy Flask hour-window comparisons in ``libfwt_local_server.so``."""
    pending: list[tuple[int, bytes]] = []
    for site in ENERGY_FLASK_5H_SITES:
        off = seg_offset(site.vaddr)
        cur = bytes(buf[off : off + 4])
        if cur == site.patched:
            continue
        if cur != site.original:
            raise ValueError(
                f"Unexpected instruction at 0x{site.vaddr:x} ({site.label}): {cur.hex()}"
            )
        pending.append((off, site.patched))
    for off, patched in pending:
        buf[off : off + 4] = patched
    return len(pending)


def inspect_energy_flask_5h_so(
    so_bytes: bytes | bytearray,
    seg_offset: Callable[[int], int],
) -> tuple[bool, int]:
    """Return ``(all_active, patched_count)`` for server Energy Flask 5h windows."""
    patched = sum(
        1
        for site in ENERGY_FLASK_5H_SITES
        if bytes(so_bytes[seg_offset(site.vaddr) : seg_offset(site.vaddr) + 4])
        == site.patched
    )
    return patched == len(ENERGY_FLASK_5H_SITES), patched


def patch_laboratorytimezone_bundle(raw_bundle: bytes) -> tuple[bytes, int]:
    """Patch ``laboratorytimezone.unity3d`` end hours from 15/21 to 17/23."""
    import UnityPy

    from core.datatable_io import decrypt_datatable as _decrypt_datatable
    from core.datatable_io import encrypt_datatable as _encrypt_datatable

    clear, key, iv = _decrypt_datatable(raw_bundle)
    env = UnityPy.load(clear)
    objs = [o for o in env.objects if o.type.name == "MonoBehaviour"]
    if len(objs) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count in {LAB_TIMEZONE_ASSET_PATH}: {len(objs)}")
    obj = objs[0]
    tree = obj.read_typetree()
    rows: list[dict[str, Any]] = tree.get("_data") or []
    if len(rows) != 2:
        raise ValueError(f"Unexpected row count in {LAB_TIMEZONE_ASSET_PATH}: {len(rows)}")

    updated = copy.deepcopy(rows)
    changed = 0
    for row in updated:
        use_cnt = int(row.get("_useCount", -1))
        if use_cnt not in EXPECTED_TIMEZONE_HOURS:
            raise ValueError(f"Unexpected _useCount in {LAB_TIMEZONE_ASSET_PATH}: {use_cnt}")
        exp_start, stock_end, target_end = EXPECTED_TIMEZONE_HOURS[use_cnt]
        if int(row.get("_startHour", -1)) != exp_start:
            raise ValueError(
                f"Unexpected _startHour for _useCount={use_cnt}: {row.get('_startHour')}"
            )
        cur_end = int(row.get("_endHour", -1))
        if cur_end == target_end:
            continue
        if cur_end != stock_end:
            raise ValueError(
                f"Unexpected _endHour for _useCount={use_cnt}: {cur_end}"
            )
        row["_endHour"] = target_end
        changed += 1

    if changed == 0:
        return raw_bundle, 0

    tree["_data"] = updated
    obj.save_typetree(tree)
    encoded = _encrypt_datatable(
        bytes(getattr(env.file, "save")(packer="original")),  # noqa: B009
        key,
        iv,
    )
    reloaded, _, _ = _decrypt_datatable(encoded)
    r_objs = [o for o in UnityPy.load(reloaded).objects if o.type.name == "MonoBehaviour"]
    if len(r_objs) != 1 or (r_objs[0].read_typetree().get("_data") or []) != updated:
        raise ValueError(f"Round-trip verification failed for {LAB_TIMEZONE_ASSET_PATH}")
    return encoded, changed


def inspect_laboratorytimezone_bundle(raw_bundle: bytes) -> tuple[bool, str]:
    """Verify whether ``laboratorytimezone.unity3d`` has 5-hour windows (12–17, 18–23)."""
    import UnityPy

    from core.datatable_io import decrypt_datatable as _decrypt_datatable

    clear, _, _ = _decrypt_datatable(raw_bundle)
    env = UnityPy.load(clear)
    objs = [o for o in env.objects if o.type.name == "MonoBehaviour"]
    if len(objs) != 1:
        return False, f"Unexpected MonoBehaviour count ({len(objs)})"
    rows: list[dict[str, Any]] = objs[0].read_typetree().get("_data") or []
    by_use = {int(r.get("_useCount", -1)): (int(r.get("_startHour", -1)), int(r.get("_endHour", -1))) for r in rows}
    ok = by_use == {1: (12, 17), 2: (18, 23)}
    return ok, f"windows={by_use}"
