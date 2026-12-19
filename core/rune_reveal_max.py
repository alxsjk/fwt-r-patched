"""Native ELF patches for Rune Attribute Reveal (04.06), Rune Max Upgrade (04.07),
and Rune Guaranteed Upgrade to +15 (04.08).

Uses disjoint sub-slices inside the audited ``demangler-only`` cave
``0xB35DE4..0xB362C8`` (``parseTemplateParamDecl``):
  * ``04.07`` (``--rune-max-upgrade``): ``0xB36080..0xB360A0`` (32 B).
    Hooks ``0x828338`` (``bl rune_normal_enchant_success_json`` inside
    ``RUNE_ENCHANT``), raises ``w22`` directly to ``15`` (the universal 5-star
    max across all 270 rows in ``kFwtRuneRows``), and returns ``1`` (forced
    success) while keeping the single-step normal gold cost in ``x3`` and
    leaving ``RUNE_AUTO_ENCHANT`` at stock ``+12`` so players can preview
    sub-stats and sell unwanted runes.
  * ``04.08`` (``--rune-guaranteed-15``, opt-in): ``0xB360A0..0xB36100`` (96 B).
    Hooks ``0x827104`` (``bl rune_decided_enchant_gold_json`` inside
    ``RUNE_AUTO_ENCHANT``) so guaranteed rune upgrades targeting ``+12`` jump
    straight to 5-star ``+15`` (while explicit lower targets like ``+3/+6/+9``
    remain untouched).
  * ``04.06`` (``--rune-reveal``, server-only ``+12`` delivery profile):
    ``0xB36100..0xB362C8`` (456 B). Hooks ``0xA2E310`` (``bl roll_rune_options``
    inside ``grant_rune_json``) so newly granted 4-star runes receive
    ``"enchant_cnt":12`` (Pink), are normalized with ``max_enchant_cnt = 15`` via
    ``normalize_rune_row_json`` (``0x914828``), and then roll all 4 random
    sub-stats via ``0xA2E65C`` before ``grant_rune_json`` writes ``"options"``.
"""

from __future__ import annotations

import hashlib

from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

from core.elf_mapping import read_load_segments, translate_vaddr

# Sub-slices inside parseTemplateParamDecl (0xB35DE4..0xB362C8)
RUNE_MAX_CAVE_START = 0xB36080
RUNE_MAX_CAVE_END = 0xB360A0
RUNE_MAX_CAVE_SIZE = RUNE_MAX_CAVE_END - RUNE_MAX_CAVE_START  # 32 B

RUNE_G15_CAVE_START = 0xB360A0
RUNE_G15_CAVE_END = 0xB36100
RUNE_G15_CAVE_SIZE = RUNE_G15_CAVE_END - RUNE_G15_CAVE_START  # 96 B

RUNE_REVEAL_CAVE_START = 0xB36100
RUNE_REVEAL_CAVE_END = 0xB362C8
RUNE_REVEAL_CAVE_SIZE = RUNE_REVEAL_CAVE_END - RUNE_REVEAL_CAVE_START  # 456 B

# Hook sites & stock instructions
RUNE_MAX_HOOK_SITE = 0x828338
RUNE_MAX_HOOK_STOCK = bytes.fromhex("47b30394")  # bl #0x915054

RUNE_G15_HOOK_SITE = 0x827104
RUNE_G15_HOOK_STOCK = bytes.fromhex("30b70394")  # bl #0x914dc4

RUNE_REVEAL_HOOK_SITE = 0xA2E310
RUNE_REVEAL_HOOK_STOCK = bytes.fromhex("d3000094")  # bl #0xa2e65c

# Existing server functions
FN_NORMALIZE_RUNE_ROW = 0x914828
FN_RUNE_DECIDED_GOLD = 0x914DC4
FN_REPLACE_RAW_VALUE = 0x880C20
FN_ROLL_RUNE_OPTIONS = 0xA2E65C


def _asm(source: str, address: int) -> bytes:
    code, count = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(source, addr=address)
    if not count or code is None:
        raise ValueError(f"Keystone failed to assemble rune_reveal_max at {address:#x}")
    return bytes(code)


def _mov64(reg: str, value: int) -> str:
    parts = [f"movz {reg}, #{value & 0xFFFF:#x}"]
    for shift in (16, 32, 48):
        chunk = (value >> shift) & 0xFFFF
        if chunk:
            parts.append(f"movk {reg}, #{chunk:#x}, lsl #{shift}")
    return "\n        ".join(parts)


