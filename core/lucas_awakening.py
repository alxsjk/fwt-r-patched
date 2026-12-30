"""Native server patch for Lucas Awakening (Feature 12.13).

Adds the Paper-type donor rebirth rule (0x130715 -> 0x130716, Blue Awakening
Stones 2228277 x160), binds Lucas's six-star _skill4 slot to 0x100716, and
registers the new skill in the server recognition/cost hooks. Chains cleanly
with Alex, Sione and Kitty Awakening in any combination.
"""

from __future__ import annotations

import hashlib
import struct

from core.alex_awakening_native import _BACKWALK_CAVE as ALEX_BACKWALK_CAVE
from core.alex_awakening_native import (
    _BACKWALK_STRIDE,
    _COST_FOUND,
    _COST_MISSING,
    _DONE,
    _ID_FOUND,
    _ID_NEXT,
    _MISS,
    BACKWALK_SPECS,
)
from core.alex_awakening_native import _CODE as ALEX_REBIRTH_CAVE
from core.alex_awakening_native import _COST_CAVE as ALEX_COST_CAVE
from core.alex_awakening_native import _ID_CAVE as ALEX_ID_CAVE
from core.arm64_asm import assemble as _asm
from core.arm64_asm import branch_target as _branch_target
from core.elf_mapping import read_load_segments, translate_vaddr
from core.kitty_awakening_native import (
    KITTY_BACKWALK_CAVE,
    KITTY_COST_CAVE,
    KITTY_ID_CAVE,
    KITTY_REBIRTH_CAVE,
)
from core.lucas_common import LUCAS_AWAKE_SKILL_ID, LUCAS_SIX
from core.sione_awakening_native import (
    SIONE_BACKWALK_CAVE,
    SIONE_COST_CAVE,
    SIONE_ID_CAVE,
    SIONE_REBIRTH_CAVE,
)

LUCAS_NATIVE_CAVE_START = 0xB2E630
LUCAS_REBIRTH_CAVE = 0xB2E630
LUCAS_BACKWALK_CAVE = 0xB2E730
LUCAS_ID_CAVE = 0xB2E7F0
LUCAS_COST_CAVE = 0xB2E820
LUCAS_CANDIDATE_COST = 0xB2E850
LUCAS_NATIVE_CAVE_END = 0xB2E880
LUCAS_NATIVE_CAVE_SIZE = LUCAS_NATIVE_CAVE_END - LUCAS_NATIVE_CAVE_START

LUCAS_SCRATCH_VADDR = 0xBE6C50
LUCAS_SCRATCH_SIZE = 96

LUCAS_SOURCE_STR = int.from_bytes(b"00130715", "little")
LUCAS_TARGET_STR = int.from_bytes(b"00130716", "little")
LUCAS_SOURCE_RODATA = 0x257B46
LUCAS_SIX_SKILL_ROW_VADDR = 0x6DCECC
LUCAS_SIX_SKILL_ROW_STOCK = struct.pack(
    "<6i", LUCAS_SIX, 1050386, 1050387, 1050388, 1050385, -1
)
LUCAS_REBIRTH_DONOR = 0xBA6DC0  # Paper-type grade-5 donor row (Alex donor)
LUCAS_CANDIDATE_COST_ROW = (
    LUCAS_AWAKE_SKILL_ID, 113, 227, 340, 453, 567, 680, 793, 907, 1020, -1
)

_REBIRTH_MISS_STOCK = bytes.fromhex("f4031faa")
_ID_HOOK_VADDR = 0x8C39D0
_ID_HOOK_STOCK = bytes.fromhex("20020054")
_COST_HOOK_VADDR = 0x800E00
_COST_HOOK_STOCK = bytes.fromhex("04000014")


def _constant(reg: str, value: int) -> str:
    lines = [f"movz {reg}, #{value & 0xffff}"]
    lines.extend(
        f"movk {reg}, #{(value >> shift) & 0xffff}, lsl #{shift}"
        for shift in (16, 32, 48)
    )
    return "\n".join(lines)


def _mov32(reg: str, value: int) -> str:
    lo = value & 0xFFFF
    hi = (value >> 16) & 0xFFFF
    lines = [f"movz {reg}, #{lo:#x}"]
    if hi:
        lines.append(f"movk {reg}, #{hi:#x}, lsl #16")
    return "\n".join(lines)


