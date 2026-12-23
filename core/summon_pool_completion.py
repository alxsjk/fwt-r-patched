"""Server summon-pool completion (Feature 03.23, issue #24).

The stock normal and bonus equipment-summon pools are fixed tables of 144 and
84 ``FwtSummonPoolRow`` records (40 bytes each: weight, category, rotation,
special flag and three equip-code pointers).  The pool's static vector is built
once from those tables, so this feature installs two small hooks immediately
after construction (one for the bonus pool, one for the normal pool) that append
the missing non-hero-exclusive sets and update the vector objects in place.

Scope (issue #26 cut-content rule, the issue #24 non-hero rule and the
all-shop availability rule):

* 7 x 4-star sets (category 3): 2501, 2504, 2505, 3508, 4503, 5503, 5504;
* 17 x 5-star sets (category 4): 1502, 1503, 1505, 1506, 1507, 2106, 2503,
  3118, 3501, 3503, 3801, 4009, 4108, 4502, 4504, 5107, 5502.

``1504`` Here Comes the Super Rookie! is sold in the Gemstone Shop and is
excluded from both the pools and the selection tickets.  The four icon-less
cut-content sets from the original #19 audit (1106, 2107, 3119 and 4801) and
every hero-exclusive set (``_setPreconditionid == 101``, including 3148) are
excluded.  Three non-hero ★6 sets that are missing from the rotation catalog
(5505 Oblivious Past, 5506 Progressive Present and 5507 Changing Future) are
also added: the rotation is a list of pairs, so 58 pairs becomes 60 with the
new pairs ``(5505, 5506)`` and ``(5507, 5505)``; every existing pair is
preserved and 5505 occupies one extra slot.  The 69 audited missing ★6 sets
are all hero-exclusive and stay out.

Both pools receive the same 24 new rows.  Their weights are apportioned at
patch time by preserving each category's current total weight (which already
reflects a summon-rate profile when 02.01/02.02 is selected); existing rows
are scaled proportionally and the new rows receive the average share.  A
profile re-run includes the appended rows, so the combined weights stay
idempotent and still sum to the requested 70/20/10 or 50/30/20 profile.

Code and static data live in two audited ``demangler-only`` cave ranges:
``0xB3C220..0xB3C638`` (code: pool stubs, append routine and the rotation
wrapper plus its 32-byte pair data) and ``0xB3D5E0..0xB3D9FC`` (24 x 16-byte
descriptors + two 24 x 4-byte weight arrays).  Descriptors store signed deltas
from the data cave to the existing equip-code strings in ``.rodata``; the
routine resolves them at runtime with ``ldrsw`` + the data-cave base, so no
new ELF relocations are required.  The rotation wrapper is installed by
replacing the ``fwt_six_star_rotation_pairs`` PLT stub first instruction
(``0xB46160``) with a branch to the wrapper, which calls the stock function,
then reallocates its 58-pair result to 60 pairs before returning.
"""
from __future__ import annotations

import struct
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

# ---------------------------------------------------------------------------
# Native cave layout and hook sites (reference libfwt_local_server.so 0.682)
# ---------------------------------------------------------------------------
CODE_CAVE_START = 0xB3C220
CODE_CAVE_END = 0xB3C638
BONUS_STUB_VADDR = CODE_CAVE_START
NORMAL_STUB_VADDR = CODE_CAVE_START + 0x80
EXTEND_VADDR = CODE_CAVE_START + 0x100

DATA_CAVE_START = 0xB3D5E0
DATA_CAVE_END = 0xB3D9FC