def build_rune_max_cave() -> bytes:
    """Assemble the ARM64 stub for Feature 04.07 normal gold upgrade (``RUNE_ENCHANT``)."""
    source = """
    rune_max_entry:
        // All 270 runes in kFwtRuneRows evolve to 5-star (+15); normalize_rune_row_json
        // promotes rune_code & max_enchant_cnt automatically inside enchant().
        mov w0, #15
        cmp w0, w22
        csel w22, w0, w22, gt
        mov w0, #1
        ret
    """
    cave = _asm(source, RUNE_MAX_CAVE_START)
    if len(cave) > RUNE_MAX_CAVE_SIZE:
        raise ValueError(f"Rune max cave ({len(cave)} B) exceeds budget ({RUNE_MAX_CAVE_SIZE} B)")
    return cave


def build_rune_guaranteed_15_cave() -> bytes:
    """Assemble the ARM64 stub for Feature 04.08 guaranteed upgrade (``RUNE_AUTO_ENCHANT`` +12 -> +15)."""
    source = f"""
    rune_g15_entry:
        cmp w22, #12
        b.ne call_decided_gold
        mov w22, #15
        mov w2, #15
    call_decided_gold:
        b {FN_RUNE_DECIDED_GOLD:#x}
    """
    cave = _asm(source, RUNE_G15_CAVE_START)
    if len(cave) > RUNE_G15_CAVE_SIZE:
        raise ValueError(f"Rune G15 cave ({len(cave)} B) exceeds budget ({RUNE_G15_CAVE_SIZE} B)")
    return cave


FN_PARSE_RUNE_ROW = 0xA1E57C
BOSS_DMG_GRADE4_OPTION_ID = "429400"


def build_rune_reveal_cave() -> bytes:
    """Assemble the ARM64 stub for Feature 04.06 (``--rune-reveal``, 4-star ``+12`` + Pink + Boss DMG)."""
    enc_lo = int.from_bytes(b"enchant_", "little")
    enc_hi = int.from_bytes(b"cnt\x00", "little")
    val_12 = int.from_bytes(b"12\x00\x00", "little")
    boss_tag_and_id = int.from_bytes(b"\x0c429400\x00", "little")

    source = f"""
    rune_reveal_entry:
        sub sp, sp, #0x80
        stp x29, x30, [sp, #0x70]
        stp x19, x20, [sp, #0x60]
        stp x21, x22, [sp, #0x50]
        str x23, [sp, #0x40]
        add x29, sp, #0x70

        mov x19, x0            // state_json*
        mov x20, x1            // rune_row JSON std::string*
        mov x21, x2            // rune_idx
        mov x22, x3            // empty existing-options vector*
        mov x23, x8            // out std::string* (rolled options)

        // Inspect rune_grade via parse_rune_row(rune_row, &info[0x1c]).
        stp xzr, xzr, [sp]
        stp xzr, xzr, [sp, #0x10]
        mov x0, x20
        mov x1, sp
        bl {FN_PARSE_RUNE_ROW:#x}
        tbz w0, #0, non_four_star
        ldr w9, [sp, #0x0c]
        cmp w9, #4
        b.ne non_four_star

        // Build SSO "enchant_cnt" (len 11 -> tag 0x16) at [sp, #0x00]
        mov x12, sp
        str xzr, [x12]
        str xzr, [x12, #8]
        str xzr, [x12, #16]
        mov w8, #0x16
        strb w8, [x12]
        {_mov64('x9', enc_lo)}
        stur x9, [x12, #1]
        {_mov64('x10', enc_hi)}
        stur w10, [x12, #9]

        // Build SSO "12" (len 2 -> tag 0x04) at [sp, #0x20]
        add x12, sp, #0x20
        str xzr, [x12]
        str xzr, [x12, #8]
        str xzr, [x12, #16]
        mov w8, #0x04
        strb w8, [x12]
        movz w9, #{val_12 & 0xFFFF:#x}
        sturh w9, [x12, #1]
        strb wzr, [x12, #3]

        // Set "enchant_cnt":12 on 4-star rune_row
        mov x0, x20
        mov x1, sp
        add x2, sp, #0x20
        bl {FN_REPLACE_RAW_VALUE:#x}

        // Promote rune_code to Pink (quality 5) and max_enchant_cnt to 15
        mov x0, x20
        bl {FN_NORMALIZE_RUNE_ROW:#x}

        // Seed existing_vec = ["429400"] (+% Boss Damage, Grade 4, slot=0) at [sp, #0x20]
        // so FN_ROLL_RUNE_OPTIONS locks optionType=29 once and deduplicates it from slots 1..3.
        {_mov64('x8', boss_tag_and_id)}
        str x8, [sp]
        stp xzr, xzr, [sp, #8]
        mov x9, sp
        add x10, sp, #0x18
        stp x9, x10, [sp, #0x20]
        str x10, [sp, #0x30]

        mov x0, x19
        mov x1, x20
        mov x2, x21
        add x3, sp, #0x20
        mov x8, x23
        bl {FN_ROLL_RUNE_OPTIONS:#x}

        // Rotate Boss Damage from slot 0 into slot (rune_idx % 3) in long out_string (slots 0..2).
        ldrb w8, [x23]
        tbz w8, #0, done
        ldr x9, [x23, #8]
        cmp x9, #35
        b.lo done
        ldr x10, [x23, #16]
        mov x11, #3
        udiv x12, x21, x11
        msub x12, x12, x11, x21
        cbz x12, done
        mov x11, #9
        mul x12, x12, x11
        add x12, x12, #2
        add x13, x10, x12
        ldr w14, [x10, #2]
        ldrh w15, [x10, #6]
        ldr w8, [x13]
        ldrh w9, [x13, #4]
        str w8, [x10, #2]
        strh w9, [x10, #6]
        str w14, [x13]
        strh w15, [x13, #4]
        b done

    non_four_star:
        mov x0, x19
        mov x1, x20
        mov x2, x21
        mov x3, x22
        mov x8, x23
        bl {FN_ROLL_RUNE_OPTIONS:#x}

    done:
        ldr x23, [sp, #0x40]
        ldp x21, x22, [sp, #0x50]
        ldp x19, x20, [sp, #0x60]
        ldp x29, x30, [sp, #0x70]
        add sp, sp, #0x80
        ret
    """
    cave = _asm(source, RUNE_REVEAL_CAVE_START)
    if len(cave) > RUNE_REVEAL_CAVE_SIZE:
        raise ValueError(
            f"Rune reveal cave ({len(cave)} B) exceeds budget ({RUNE_REVEAL_CAVE_SIZE} B)"
        )
    return cave