def _rebirth_stub(miss_target: int | None) -> bytes:
    miss_branch = (
        f"mov x20, xzr\nb {_DONE:#x}" if miss_target is None else f"b {miss_target:#x}"
    )
    source = f"""
        cmp x21, #8
        b.ne missing
        ldr x8, [x22]
        {_constant('x9', LUCAS_SOURCE_STR)}
        cmp x8, x9
        b.ne missing
        adrp x16, {LUCAS_SCRATCH_VADDR & ~0xfff:#x}
        add x16, x16, #{LUCAS_SCRATCH_VADDR & 0xfff}
    lock:
        ldaxr w8, [x16]
        cmp w8, #2
        b.eq ready
        cbnz w8, lock
        mov w9, #1
        stlxr w10, w9, [x16]
        cbnz w10, lock
        add x20, x16, #8
        add x8, x16, #64
        str x8, [x20]
        add x8, x16, #80
        str x8, [x20, #8]
        adrp x17, {LUCAS_REBIRTH_DONOR & ~0xfff:#x}
        add x17, x17, #{LUCAS_REBIRTH_DONOR & 0xfff}
        ldp x8, x9, [x17, #16]
        stp x8, x9, [x20, #16]
        ldp x8, x9, [x17, #32]
        stp x8, x9, [x20, #32]
        ldr x8, [x17, #48]
        str x8, [x20, #48]
        {_constant('x8', LUCAS_SOURCE_STR)}
        str x8, [x16, #64]
        strb wzr, [x16, #72]
        {_constant('x8', LUCAS_TARGET_STR)}
        str x8, [x16, #80]
        strb wzr, [x16, #88]
        mov w8, #2
        stlr w8, [x16]
    ready:
        add x20, x16, #8
        b {_DONE:#x}
    missing:
        {miss_branch}
    """
    code = _asm(source, LUCAS_REBIRTH_CAVE)
    if len(code) > (LUCAS_BACKWALK_CAVE - LUCAS_REBIRTH_CAVE):
        raise ValueError(f"Lucas rebirth stub too large: {len(code)}B")
    return code


def _backwalk_stub(idx: int, miss_target: int) -> bytes:
    _name, _site, _orig, len_reg, ptr_reg, inc_reg, loop_cont, hit_addr, _miss_addr = BACKWALK_SPECS[idx]
    addr = LUCAS_BACKWALK_CAVE + idx * _BACKWALK_STRIDE
    source = f"""
        adds {inc_reg}, {inc_reg}, #0x38
        b.eq check_lucas
        b {loop_cont:#x}
    check_lucas:
        cmp {len_reg}, #8
        b.ne miss
        ldr x8, [{ptr_reg}]
        {_constant('x9', LUCAS_TARGET_STR)}
        cmp x8, x9
        b.ne miss
        adrp x1, {LUCAS_SOURCE_RODATA & ~0xfff:#x}
        add x1, x1, #{LUCAS_SOURCE_RODATA & 0xfff}
        b {hit_addr:#x}
    miss:
        b {miss_target:#x}
    """
    code = _asm(source, addr)
    if len(code) > _BACKWALK_STRIDE:
        raise ValueError(f"Lucas backwalk stub {idx} too large: {len(code)}B")
    return (code + b"\x1f\x20\x03\xd5" * 16)[:_BACKWALK_STRIDE]


def _backwalk_cave(miss_targets: tuple[int, ...]) -> bytes:
    return b"".join(_backwalk_stub(idx, miss_targets[idx]) for idx in range(3))


def _id_stub(miss_target: int) -> bytes:
    source = f"""
        b.ne check_lucas_id
        b {_ID_FOUND:#x}
    check_lucas_id:
        {_mov32('w14', LUCAS_AWAKE_SKILL_ID)}
        cmp x19, x14
        b.ne not_lucas_id
        b {_ID_FOUND:#x}
    not_lucas_id:
        b {miss_target:#x}
    """
    code = _asm(source, LUCAS_ID_CAVE)
    if len(code) > (LUCAS_COST_CAVE - LUCAS_ID_CAVE):
        raise ValueError(f"Lucas ID stub too large: {len(code)}B")
    return code


def _cost_stub(miss_target: int) -> bytes:
    page = LUCAS_CANDIDATE_COST & ~0xFFF
    off = LUCAS_CANDIDATE_COST & 0xFFF
    source = f"""
        {_mov32('w9', LUCAS_AWAKE_SKILL_ID)}
        cmp x11, x9
        b.eq lucas_cost
        b {miss_target:#x}
    lucas_cost:
        adrp x9, {page:#x}
        add x9, x9, #{off}
        mov x8, x11
        b {_COST_FOUND:#x}
    """
    code = _asm(source, LUCAS_COST_CAVE)
    if len(code) > (LUCAS_CANDIDATE_COST - LUCAS_COST_CAVE):
        raise ValueError(f"Lucas cost stub too large: {len(code)}B")
    return code


def _cost_row() -> bytes:
    return struct.pack("<11i", *LUCAS_CANDIDATE_COST_ROW)


def _branch(word: bytes, va: int) -> int:
    return _branch_target(struct.unpack_from("<I", word, 0)[0], va)