BONUS_VECTOR_VADDR = 0xBE30D0
NORMAL_VECTOR_VADDR = 0xBE30F0
BONUS_HOOK_SITE = 0x9A6A28
NORMAL_HOOK_SITE = 0x9A6FFC
BONUS_HOOK_ORIGINAL = bytes.fromhex("77010014")  # b 0x9A7004
NORMAL_HOOK_ORIGINAL = bytes.fromhex("b81100d0")  # adrp x24, #0xBDC000
BONUS_RESUME = 0x9A7004
NORMAL_RESUME = 0x9A7000
ROTATION_PLT_STUB = 0xB46160
ROTATION_PLT_ORIGINAL = bytes.fromhex("b00400f0")  # adrp x16, #0xBE3000
ROTATION_FUNCTION = 0xA82678
ROTATION_WRAPPER_VADDR = 0xB3C3E4
ROTATION_PAIR_DATA_VADDR = 0xB3C5C0
ROTATION_NEW_PAIRS: tuple[tuple[int, int], ...] = ((5505, 5506), (5507, 5505))
ROTATION_PAIR_DATA = struct.pack(
    "<4q", *(group for pair in ROTATION_NEW_PAIRS for group in pair)
)
OPERATOR_NEW = 0xB45F10
MEMCPY = 0xB45F30
OPERATOR_DELETE = 0xB45EE0


@dataclass(frozen=True)
class SummonPoolSet:
    """One set group appended to both summon pools."""

    group_id: int
    category: int
    codes: tuple[str, str, str]
    code_vaddrs: tuple[int, int, int]


SUMMON_POOL_SETS: tuple[SummonPoolSet, ...] = (
    SummonPoolSet(2501, 3, ("01012380", "02062380", "03092380"), (0x32934D, 0x492DD7, 0x1D4A15)),
    SummonPoolSet(2504, 3, ("01032317", "02042320", "03072321"), (0x2753CD, 0x5C0F6B, 0x51E204)),
    SummonPoolSet(2505, 3, ("01022387", "02052384", "03072385"), (0x3EA3DA, 0x182CBF, 0x5C112D)),
    SummonPoolSet(3508, 3, ("01033318", "02043321", "03083319"), (0x371AB1, 0x4CE1F3, 0x37ACDD)),
    SummonPoolSet(4503, 3, ("01024382", "02054381", "03084383"), (0x430BBE, 0x565259, 0x3CBDA7)),
    SummonPoolSet(5503, 3, ("01035325", "02045329", "03095325"), (0x275430, 0x5C0FF2, 0x2758D4)),
    SummonPoolSet(5504, 3, ("01025388", "02045391", "03075386"), (0x3CB92E, 0x2C8961, 0x462EEF)),
    SummonPoolSet(1502, 4, ("01021418", "02051414", "03091415"), (0x371A0F, 0x51E0ED, 0x2483EC)),
    SummonPoolSet(1503, 4, ("01021480", "02061480", "03081480"), (0x480580, 0x4CE349, 0x2C8B98)),
    SummonPoolSet(1505, 4, ("01031485", "02041488", "03091484"), (0x20F061, 0x2E634E, 0x29A0B7)),
    SummonPoolSet(1506, 4, ("01031487", "02041485", "03071487"), (0x3EA48E, 0x4ACB9A, 0x4F2ED0)),
    SummonPoolSet(1507, 4, ("01031416", "02041430", "03071426"), (0x4F2C31, 0x248047, 0x1D47F9)),
    SummonPoolSet(2106, 4, ("01012426", "02042434", "03092429"), (0x462AD2, 0x4ACAF8, 0x40BA48)),
    SummonPoolSet(2503, 4, ("01022418", "02062417", "03092414"), (0x20EF6E, 0x5652AA, 0x2483FE)),
    SummonPoolSet(3118, 4, ("01023429", "02063423", "03093437"), (0x371A3C, 0x27565E, 0x43103E)),
    SummonPoolSet(3501, 4, ("01023480", "02053480", "03073480"), (0x3A94B1, 0x182CC8, 0x3EA78C)),
    SummonPoolSet(3503, 4, ("01023417", "02063418", "03073415"), (0x462B86, 0x3A9779, 0x4F2EA3)),
    SummonPoolSet(3801, 4, ("01033480", "02043481", "03083482"), (0x2E6276, 0x462D87, 0x2FD752)),
    SummonPoolSet(4009, 4, ("01024414", "02054411", "03094413"), (0x329143, 0x248179, 0x2C8C1F)),
    SummonPoolSet(4108, 4, ("01034423", "02044433", "03074429"), (0x3EA46A, 0x40B6DF, 0x598309)),
    SummonPoolSet(4502, 4, ("01034415", "02054415", "03074420"), (0x480610, 0x5C1028, 0x492E79)),
    SummonPoolSet(4504, 4, ("01024483", "02044485", "03084484"), (0x371A8D, 0x3A968F, 0x37AD49)),
    SummonPoolSet(5107, 4, ("01025423", "02045432", "03085418"), (0x3A949F, 0x299E05, 0x248392)),
    SummonPoolSet(5502, 4, ("01025419", "02045418", "03075416"), (0x299BFF, 0x4F2D4D, 0x299F85)),
)