def apply_rune_max_upgrade(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 04.07 (``--rune-max-upgrade``) onto ``patched``."""
    from core.core_patches import REFERENCE_SO_SHA256

    if hashlib.sha256(reference).hexdigest() != REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    cave = build_rune_max_cave()
    branch = _asm(f"bl {RUNE_MAX_CAVE_START:#x}", RUNE_MAX_HOOK_SITE)

    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)
    cave_off = translate_vaddr(loads, RUNE_MAX_CAVE_START, RUNE_MAX_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, RUNE_MAX_CAVE_START, RUNE_MAX_CAVE_SIZE)
    hook_off = translate_vaddr(loads, RUNE_MAX_HOOK_SITE, 4)

    if patched[cave_off:cave_off + len(cave)] == cave and patched[hook_off:hook_off + 4] == branch:
        return bytes(patched)

    if patched[cave_off:cave_off + RUNE_MAX_CAVE_SIZE] != reference[ref_cave_off:ref_cave_off + RUNE_MAX_CAVE_SIZE]:
        raise ValueError(f"Rune max cave overlaps an existing patch at {RUNE_MAX_CAVE_START:#x}")
    if patched[hook_off:hook_off + 4] != RUNE_MAX_HOOK_STOCK:
        raise ValueError(
            f"Unexpected instruction at {RUNE_MAX_HOOK_SITE:#x}: {patched[hook_off:hook_off + 4].hex()}"
        )

    out = bytearray(patched)
    out[cave_off:cave_off + len(cave)] = cave
    out[hook_off:hook_off + 4] = branch
    return bytes(out)


def inspect_rune_max_upgrade(data: bytes | bytearray) -> bool:
    """Independently verify Feature 04.07 (``--rune-max-upgrade``)."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    cave = build_rune_max_cave()
    cave_off = translate_vaddr(loads, RUNE_MAX_CAVE_START, len(cave))
    hook_off = translate_vaddr(loads, RUNE_MAX_HOOK_SITE, 4)
    return (
        raw[cave_off:cave_off + len(cave)] == cave
        and raw[hook_off:hook_off + 4] == _asm(f"bl {RUNE_MAX_CAVE_START:#x}", RUNE_MAX_HOOK_SITE)
    )


def apply_rune_guaranteed_15(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 04.08 (``--rune-guaranteed-15``, opt-in) onto ``patched``."""
    from core.core_patches import REFERENCE_SO_SHA256

    if hashlib.sha256(reference).hexdigest() != REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    cave = build_rune_guaranteed_15_cave()
    branch = _asm(f"bl {RUNE_G15_CAVE_START:#x}", RUNE_G15_HOOK_SITE)

    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)
    cave_off = translate_vaddr(loads, RUNE_G15_CAVE_START, RUNE_G15_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, RUNE_G15_CAVE_START, RUNE_G15_CAVE_SIZE)
    hook_off = translate_vaddr(loads, RUNE_G15_HOOK_SITE, 4)

    if patched[cave_off:cave_off + len(cave)] == cave and patched[hook_off:hook_off + 4] == branch:
        return bytes(patched)

    if patched[cave_off:cave_off + RUNE_G15_CAVE_SIZE] != reference[ref_cave_off:ref_cave_off + RUNE_G15_CAVE_SIZE]:
        raise ValueError(f"Rune G15 cave overlaps an existing patch at {RUNE_G15_CAVE_START:#x}")
    if patched[hook_off:hook_off + 4] != RUNE_G15_HOOK_STOCK:
        raise ValueError(
            f"Unexpected instruction at {RUNE_G15_HOOK_SITE:#x}: {patched[hook_off:hook_off + 4].hex()}"
        )

    out = bytearray(patched)
    out[cave_off:cave_off + len(cave)] = cave
    out[hook_off:hook_off + 4] = branch
    return bytes(out)


def inspect_rune_guaranteed_15(data: bytes | bytearray) -> bool:
    """Independently verify Feature 04.08 (``--rune-guaranteed-15``)."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    cave = build_rune_guaranteed_15_cave()
    cave_off = translate_vaddr(loads, RUNE_G15_CAVE_START, len(cave))
    hook_off = translate_vaddr(loads, RUNE_G15_HOOK_SITE, 4)
    return (
        raw[cave_off:cave_off + len(cave)] == cave
        and raw[hook_off:hook_off + 4] == _asm(f"bl {RUNE_G15_CAVE_START:#x}", RUNE_G15_HOOK_SITE)
    )


def apply_rune_reveal(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 04.06 (``--rune-reveal``, ``+12`` server profile) onto ``patched``."""
    from core.core_patches import REFERENCE_SO_SHA256

    if hashlib.sha256(reference).hexdigest() != REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    cave = build_rune_reveal_cave()
    branch = _asm(f"bl {RUNE_REVEAL_CAVE_START:#x}", RUNE_REVEAL_HOOK_SITE)

    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)
    cave_off = translate_vaddr(loads, RUNE_REVEAL_CAVE_START, RUNE_REVEAL_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, RUNE_REVEAL_CAVE_START, RUNE_REVEAL_CAVE_SIZE)
    hook_off = translate_vaddr(loads, RUNE_REVEAL_HOOK_SITE, 4)

    if patched[cave_off:cave_off + len(cave)] == cave and patched[hook_off:hook_off + 4] == branch:
        return bytes(patched)

    if (
        patched[cave_off:cave_off + RUNE_REVEAL_CAVE_SIZE]
        != reference[ref_cave_off:ref_cave_off + RUNE_REVEAL_CAVE_SIZE]
    ):
        raise ValueError(f"Rune reveal cave overlaps an existing patch at {RUNE_REVEAL_CAVE_START:#x}")
    if patched[hook_off:hook_off + 4] != RUNE_REVEAL_HOOK_STOCK:
        raise ValueError(
            f"Unexpected instruction at {RUNE_REVEAL_HOOK_SITE:#x}: {patched[hook_off:hook_off + 4].hex()}"
        )

    out = bytearray(patched)
    out[cave_off:cave_off + len(cave)] = cave
    out[hook_off:hook_off + 4] = branch
    return bytes(out)


def inspect_rune_reveal(data: bytes | bytearray) -> bool:
    """Independently verify Feature 04.06 (``--rune-reveal``)."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    cave = build_rune_reveal_cave()
    cave_off = translate_vaddr(loads, RUNE_REVEAL_CAVE_START, len(cave))
    hook_off = translate_vaddr(loads, RUNE_REVEAL_HOOK_SITE, 4)
    return (
        raw[cave_off:cave_off + len(cave)] == cave
        and raw[hook_off:hook_off + 4] == _asm(f"bl {RUNE_REVEAL_CAVE_START:#x}", RUNE_REVEAL_HOOK_SITE)
    )