def apply_lucas_awakening_native(reference: bytes, patched: bytes) -> bytes:
    """Apply Lucas Awakening 5★->6★ native server patches."""
    from core.core_patches import REFERENCE_SO_SHA256

    if hashlib.sha256(reference).hexdigest() != REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)
    cave_off = translate_vaddr(loads, LUCAS_NATIVE_CAVE_START, LUCAS_NATIVE_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, LUCAS_NATIVE_CAVE_START, LUCAS_NATIVE_CAVE_SIZE)
    if patched[cave_off:cave_off + LUCAS_NATIVE_CAVE_SIZE] != reference[ref_cave_off:ref_cave_off + LUCAS_NATIVE_CAVE_SIZE]:
        if inspect_lucas_awakening_native(patched):
            return bytes(patched)
        raise ValueError("Lucas native cave region overlaps an existing patch")

    row_off = translate_vaddr(loads, LUCAS_SIX_SKILL_ROW_VADDR, 24)
    if patched[row_off:row_off + 24] != LUCAS_SIX_SKILL_ROW_STOCK:
        raise ValueError("Unexpected six-star Lucas skill row")

    # Rebirth miss chain.
    miss_off = translate_vaddr(loads, _MISS, 4)
    cur_miss = bytes(patched[miss_off:miss_off + 4])
    if cur_miss == _REBIRTH_MISS_STOCK:
        rebirth_miss: int | None = None
    else:
        target = _branch(cur_miss, _MISS)
        valid = {ALEX_REBIRTH_CAVE, SIONE_REBIRTH_CAVE, KITTY_REBIRTH_CAVE}
        if target not in valid:
            raise ValueError(f"Unexpected rebirth miss instruction at {_MISS:#x}: {cur_miss.hex()}")
        rebirth_miss = target

    # Backwalk miss chains.
    known_backwalks = {
        ALEX_BACKWALK_CAVE,
        SIONE_BACKWALK_CAVE,
        KITTY_BACKWALK_CAVE,
    }
    backwalk_misses: list[int] = []
    for idx, (_name, site, orig_hex, *_rest) in enumerate(BACKWALK_SPECS):
        site_off = translate_vaddr(loads, site, 4)
        cur = bytes(patched[site_off:site_off + 4])
        if cur == bytes.fromhex(orig_hex):
            miss_target = BACKWALK_SPECS[idx][8]
        else:
            target = _branch(cur, site)
            upstream_base = next(
                (base for base in known_backwalks
                 if target == base + idx * _BACKWALK_STRIDE),
                None,
            )
            if upstream_base is None:
                raise ValueError(f"Unexpected backwalk instruction at {site:#x}: {cur.hex()}")
            miss_target = upstream_base + idx * _BACKWALK_STRIDE + 12
        backwalk_misses.append(miss_target)

    # Skill recognition and cost chains.
    id_off = translate_vaddr(loads, _ID_HOOK_VADDR, 4)
    cur_id = bytes(patched[id_off:id_off + 4])
    if cur_id == _ID_HOOK_STOCK:
        id_miss = _ID_NEXT
    else:
        target = _branch(cur_id, _ID_HOOK_VADDR)
        id_bases = {ALEX_ID_CAVE, SIONE_ID_CAVE, KITTY_ID_CAVE}
        if target not in id_bases:
            raise ValueError(f"Unexpected skill ID hook instruction at {_ID_HOOK_VADDR:#x}: {cur_id.hex()}")
        id_miss = target + 8

    cost_off = translate_vaddr(loads, _COST_HOOK_VADDR, 4)
    cur_cost = bytes(patched[cost_off:cost_off + 4])
    if cur_cost == _COST_HOOK_STOCK:
        cost_miss = _COST_MISSING
    else:
        target = _branch(cur_cost, _COST_HOOK_VADDR)
        cost_bases = {ALEX_COST_CAVE, SIONE_COST_CAVE, KITTY_COST_CAVE}
        if target not in cost_bases:
            raise ValueError(f"Unexpected skill cost hook instruction at {_COST_HOOK_VADDR:#x}: {cur_cost.hex()}")
        cost_miss = target

    result = bytearray(patched)
    struct.pack_into("<I", result, row_off + 20, LUCAS_AWAKE_SKILL_ID)

    blobs = (
        (LUCAS_REBIRTH_CAVE, _rebirth_stub(rebirth_miss)),
        (LUCAS_BACKWALK_CAVE, _backwalk_cave(tuple(backwalk_misses))),
        (LUCAS_ID_CAVE, _id_stub(id_miss)),
        (LUCAS_COST_CAVE, _cost_stub(cost_miss)),
        (LUCAS_CANDIDATE_COST, _cost_row()),
    )
    for vaddr, blob in blobs:
        off = translate_vaddr(loads, vaddr, len(blob))
        result[off:off + len(blob)] = blob

    result[miss_off:miss_off + 4] = _asm(f"b {LUCAS_REBIRTH_CAVE:#x}", _MISS)
    result[id_off:id_off + 4] = _asm(f"b {LUCAS_ID_CAVE:#x}", _ID_HOOK_VADDR)
    result[cost_off:cost_off + 4] = _asm(f"b {LUCAS_COST_CAVE:#x}", _COST_HOOK_VADDR)
    for idx, (_name, site, *_rest) in enumerate(BACKWALK_SPECS):
        bw_off = translate_vaddr(loads, site, 4)
        target = LUCAS_BACKWALK_CAVE + idx * _BACKWALK_STRIDE
        result[bw_off:bw_off + 4] = _asm(f"b {target:#x}", site)
    return bytes(result)