NEW_ROW_COUNT = len(SUMMON_POOL_SETS)
DESCRIPTOR_SIZE = 16
WEIGHTS_PER_POOL = NEW_ROW_COUNT * 4
BONUS_WEIGHTS_OFFSET = NEW_ROW_COUNT * DESCRIPTOR_SIZE
NORMAL_WEIGHTS_OFFSET = BONUS_WEIGHTS_OFFSET + WEIGHTS_PER_POOL
BONUS_WEIGHTS_VADDR = DATA_CAVE_START + BONUS_WEIGHTS_OFFSET
NORMAL_WEIGHTS_VADDR = DATA_CAVE_START + NORMAL_WEIGHTS_OFFSET
DATA_BYTES_USED = NORMAL_WEIGHTS_OFFSET + WEIGHTS_PER_POOL
CATEGORY_COUNTS = Counter(item.category for item in SUMMON_POOL_SETS)


def _branch(site: int, target: int, *, link: bool = False) -> bytes:
    offset = target - site
    if offset % 4 or not -(1 << 27) <= offset < (1 << 27):
        raise ValueError(f"Branch 0x{site:x} -> 0x{target:x} is out of range or unaligned")
    word = (0x94000000 if link else 0x14000000) | ((offset >> 2) & 0x03FFFFFF)
    return struct.pack("<I", word)


def _asm(source: str, address: int) -> bytes:
    enc, count = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(source, addr=address)
    if not count or enc is None:
        raise RuntimeError(f"Keystone failed to assemble summon_pool_completion at 0x{address:x}")
    return bytes(enc)


def _reg_addr(register: str, target: int) -> str:
    return (
        f"adrp {register}, {target & ~0xFFF:#x}\n"
        f"        add {register}, {register}, #{target & 0xFFF:#x}"
    )


def _save_restore(body: str) -> str:
    return f"""
        sub sp, sp, #0x60
        stp x19, x20, [sp, #0]
        stp x21, x22, [sp, #0x10]
        stp x23, x24, [sp, #0x20]
        stp x25, x26, [sp, #0x30]
        stp x27, x28, [sp, #0x40]
        str x29, [sp, #0x50]
        str x30, [sp, #0x58]
        {body}
        ldr x30, [sp, #0x58]
        ldr x29, [sp, #0x50]
        ldp x27, x28, [sp, #0x40]
        ldp x25, x26, [sp, #0x30]
        ldp x23, x24, [sp, #0x20]
        ldp x21, x22, [sp, #0x10]
        ldp x19, x20, [sp, #0]
        add sp, sp, #0x60
    """


