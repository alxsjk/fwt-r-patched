"""Native ELF patch for Basic Skill One-Click Max Upgrade (Feature 13.06: --basic-skill-max).

Hooks ``SKILL_LEVELUP_CREATURE`` at ``0x800E40`` (call to
``CreatureSkillStateAccess::level_up`` at ``0x8C4A54``) and ``0x8C4CF0``
(own-vs-perfect gene split inside ``level_up``) using the audited
``demangler-only`` cave ``0xB3B608..0xB3BA84`` (``FunctionEncoding::printRight``,
1,148 bytes).

For basic skills (``skill_no`` 1..4, field ``skill_level_01..04``), a single
upgrade advances the skill as many consecutive steps toward level 10 as one
selected gene type can afford:
  * Own-hero genes take priority whenever ``own_balance >= cost[L]``.
  * Otherwise, universal perfect genes (item ``"39999"``) are used without
    mixing any remaining own-gene crumbs (``x9 = 0`` at ``0x8C4CF0``).
  * If neither pool can fund ``cost[L]``, stock error handling runs unchanged.
  * ``skill_no == 5`` (Awakening skill, field ``passive_level``) bypasses the
    hook completely and keeps stock ``+1`` behavior.
"""

from __future__ import annotations

import hashlib

from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

from core.elf_mapping import read_load_segments, translate_vaddr

# Audited demangler-only cave: FunctionEncoding::printRight (0xB3B608..0xB3BA84)
BASIC_SKILL_MAX_CAVE_START = 0xB3B608
BASIC_SKILL_MAX_CAVE_END = 0xB3BA84
BASIC_SKILL_MAX_CAVE_SIZE = BASIC_SKILL_MAX_CAVE_END - BASIC_SKILL_MAX_CAVE_START  # 1,148 B

# Hook sites
CALL_LEVEL_UP_SITE = 0x800E40
CALL_LEVEL_UP_STOCK = bytes.fromhex("050f0394")  # bl #0x8c4a54

SPLIT_POOL_SITE = 0x8C4CF0
SPLIT_POOL_STOCK = bytes.fromhex("ff021ceb")  # cmp x23, x28
SPLIT_POOL_STOCK_CONT = 0x8C4CF4
SPLIT_POOL_PERFECT_CONT = 0x8C4CFC

# Existing server functions and data tables
FN_LEVEL_UP = 0x8C4A54
FN_STATE_GENE_COUNT = 0xA284A0
FN_FIND_ITEM_JSON = 0x889440
FN_JSON_GET_INT = 0x7E08B8
FN_OPERATOR_DELETE = 0xB45EE0

SKILL_COST_TABLE_VADDR = 0x6D39F4
SKILL_COST_TABLE_BYTES = 0x6778  # 586 rows * 44 bytes (0x2C)
SKILL_COST_ROW_STRIDE = 0x2C


def _asm(source: str, address: int) -> bytes:
    code, count = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(source, addr=address)
    if not count or code is None:
        raise ValueError(f"Keystone failed to assemble basic_skill_max at {address:#x}")
    return bytes(code)


def _mov64(reg: str, value: int) -> str:
    parts = [f"movz {reg}, #{value & 0xFFFF:#x}"]
    for shift in (16, 32, 48):
        chunk = (value >> shift) & 0xFFFF
        if chunk:
            parts.append(f"movk {reg}, #{chunk:#x}, lsl #{shift}")
    return "\n        ".join(parts)