def inspect_lucas_awakening_native(data: bytes | bytearray) -> bool:
    """Independently verify Lucas Awakening native server patches."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    row_off = translate_vaddr(loads, LUCAS_SIX_SKILL_ROW_VADDR, 24)
    expected_row = bytearray(LUCAS_SIX_SKILL_ROW_STOCK)
    struct.pack_into("<I", expected_row, 20, LUCAS_AWAKE_SKILL_ID)
    if raw[row_off:row_off + 24] != bytes(expected_row):
        return False
    hooks = [
        (_MISS, _asm(f"b {LUCAS_REBIRTH_CAVE:#x}", _MISS)),
        (_ID_HOOK_VADDR, _asm(f"b {LUCAS_ID_CAVE:#x}", _ID_HOOK_VADDR)),
        (_COST_HOOK_VADDR, _asm(f"b {LUCAS_COST_CAVE:#x}", _COST_HOOK_VADDR)),
    ]
    for idx, (_name, site, *_rest) in enumerate(BACKWALK_SPECS):
        target = LUCAS_BACKWALK_CAVE + idx * _BACKWALK_STRIDE
        hooks.append((site, _asm(f"b {target:#x}", site)))
    for va, expected in hooks:
        off = translate_vaddr(loads, va, 4)
        if raw[off:off + 4] != expected:
            return False

    rebirth_off = translate_vaddr(loads, LUCAS_REBIRTH_CAVE, LUCAS_BACKWALK_CAVE - LUCAS_REBIRTH_CAVE)
    valid_rebirth = {
        _rebirth_stub(target)
        for target in (None, ALEX_REBIRTH_CAVE, SIONE_REBIRTH_CAVE, KITTY_REBIRTH_CAVE)
    }
    actual_rebirth = raw[rebirth_off:rebirth_off + LUCAS_BACKWALK_CAVE - LUCAS_REBIRTH_CAVE]
    if not any(actual_rebirth.startswith(stub) for stub in valid_rebirth):
        return False

    back_off = translate_vaddr(loads, LUCAS_BACKWALK_CAVE, 3 * _BACKWALK_STRIDE)
    valid_back = set()
    for base in (ALEX_BACKWALK_CAVE, SIONE_BACKWALK_CAVE, KITTY_BACKWALK_CAVE):
        valid_back.add(
            b"".join(
                _backwalk_stub(idx, base + idx * _BACKWALK_STRIDE + 12)
                for idx in range(3)
            )
        )
    valid_back.add(
        b"".join(_backwalk_stub(idx, BACKWALK_SPECS[idx][8]) for idx in range(3))
    )
    if raw[back_off:back_off + 3 * _BACKWALK_STRIDE] not in valid_back:
        return False

    id_off = translate_vaddr(loads, LUCAS_ID_CAVE, LUCAS_COST_CAVE - LUCAS_ID_CAVE)
    valid_ids = {
        _id_stub(target)
        for target in (
            _ID_NEXT,
            ALEX_ID_CAVE + 8,
            SIONE_ID_CAVE + 8,
            KITTY_ID_CAVE + 8,
        )
    }
    actual_id = raw[id_off:id_off + LUCAS_COST_CAVE - LUCAS_ID_CAVE]
    if not any(actual_id.startswith(stub) for stub in valid_ids):
        return False

    cost_off = translate_vaddr(loads, LUCAS_COST_CAVE, LUCAS_CANDIDATE_COST - LUCAS_COST_CAVE)
    valid_costs = {
        _cost_stub(target)
        for target in (_COST_MISSING, ALEX_COST_CAVE, SIONE_COST_CAVE, KITTY_COST_CAVE)
    }
    actual_cost = raw[cost_off:cost_off + LUCAS_CANDIDATE_COST - LUCAS_COST_CAVE]
    if not any(actual_cost.startswith(stub) for stub in valid_costs):
        return False
    row_off2 = translate_vaddr(loads, LUCAS_CANDIDATE_COST, 44)
    return raw[row_off2:row_off2 + 44] == _cost_row()