@lru_cache(maxsize=1)
def build_code_fragments(include_rotation: bool = True) -> tuple[tuple[int, bytes], ...]:
    """Returns the assembled code/data fragments as ``(vaddr, bytes)``."""
    bonus_stub = _asm(
        f"""
    bonus_stub:
        {_save_restore(
            f"{_reg_addr('x0', BONUS_VECTOR_VADDR)}\n"
            f"        {_reg_addr('x1', BONUS_WEIGHTS_VADDR)}\n"
            f"        mov w2, #{NEW_ROW_COUNT}\n"
            f"        bl {EXTEND_VADDR:#x}"
        )}
        b {BONUS_RESUME:#x}
        """,
        BONUS_STUB_VADDR,
    )
    normal_stub = _asm(
        f"""
    normal_stub:
        {_save_restore(
            f"{_reg_addr('x0', NORMAL_VECTOR_VADDR)}\n"
            f"        {_reg_addr('x1', NORMAL_WEIGHTS_VADDR)}\n"
            f"        mov w2, #{NEW_ROW_COUNT}\n"
            f"        bl {EXTEND_VADDR:#x}"
        )}
        adrp x24, #0xbdc000
        b {NORMAL_RESUME:#x}
        """,
        NORMAL_STUB_VADDR,
    )
    extend_pool = _asm(
        f"""
    extend_pool:
        stp x29, x30, [sp, #-0x20]!
        mov x19, x0
        mov x20, x1
        mov w21, w2
        ldr x22, [x19]
        ldr x23, [x19, #8]
        sub x24, x23, x22
        lsl x3, x21, #5
        add x3, x3, x21, lsl #3
        add x25, x24, x3
        mov x0, x25
        bl {OPERATOR_NEW:#x}
        mov x26, x0
        mov x0, x26
        mov x1, x22
        mov x2, x24
        bl {MEMCPY:#x}
        mov x0, x22
        bl {OPERATOR_DELETE:#x}
        add x27, x26, x24
        {_reg_addr('x28', DATA_CAVE_START)}
        {_reg_addr('x29', DATA_CAVE_START)}
    fill_loop:
        ldr w3, [x20], #4
        str w3, [x27, #0]
        ldrsw x4, [x28, #0]
        add x4, x4, x29
        str x4, [x27, #16]
        ldrsw x4, [x28, #4]
        add x4, x4, x29
        str x4, [x27, #24]
        ldrsw x4, [x28, #8]
        add x4, x4, x29
        str x4, [x27, #32]
        ldr w4, [x28, #12]
        str w4, [x27, #4]
        mov w4, #-1
        str w4, [x27, #8]
        str wzr, [x27, #12]
        add x27, x27, #40
        add x28, x28, #16
        subs w21, w21, #1
        b.ne fill_loop
        str x26, [x19]
        str x27, [x19, #8]
        str x27, [x19, #16]
        ldp x29, x30, [sp], #0x20
        ret
        """,
        EXTEND_VADDR,
    )
    if len(bonus_stub) > NORMAL_STUB_VADDR - BONUS_STUB_VADDR:
        raise RuntimeError("summon_pool_completion bonus stub overlaps normal stub")
    if len(normal_stub) > EXTEND_VADDR - NORMAL_STUB_VADDR:
        raise RuntimeError("summon_pool_completion normal stub overlaps extend routine")
    if EXTEND_VADDR + len(extend_pool) > CODE_CAVE_END:
        raise RuntimeError("summon_pool_completion code cave overflow")
    rotation_code = _asm(
        f"""
    rotation_wrapper:
        {_save_restore(
            f'''mov x19, x8
        bl {ROTATION_FUNCTION:#x}
        ldr x20, [x19]
        ldr x21, [x19, #8]
        sub x22, x21, x20
        add x23, x22, #32
        mov x0, x23
        bl {OPERATOR_NEW:#x}
        mov x24, x0
        mov x0, x24
        mov x1, x20
        mov x2, x22
        bl {MEMCPY:#x}
        mov x0, x20
        bl {OPERATOR_DELETE:#x}
        add x25, x24, x22
        {_reg_addr('x26', ROTATION_PAIR_DATA_VADDR)}
        ldp x27, x28, [x26]
        stp x27, x28, [x25]
        ldp x27, x28, [x26, #16]
        stp x27, x28, [x25, #16]
        add x25, x25, #32
        str x24, [x19]
        str x25, [x19, #8]
        str x25, [x19, #16]'''
        )}
        ret
        """,
        ROTATION_WRAPPER_VADDR,
    )
    rotation_end = ROTATION_WRAPPER_VADDR + len(rotation_code)
    if rotation_end > ROTATION_PAIR_DATA_VADDR:
        raise RuntimeError("summon_pool_completion rotation wrapper overlaps its pair data")
    rotation_blob = rotation_code + bytes(ROTATION_PAIR_DATA_VADDR - rotation_end)
    rotation_blob += ROTATION_PAIR_DATA
    if ROTATION_PAIR_DATA_VADDR + len(ROTATION_PAIR_DATA) > CODE_CAVE_END:
        raise RuntimeError("summon_pool_completion rotation data exceeds the code cave")
    fragments = (
        (BONUS_STUB_VADDR, bonus_stub),
        (NORMAL_STUB_VADDR, normal_stub),
        (EXTEND_VADDR, extend_pool),
    )
    if not include_rotation:
        return fragments
    return fragments + ((ROTATION_WRAPPER_VADDR, rotation_blob),)