def build_basic_skill_max_cave() -> tuple[bytes, int]:
    """Assemble the ARM64 cave at ``BASIC_SKILL_MAX_CAVE_START``.

    Returns ``(cave_bytes, split_helper_vaddr)``.
    """
    # Item code "39999" (len 5 -> SSO tag 0x0a) and key "item_count" (len 10 -> SSO tag 0x14)
    item_count_lo = int.from_bytes(b"item_cou", "little")  # 0x756f635f6d657469
    item_count_hi = int.from_bytes(b"nt\x00\x00", "little")  # 0x0000746e

    source = f"""
    entry_level_up_hook:
        // Check skill_field_name (x3) first char == 's' (0x73) for skill_level_01..04.
        // Awakening skill (skill_no == 5) uses "passive_level" ('p') -> stock fallback.
        ldrb w9, [x3]
        tst w9, #1
        b.ne field_heap
        ldrb w10, [x3, #1]
        b field_checked
    field_heap:
        ldr x11, [x3, #16]
        cbz x11, fallback_stock
        ldrb w10, [x11]
    field_checked:
        cmp w10, #0x73
        b.ne fallback_stock

        // Only advance when 1 <= current_level (x4) < 10.
        cmp x4, #1
        b.lt fallback_stock
        cmp x4, #10
        b.ge fallback_stock

        // Read resolved skill_id from caller's frame [sp, #0x1c0] before adjusting sp.
        ldr x9, [sp, #0x1c0]

        // Allocate stack frame:
        //   [sp+0x00..0x3F]: saved x0..x5, x8, skill_id (8 * 8 = 64 B)
        //   [sp+0x40..0x57]: SSO string "39999" (24 B)
        //   [sp+0x58..0x6F]: out item_json std::string (24 B)
        //   [sp+0x70..0x87]: SSO string "item_count" (24 B)
        //   [sp+0x90..0xDF]: saved x19..x26, x29, x30 (10 * 8 = 80 B)
        sub sp, sp, #0xe0
        stp x29, x30, [sp, #0xd0]
        stp x19, x20, [sp, #0xc0]
        stp x21, x22, [sp, #0xb0]
        stp x23, x24, [sp, #0xa0]
        stp x25, x26, [sp, #0x90]
        add x29, sp, #0xd0

        stp x0, x1, [sp, #0x00]
        stp x2, x3, [sp, #0x10]
        stp x4, x5, [sp, #0x20]
        stp x8, x9, [sp, #0x30]

        mov x19, x0            // state_json
        mov x20, x2            // gene_code
        mov x21, x4            // L (current_level, 1..9)
        mov x22, x9            // skill_id

        // Lookup skill_id in kFwtSkillLevelCostRows (0x6D39F4, 0x6778 B, stride 0x2C).
        adrp x23, {SKILL_COST_TABLE_VADDR & ~0xFFF:#x}
        add x23, x23, #{SKILL_COST_TABLE_VADDR & 0xFFF:#x}
        mov w10, #{SKILL_COST_TABLE_BYTES:#x}
    tbl_loop:
        ldrsw x11, [x23]
        cmp x22, x11
        b.eq tbl_found
        add x23, x23, #{SKILL_COST_ROW_STRIDE:#x}
        subs w10, w10, #{SKILL_COST_ROW_STRIDE:#x}
        b.ne tbl_loop
        b restore_and_call

    tbl_found:
        // x23 = matching row pointer. Verify cost[L] > 0.
        ldr w24, [x23, x21, lsl #2]
        cmp w24, #0
        b.le restore_and_call

        // 1. Check own-hero gene balance via state_gene_count_for_code_json(state, gene_code).
        mov x0, x19
        mov x1, x20
        bl {FN_STATE_GENE_COUNT:#x}
        // x0 = own_balance
        cmp x0, w24, sxtw
        b.lt try_perfect
        mov x25, x0            // budget = own_balance
        mov w26, #0            // no_mix_flag = 0 (own genes only)
        b compute_jump

    try_perfect:
        // 2. Own genes cannot fund cost[L]; query perfect gene ("39999") item_count.
        // Build SSO "39999" at [sp, #0x40]
        add x12, sp, #0x40
        str xzr, [x12]
        str xzr, [x12, #8]
        str xzr, [x12, #16]
        mov w8, #0x0a
        movz w9, #0x3933
        movk w9, #0x3939, lsl #16
        mov w10, #0x39
        strb w8, [x12]
        stur w9, [x12, #1]
        sturh w10, [x12, #5]

        // Zero out_item_json at [sp, #0x58]
        str xzr, [sp, #0x58]
        str xzr, [sp, #0x60]
        str xzr, [sp, #0x68]

        add x8, sp, #0x58
        mov x0, x19
        add x1, sp, #0x40
        bl {FN_FIND_ITEM_JSON:#x}

        // Check if out_item_json is empty
        ldrb w8, [sp, #0x58]
        ldr x9, [sp, #0x60]
        lsr x10, x8, #1
        tst w8, #1
        csel x11, x10, x9, eq
        cbz x11, free_item_and_restore

        // Build SSO "item_count" at [sp, #0x70]
        add x12, sp, #0x70
        str xzr, [x12]
        str xzr, [x12, #8]
        str xzr, [x12, #16]
        mov w8, #0x14
        strb w8, [x12]
        {_mov64('x9', item_count_lo)}
        stur x9, [x12, #1]
        movz w10, #{item_count_hi & 0xFFFF:#x}
        sturh w10, [x12, #9]
        strb wzr, [x12, #11]

        add x0, sp, #0x58
        add x1, sp, #0x70
        mov x2, xzr
        bl {FN_JSON_GET_INT:#x}
        cmp x0, #0
        csel x25, x0, xzr, gt

        // Free out_item_json heap buffer if long string
        ldrb w8, [sp, #0x58]
        tbz w8, #0, perfect_freed
        ldr x0, [sp, #0x68]
        bl {FN_OPERATOR_DELETE:#x}
    perfect_freed:
        cmp x25, w24, sxtw
        b.lt restore_and_call
        mov w26, #1            // no_mix_flag = 1 (perfect genes only)
        b compute_jump

    free_item_and_restore:
        ldrb w8, [sp, #0x58]
        tbz w8, #0, restore_and_call
        ldr x0, [sp, #0x68]
        bl {FN_OPERATOR_DELETE:#x}
        b restore_and_call

    compute_jump:
        // Accumulate consecutive steps from cur = L (x21) while cur < 10 and total + c <= budget (x25).
        mov x9, x21            // cur = L
        mov x10, xzr           // total = 0
    step_loop:
        cmp x9, #10
        b.ge step_done
        ldr w11, [x23, x9, lsl #2]
        cmp w11, #0
        b.le step_done
        add x12, x10, w11, sxtw
        cmp x12, x25
        b.gt step_done
        mov x10, x12
        add x9, x9, #1
        b step_loop

    step_done:
        // Require at least 1 step advanced (cur > L and total > 0).
        cmp x9, x21
        b.le restore_and_call
        cbz x10, restore_and_call

        // Pass x4 = (cur - 1) [with bit 63 set if perfect-only], x5 = total.
        sub x9, x9, #1
        cbz w26, store_override
        orr x9, x9, #0x8000000000000000
    store_override:
        stp x9, x10, [sp, #0x20]

    restore_and_call:
        ldp x0, x1, [sp, #0x00]
        ldp x2, x3, [sp, #0x10]
        ldp x4, x5, [sp, #0x20]
        ldr x8, [sp, #0x30]
        ldp x25, x26, [sp, #0x90]
        ldp x23, x24, [sp, #0xa0]
        ldp x21, x22, [sp, #0xb0]
        ldp x19, x20, [sp, #0xc0]
        ldp x29, x30, [sp, #0xd0]
        add sp, sp, #0xe0
    fallback_stock:
        b {FN_LEVEL_UP:#x}

    .p2align 2
    split_pool_hook:
        // Entered from 0x8C4CF0 inside CreatureSkillStateAccess::level_up.
        // [sp, #0x58] holds x4 (current_level, with bit 63 = perfect-only flag).
        ldr x10, [sp, #0x58]
        tbz x10, #63, split_stock
        and x10, x10, #0x7fffffffffffffff
        str x10, [sp, #0x58]
        mov x9, xzr            // spend 0 own genes
        mov x8, x28            // spend total_cost from perfect genes ("39999")
        b {SPLIT_POOL_PERFECT_CONT:#x}
    split_stock:
        cmp x23, x28
        b {SPLIT_POOL_STOCK_CONT:#x}
    """

    # Assemble first to find split_pool_hook exact offset via a two-part assembly or marker.
    # Split assembly cleanly: assemble main entry, align to 4B, then assemble split_pool_hook.
    main_src, split_src = source.split(".p2align 2\n    split_pool_hook:")
    main_bytes = _asm(main_src, BASIC_SKILL_MAX_CAVE_START)
    split_vaddr = BASIC_SKILL_MAX_CAVE_START + len(main_bytes)
    assert split_vaddr % 4 == 0
    split_bytes = _asm("split_pool_hook:" + split_src, split_vaddr)
    cave = main_bytes + split_bytes
    if len(cave) > BASIC_SKILL_MAX_CAVE_SIZE:
        raise ValueError(
            f"Basic skill max cave ({len(cave)} B) exceeds budget ({BASIC_SKILL_MAX_CAVE_SIZE} B)"
        )
    return cave, split_vaddr


