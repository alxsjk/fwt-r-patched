"""Native ELF patch for Equipment Guaranteed Enhancement to +10 (Feature 03.12).

Relocates and extends ``kFwtDecidedEnchantRows`` (``0x6755B8``, 45 rows -> 50
rows = 600 B for steps ``0..9`` across quality grades ``1..5``) into the
disjoint sub-slice ``0xB35DE4..0xB36080`` inside ``parseTemplateParamDecl``,
repoints ``equipment_decided_upgrade_plan_json`` (``0x89FFBC``/``0x89FFC0``),
raises the table loop bound at ``0x8A01A0`` from ``#0x21c`` to ``#0x258``, and
hooks ``0x7EB358`` (``bl equipment_decided_upgrade_plan_json`` inside
``EQUIPMENT_AUTO_GRADEUP``) so a client request of ``set_enchant_cnt == 9``
updates ``x24`` (and ``x2``) to ``min(10, max_enchant_cnt)`` before BOTH plan
cost calculation and ``EquipmentGradeupStateAccess::gradeup`` (``0x7EE818``).
"""

from __future__ import annotations

import hashlib
import struct

from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

from core.elf_mapping import read_load_segments, translate_vaddr

# Sub-slice inside parseTemplateParamDecl (0xB35DE4..0xB362C8)
EQUIP_G10_CAVE_START = 0xB35DE4
EQUIP_G10_TABLE_VADDR = 0xB35DE4  # 50 rows * 12 B = 600 B (0xB35DE4..0xB3603C)
EQUIP_G10_TABLE_SIZE = 50 * 12
EQUIP_G10_HOOK_VADDR = 0xB3603C   # 68 B stub (0xB3603C..0xB36080)
EQUIP_G10_CAVE_END = 0xB36080
EQUIP_G10_CAVE_SIZE = EQUIP_G10_CAVE_END - EQUIP_G10_CAVE_START  # 668 B

# Original table and code sites
ORIG_DECIDED_TABLE_VADDR = 0x6755B8
ORIG_DECIDED_TABLE_ROWS = 45
ORIG_DECIDED_TABLE_SIZE = ORIG_DECIDED_TABLE_ROWS * 12  # 540 B (0x21C)

TABLE_ADRP_SITE = 0x89FFBC
TABLE_ADRP_STOCK = bytes.fromhex("bceeffd09ce31691")  # adrp x28, #0x675000; add x28, x28, #0x5b8

LOOP_BOUND_SITE = 0x8A01A0
LOOP_BOUND_STOCK = bytes.fromhex("1f7108f1")  # cmp x8, #0x21c

TARGET_CLAMP_SITE = 0x7EB358
TARGET_CLAMP_STOCK = bytes.fromhex("e7d20294")  # bl #0x89fef4
FN_EQUIP_ENCHANT_MAX = 0x89FD60
FN_EQUIP_DECIDED_PLAN = 0x89FEF4

# Deterministic step-9 decided-gold rows (grades 1..5, ~1.5x step-8 decided cost)
STEP9_DECIDED_ROWS: tuple[tuple[int, int, int], ...] = (
    (1, 9, 21035),
    (2, 9, 68522),
    (3, 9, 232275),
    (4, 9, 506534),
    (5, 9, 746718),
)


def _asm(source: str, address: int) -> bytes:
    code, count = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(source, addr=address)
    if not count or code is None:
        raise ValueError(f"Keystone failed to assemble equipment_guaranteed_10 at {address:#x}")
    return bytes(code)


def build_extended_decided_table(stock_table_bytes: bytes) -> bytes:
    """Build the 50-row relocated ``kFwtDecidedEnchantRows`` (600 B)."""
    if len(stock_table_bytes) != ORIG_DECIDED_TABLE_SIZE:
        raise ValueError(f"Expected {ORIG_DECIDED_TABLE_SIZE} B stock table, got {len(stock_table_bytes)}")
    extra = b"".join(struct.pack("<3i", g, step, cost) for g, step, cost in STEP9_DECIDED_ROWS)
    return stock_table_bytes + extra


def build_target_clamp_stub() -> bytes:
    """Assemble the target override + low-tier clamp stub at ``EQUIP_G10_HOOK_VADDR``."""
    source = f"""
    eq_clamp_entry:
        // x24 = requested set_enchant_cnt, x1 = equip_row JSON std::string*
        cmp x24, #9
        b.ne call_plan
        stp x8, x30, [sp, #-0x20]!
        stp x0, x1, [sp, #0x10]
        mov x0, x1
        bl {FN_EQUIP_ENCHANT_MAX:#x}
        mov x24, #10
        cmp x0, #1
        b.lt restore_regs
        cmp x24, x0
        csel x24, x0, x24, gt
    restore_regs:
        ldp x0, x1, [sp, #0x10]
        ldp x8, x30, [sp], #0x20
        mov x2, x24
    call_plan:
        b {FN_EQUIP_DECIDED_PLAN:#x}
    """
    stub = _asm(source, EQUIP_G10_HOOK_VADDR)
    max_len = EQUIP_G10_CAVE_END - EQUIP_G10_HOOK_VADDR
    if len(stub) > max_len:
        raise ValueError(f"Equipment G10 stub ({len(stub)} B) exceeds budget ({max_len} B)")
    return stub