def build_descriptor_bytes() -> bytes:
    """Returns the fixed 24 x 16-byte descriptor table."""
    table = bytearray()
    for item in SUMMON_POOL_SETS:
        deltas = [vaddr - DATA_CAVE_START for vaddr in item.code_vaddrs]
        table += struct.pack("<iiiI", deltas[0], deltas[1], deltas[2], item.category)
    return bytes(table)


DESCRIPTOR_DATA = build_descriptor_bytes()


def _hook_bytes(seg_offset: Callable[[int], int], buf: bytes | bytearray) -> bytes:
    offset = seg_offset(BONUS_HOOK_SITE)
    return bytes(buf[offset:offset + 4])


def _expected_hooks(include_rotation: bool = True) -> tuple[bytes, bytes, bytes]:
    """Returns the three hook branches; the rotation branch is empty when off."""
    return (
        _branch(BONUS_HOOK_SITE, BONUS_STUB_VADDR),
        _branch(NORMAL_HOOK_SITE, NORMAL_STUB_VADDR),
        _branch(ROTATION_PLT_STUB, ROTATION_WRAPPER_VADDR) if include_rotation else b"",
    )


def summon_pool_completion_active(
    buf: bytes | bytearray,
    include_rotation: bool = True,
) -> bool:
    """Returns True when the pool hooks (and the rotation hook, when on) are installed."""
    from core.core_patches import seg_offset

    bonus_expected, normal_expected, rotation_expected = _expected_hooks(include_rotation)
    bonus_off = seg_offset(BONUS_HOOK_SITE)
    normal_off = seg_offset(NORMAL_HOOK_SITE)
    rotation_off = seg_offset(ROTATION_PLT_STUB)
    pools_installed = (
        bytes(buf[bonus_off:bonus_off + 4]) == bonus_expected
        and bytes(buf[normal_off:normal_off + 4]) == normal_expected
    )
    if not rotation_expected:
        return pools_installed
    return pools_installed and bytes(buf[rotation_off:rotation_off + 4]) == rotation_expected


def summon_pool_completion_extra_weights(
    buf: bytes | bytearray,
) -> dict[str, dict[int, list[tuple[int, int]]]] | None:
    """Returns ``pool -> category -> [(offset, weight), ...]`` for appended rows.

    The offsets are canonical file offsets in ``buf``.  Returns ``None`` when
    the pool-completion hooks are not installed.
    """
    from core.core_patches import seg_offset

    if not summon_pool_completion_active(buf, include_rotation=False):
        return None
    result: dict[str, dict[int, list[tuple[int, int]]]] = {
        "bonus": {3: [], 4: []},
        "normal": {3: [], 4: []},
    }
    for pool_name, weights_vaddr in (
        ("bonus", BONUS_WEIGHTS_VADDR),
        ("normal", NORMAL_WEIGHTS_VADDR),
    ):
        for index, item in enumerate(SUMMON_POOL_SETS):
            offset = seg_offset(weights_vaddr + index * 4)
            weight = struct.unpack_from("<i", buf, offset)[0]
            if weight <= 0:
                raise ValueError(
                    f"summon_pool_completion {pool_name} row {item.group_id} "
                    f"has invalid appended weight {weight}"
                )
            result[pool_name][item.category].append((offset, weight))
    return result