def apply_basic_skill_max(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 13.06 (``--basic-skill-max``) onto ``patched``."""
    from core.core_patches import REFERENCE_SO_SHA256

    if hashlib.sha256(reference).hexdigest() != REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    cave, split_vaddr = build_basic_skill_max_cave()
    call_branch = _asm(f"bl {BASIC_SKILL_MAX_CAVE_START:#x}", CALL_LEVEL_UP_SITE)
    split_branch = _asm(f"b {split_vaddr:#x}", SPLIT_POOL_SITE)

    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)

    cave_off = translate_vaddr(loads, BASIC_SKILL_MAX_CAVE_START, BASIC_SKILL_MAX_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, BASIC_SKILL_MAX_CAVE_START, BASIC_SKILL_MAX_CAVE_SIZE)
    call_off = translate_vaddr(loads, CALL_LEVEL_UP_SITE, 4)
    split_off = translate_vaddr(loads, SPLIT_POOL_SITE, 4)

    # Idempotence check
    if (
        patched[cave_off:cave_off + len(cave)] == cave
        and patched[call_off:call_off + 4] == call_branch
        and patched[split_off:split_off + 4] == split_branch
    ):
        return bytes(patched)

    # Fail-closed original-byte verification
    if patched[cave_off:cave_off + BASIC_SKILL_MAX_CAVE_SIZE] != reference[ref_cave_off:ref_cave_off + BASIC_SKILL_MAX_CAVE_SIZE]:
        raise ValueError(f"Basic skill max cave overlaps an existing patch at {BASIC_SKILL_MAX_CAVE_START:#x}")
    if patched[call_off:call_off + 4] != CALL_LEVEL_UP_STOCK:
        raise ValueError(
            f"Unexpected instruction at {CALL_LEVEL_UP_SITE:#x}: {patched[call_off:call_off + 4].hex()}"
        )
    if patched[split_off:split_off + 4] != SPLIT_POOL_STOCK:
        raise ValueError(
            f"Unexpected instruction at {SPLIT_POOL_SITE:#x}: {patched[split_off:split_off + 4].hex()}"
        )

    out = bytearray(patched)
    out[cave_off:cave_off + len(cave)] = cave
    out[call_off:call_off + 4] = call_branch
    out[split_off:split_off + 4] = split_branch
    return bytes(out)


def inspect_basic_skill_max(data: bytes | bytearray) -> bool:
    """Independently verify Feature 13.06 (``--basic-skill-max``) in ``libfwt_local_server.so``."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    cave, split_vaddr = build_basic_skill_max_cave()

    cave_off = translate_vaddr(loads, BASIC_SKILL_MAX_CAVE_START, len(cave))
    call_off = translate_vaddr(loads, CALL_LEVEL_UP_SITE, 4)
    split_off = translate_vaddr(loads, SPLIT_POOL_SITE, 4)

    return (
        raw[cave_off:cave_off + len(cave)] == cave
        and raw[call_off:call_off + 4] == _asm(f"bl {BASIC_SKILL_MAX_CAVE_START:#x}", CALL_LEVEL_UP_SITE)
        and raw[split_off:split_off + 4] == _asm(f"b {split_vaddr:#x}", SPLIT_POOL_SITE)
    )