def _expected_repoint_pair() -> bytes:
    page = EQUIP_G10_TABLE_VADDR & ~0xFFF
    off = EQUIP_G10_TABLE_VADDR & 0xFFF
    return _asm(f"adrp x28, {page:#x}\nadd x28, x28, #{off:#x}", TABLE_ADRP_SITE)


def _expected_loop_bound() -> bytes:
    return _asm(f"cmp x8, #{EQUIP_G10_TABLE_SIZE:#x}", LOOP_BOUND_SITE)


def apply_equipment_guaranteed_10(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 03.12 (``--equipment-guaranteed-10``) onto ``patched``."""
    from core.core_patches import REFERENCE_SO_SHA256

    if hashlib.sha256(reference).hexdigest() != REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    ref_loads = read_load_segments(reference)
    loads = read_load_segments(patched)

    orig_tbl_off = translate_vaddr(ref_loads, ORIG_DECIDED_TABLE_VADDR, ORIG_DECIDED_TABLE_SIZE)
    ext_table = build_extended_decided_table(reference[orig_tbl_off:orig_tbl_off + ORIG_DECIDED_TABLE_SIZE])
    stub = build_target_clamp_stub()
    repoint = _expected_repoint_pair()
    new_bound = _expected_loop_bound()
    clamp_br = _asm(f"bl {EQUIP_G10_HOOK_VADDR:#x}", TARGET_CLAMP_SITE)

    cave_off = translate_vaddr(loads, EQUIP_G10_CAVE_START, EQUIP_G10_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, EQUIP_G10_CAVE_START, EQUIP_G10_CAVE_SIZE)
    stub_off = translate_vaddr(loads, EQUIP_G10_HOOK_VADDR, len(stub))
    adrp_off = translate_vaddr(loads, TABLE_ADRP_SITE, 8)
    bound_off = translate_vaddr(loads, LOOP_BOUND_SITE, 4)
    clamp_off = translate_vaddr(loads, TARGET_CLAMP_SITE, 4)

    # Idempotence check
    if (
        patched[cave_off:cave_off + EQUIP_G10_TABLE_SIZE] == ext_table
        and patched[stub_off:stub_off + len(stub)] == stub
        and patched[adrp_off:adrp_off + 8] == repoint
        and patched[bound_off:bound_off + 4] == new_bound
        and patched[clamp_off:clamp_off + 4] == clamp_br
    ):
        return bytes(patched)

    # Fail-closed original-byte checks
    if patched[cave_off:cave_off + EQUIP_G10_CAVE_SIZE] != reference[ref_cave_off:ref_cave_off + EQUIP_G10_CAVE_SIZE]:
        raise ValueError(f"Equipment G10 cave overlaps an existing patch at {EQUIP_G10_CAVE_START:#x}")
    if patched[adrp_off:adrp_off + 8] != TABLE_ADRP_STOCK:
        raise ValueError(f"Unexpected adrp/add at {TABLE_ADRP_SITE:#x}: {patched[adrp_off:adrp_off + 8].hex()}")
    if patched[bound_off:bound_off + 4] != LOOP_BOUND_STOCK:
        raise ValueError(f"Unexpected loop bound at {LOOP_BOUND_SITE:#x}: {patched[bound_off:bound_off + 4].hex()}")
    if patched[clamp_off:clamp_off + 4] != TARGET_CLAMP_STOCK:
        raise ValueError(f"Unexpected instruction at {TARGET_CLAMP_SITE:#x}: {patched[clamp_off:clamp_off + 4].hex()}")

    out = bytearray(patched)
    out[cave_off:cave_off + EQUIP_G10_TABLE_SIZE] = ext_table
    out[stub_off:stub_off + len(stub)] = stub
    out[adrp_off:adrp_off + 8] = repoint
    out[bound_off:bound_off + 4] = new_bound
    out[clamp_off:clamp_off + 4] = clamp_br
    return bytes(out)


def inspect_equipment_guaranteed_10(data: bytes | bytearray) -> bool:
    """Independently verify Feature 03.12 (``--equipment-guaranteed-10``)."""
    raw = bytes(data)
    loads = read_load_segments(raw)

    orig_tbl_off = translate_vaddr(loads, ORIG_DECIDED_TABLE_VADDR, ORIG_DECIDED_TABLE_SIZE)
    ext_table = build_extended_decided_table(raw[orig_tbl_off:orig_tbl_off + ORIG_DECIDED_TABLE_SIZE])
    stub = build_target_clamp_stub()

    cave_off = translate_vaddr(loads, EQUIP_G10_CAVE_START, EQUIP_G10_TABLE_SIZE)
    stub_off = translate_vaddr(loads, EQUIP_G10_HOOK_VADDR, len(stub))
    adrp_off = translate_vaddr(loads, TABLE_ADRP_SITE, 8)
    bound_off = translate_vaddr(loads, LOOP_BOUND_SITE, 4)
    clamp_off = translate_vaddr(loads, TARGET_CLAMP_SITE, 4)

    return (
        raw[cave_off:cave_off + EQUIP_G10_TABLE_SIZE] == ext_table
        and raw[stub_off:stub_off + len(stub)] == stub
        and raw[adrp_off:adrp_off + 8] == _expected_repoint_pair()
        and raw[bound_off:bound_off + 4] == _expected_loop_bound()
        and raw[clamp_off:clamp_off + 4] == _asm(f"bl {EQUIP_G10_HOOK_VADDR:#x}", TARGET_CLAMP_SITE)
    )