def _apportion(weights: list[int], total: int) -> list[int]:
    """Largest-remainder apportionment, deterministic by list order."""
    source_total = sum(weights)
    if source_total <= 0:
        raise ValueError("Cannot apportion non-positive summon pool weights")
    parts = [(total * weight // source_total, total * weight % source_total) for weight in weights]
    remaining = total - sum(value for value, _ in parts)
    winners = {
        index
        for index, _ in sorted(
            enumerate(parts), key=lambda item: (-item[1][1], item[0])
        )[:remaining]
    }
    return [value + (1 if index in winners else 0) for index, (value, _) in enumerate(parts)]


def apply_summon_pool_completion(buf: bytearray, include_rotation: bool = True) -> int:
    """Appends the non-hero set rows to both summon pools; returns hook count.

    ``include_rotation=False`` leaves the six-star rotation catalogue untouched
    (the ToD-exclusive pairs are an opt-in feature, 03.24).
    """
    from core.core_patches import SUMMON_POOLS, seg_offset

    bonus_expected, normal_expected, rotation_expected = _expected_hooks(include_rotation)
    bonus_off = seg_offset(BONUS_HOOK_SITE)
    normal_off = seg_offset(NORMAL_HOOK_SITE)
    rotation_off = seg_offset(ROTATION_PLT_STUB)
    bonus_current = bytes(buf[bonus_off:bonus_off + 4])
    normal_current = bytes(buf[normal_off:normal_off + 4])
    rotation_current = bytes(buf[rotation_off:rotation_off + 4])
    pools_installed = (
        bonus_current == bonus_expected and normal_current == normal_expected
    )
    rotation_installed = (
        not rotation_expected or rotation_current == rotation_expected
    )
    if pools_installed and rotation_installed:
        return 0
    if bonus_current != BONUS_HOOK_ORIGINAL:
        raise ValueError(f"Unexpected bonus summon-pool hook bytes: {bonus_current.hex()}")
    if normal_current != NORMAL_HOOK_ORIGINAL:
        raise ValueError(f"Unexpected normal summon-pool hook bytes: {normal_current.hex()}")
    if rotation_expected and rotation_current != ROTATION_PLT_ORIGINAL:
        raise ValueError(f"Unexpected rotation PLT hook bytes: {rotation_current.hex()}")

    pool_weights: dict[str, list[int]] = {}
    for pool_name, start, count, expected in SUMMON_POOLS:
        rows: list[tuple[int, int, int]] = []
        for index in range(count):
            offset = start + index * 40
            weight, category, rotation = struct.unpack_from("<iii", buf, offset)
            special = buf[offset + 12]
            if category not in expected or weight < 0 or rotation not in (-1, 0, 1):
                raise ValueError(f"Invalid {pool_name} summon pool row {index}")
            if special != (1 if category == 5 else 0):
                raise ValueError(f"Invalid {pool_name} summon pool special flag at row {index}")
            rows.append((offset, weight, category))
        if Counter(category for _, _, category in rows) != expected:
            raise ValueError(f"Unexpected {pool_name} pool category distribution")
        new_weights = [0] * NEW_ROW_COUNT
        for category in sorted(CATEGORY_COUNTS):
            old_entries = [(offset, weight) for offset, weight, cat in rows if cat == category]
            new_indices = [
                index for index, item in enumerate(SUMMON_POOL_SETS) if item.category == category
            ]
            old_weights = [weight for _, weight in old_entries]
            base = max(1, sum(old_weights) // len(old_weights))
            combined = old_weights + [base] * len(new_indices)
            allocated = _apportion(combined, sum(old_weights))
            for (offset, _), new_weight in zip(
                old_entries, allocated[:len(old_weights)], strict=True
            ):
                struct.pack_into("<i", buf, offset, new_weight)
            for index, new_weight in zip(
                new_indices, allocated[len(old_weights):], strict=True
            ):
                new_weights[index] = new_weight
        pool_weights[pool_name] = new_weights

    data = bytearray(DATA_BYTES_USED)
    data[:len(DESCRIPTOR_DATA)] = DESCRIPTOR_DATA
    for index, weight in enumerate(pool_weights["bonus"]):
        if weight <= 0:
            raise ValueError("bonus pool completion weight must be positive")
        struct.pack_into("<i", data, BONUS_WEIGHTS_OFFSET + index * 4, weight)
    for index, weight in enumerate(pool_weights["normal"]):
        if weight <= 0:
            raise ValueError("normal pool completion weight must be positive")
        struct.pack_into("<i", data, NORMAL_WEIGHTS_OFFSET + index * 4, weight)
    data_offset = seg_offset(DATA_CAVE_START)
    buf[data_offset:data_offset + len(data)] = data
    for vaddr, fragment in build_code_fragments(include_rotation):
        offset = seg_offset(vaddr)
        buf[offset:offset + len(fragment)] = fragment
    buf[bonus_off:bonus_off + 4] = bonus_expected
    buf[normal_off:normal_off + 4] = normal_expected
    if rotation_expected:
        buf[rotation_off:rotation_off + 4] = rotation_expected
        return 3
    return 2


def inspect_summon_pool_completion(
    buf: bytes | bytearray,
    include_rotation: bool = True,
) -> tuple[bool, str]:
    """Independently validates the pool-completion hooks, cave and weights."""
    from core.core_patches import seg_offset

    bonus_expected, normal_expected, rotation_expected = _expected_hooks(include_rotation)
    bonus_off = seg_offset(BONUS_HOOK_SITE)
    normal_off = seg_offset(NORMAL_HOOK_SITE)
    rotation_off = seg_offset(ROTATION_PLT_STUB)
    if bytes(buf[bonus_off:bonus_off + 4]) != bonus_expected:
        return False, "bonus pool append hook not installed"
    if bytes(buf[normal_off:normal_off + 4]) != normal_expected:
        return False, "normal pool append hook not installed"
    if rotation_expected and bytes(buf[rotation_off:rotation_off + 4]) != rotation_expected:
        return False, "six-star rotation hook not installed"
    for vaddr, fragment in build_code_fragments(include_rotation):
        offset = seg_offset(vaddr)
        if bytes(buf[offset:offset + len(fragment)]) != fragment:
            return False, f"summon-pool cave code mismatch at 0x{vaddr:x}"
    data_off = seg_offset(DATA_CAVE_START)
    if bytes(buf[data_off:data_off + len(DESCRIPTOR_DATA)]) != DESCRIPTOR_DATA:
        return False, "summon-pool descriptor table mismatch"
    try:
        extras = summon_pool_completion_extra_weights(buf)
    except ValueError as exc:
        return False, str(exc)
    if extras is None:
        return False, "summon-pool completion hooks missing"
    total_rows = sum(len(entries) for group in extras.values() for entries in group.values())
    if total_rows != NEW_ROW_COUNT * 2:
        return False, f"expected {NEW_ROW_COUNT * 2} appended rows, found {total_rows}"
    rotation_text = (
        f" and {len(ROTATION_NEW_PAIRS)} new rotation pairs (58 -> 60)"
        if rotation_expected
        else " (rotation catalogue untouched)"
    )
    hooks = "3 hooks" if rotation_expected else "2 hooks"
    return True, (
        f"{hooks} verified: {NEW_ROW_COUNT} non-hero set groups appended to "
        f"normal and bonus pools (7 x 4-star, 17 x 5-star)"
        f"{rotation_text}"
    )
