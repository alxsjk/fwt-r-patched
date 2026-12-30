"""Native ELF construction for Sione Awakening (Feature 12.04: --sione-awakening).

Enables Sione's 5-star -> 6-star evolution (0x120305 -> 0x120306) on the local
server, binds her 6-star _skill4 slot to 0x100307 ("Your worst nightmare"),
wires reverse-identity backwalk stubs, and installs the post-Covault
SkillContainer.get_animationType / HandleInputState.CastingAction hooks so
Sione's Awakening skill plays her Skill 3 animation clip.

Composes cleanly with Alex Awakening (12.01) when both are enabled.
"""

from __future__ import annotations

import hashlib
import io
import struct

from core.alex_awakening_client import (
    IL2CPP_BASE_CACHE,
    ORIG_LATE_LOG_FN,
    PATCH_IL2CPP_HELPER,
    RELEASE_LATE_HOOK_EXPECTED,
    RELEASE_LATE_HOOK_SITE,
    RVA_CASTING_ACTION_ATTACK_STATE,
    RVA_CASTING_ACTION_AWAKE_STATE,
    RVA_CASTING_ACTION_HOOK,
    RVA_CASTING_ACTION_NULL_ERR,
    RVA_SKILL_CONTAINER_GET_ANIM_CONT,
    RVA_SKILL_CONTAINER_GET_ANIM_HOOK,
    RVA_SKILL_IS_AWAKENING_SKILL,
)
from core.alex_awakening_native import (
    _BACKWALK_CAVE as ALEX_BACKWALK_CAVE,
)
from core.alex_awakening_native import (
    _BACKWALK_STRIDE as ALEX_BACKWALK_STRIDE,
)
from core.alex_awakening_native import (
    _CODE as ALEX_REBIRTH_CAVE,
)
from core.alex_awakening_native import (
    _COST_CAVE as ALEX_COST_CAVE,
)
from core.alex_awakening_native import (
    _COST_FOUND,
    _COST_MISSING,
    _DONE,
    _ID_FOUND,
    _ID_NEXT,
    _MISS,
    BACKWALK_SPECS,
)
from core.alex_awakening_native import (
    _ID_CAVE as ALEX_ID_CAVE,
)
from core.arm64_asm import assemble as _asm
from core.elf_mapping import read_load_segments, translate_vaddr

# Scissors-type (creatureType == 2) grade-5 donor row in kFwtRebirthRules (Green Awakening Stones: 2228261 x 100)
_SIONE_DONOR = 0xBA0920

SIONE_AWAKE_SKILL_ID = 0x100307
ALEX_AWAKE_SKILL_ID = 0x100185

# Dead-code cave inside parseEncoding (0xB292E8..0xB29D74, 2700 B total)
SIONE_NATIVE_CAVE_START = 0xB292E8
SIONE_REBIRTH_CAVE = 0xB292E8         # 216 B reserved (0xB292E8..0xB293C0)
SIONE_BACKWALK_CAVE = 0xB293C0        # 3 * 64 B = 192 B (0xB293C0..0xB29480)
SIONE_ID_CAVE = 0xB29480              # 48 B (0xB29480..0xB294B0)
SIONE_COST_CAVE = 0xB294B0            # 48 B (0xB294B0..0xB294E0)
SIONE_CANDIDATE_COST = 0xB294E0       # 44 B (0xB294E0..0xB2950C)
SIONE_CLIENT_CAVE = 0xB29510          # ~496 B (0xB29510..0xB29700)
SIONE_NATIVE_CAVE_END = 0xB29800
SIONE_NATIVE_CAVE_SIZE = SIONE_NATIVE_CAVE_END - SIONE_NATIVE_CAVE_START  # 1048 B

# Writable scratch RAM at tail of last PT_LOAD (after guild_raid_skill_turn_gate 0xBE62C8..0xBE62D8)
SIONE_SCRATCH_VADDR = 0xBE62D8
SIONE_SCRATCH_SIZE = 96               # 0xBE62D8..0xBE6338

SIONE_SOURCE_STR = int.from_bytes(b"00120305", "little")
SIONE_TARGET_STR = int.from_bytes(b"00120306", "little")
SIONE_SOURCE_RODATA = 0x27FC04
SIONE_SIX_SKILL_ROW_VADDR = 0x6DB63C
SIONE_SIX_SKILL_ROW_STOCK = bytes.fromhex("0603120002031000030310000403100001031000ffffffff")

CANDIDATE_COST_ROW: tuple[int, ...] = (
    SIONE_AWAKE_SKILL_ID, 113, 227, 340, 453, 567, 680, 793, 907, 1020, -1
)

# Stock instructions at the 6 server hook sites
_REBIRTH_MISS_STOCK = bytes.fromhex("f4031faa")
_ID_HOOK_VADDR = 0x8C39D0
_ID_HOOK_STOCK = bytes.fromhex("20020054")
_COST_HOOK_VADDR = 0x800E00
_COST_HOOK_STOCK = bytes.fromhex("04000014")

# Alex's client hook offsets inside 0xB2EA8C (for live expected-bytes validation when chaining)
_ALEX_CLIENT_CAVE_START = 0xB2EA8C
_ALEX_ANIM_HOOK_WORDS = (0x97ED3170, 0x36000060, 0x321C03E0, 0x14000018)
_ALEX_CASTING_HOOK_WORDS = (0x940BA5E9, 0xF9400A76, 0xB40018B6, 0x36000C80)


def _constant(reg: str, value: int) -> str:
    instructions = [f"movz {reg}, #{value & 0xffff}"]
    instructions.extend(
        f"movk {reg}, #{(value >> shift) & 0xffff}, lsl #{shift}"
        for shift in (16, 32, 48)
    )
    return "\n".join(instructions)


def _mov32(reg: str, value: int) -> str:
    lo = value & 0xFFFF
    hi = (value >> 16) & 0xFFFF
    lines = [f"movz {reg}, #{lo:#x}"]
    if hi:
        lines.append(f"movk {reg}, #{hi:#x}, lsl #16")
    return "\n".join(lines)


def _load_il2cpp_base(reg: str) -> str:
    page = IL2CPP_BASE_CACHE & ~0xFFF
    off = IL2CPP_BASE_CACHE & 0xFFF
    return f"adrp {reg}, {page:#x}\nldr {reg}, [{reg}, #{off:#x}]"


def _add_rva(dst: str, base_reg: str, rva: int) -> str:
    lo = rva & 0xFFF
    hi = (rva >> 12) & 0xFFF
    top = (rva >> 24) & 0xFF
    if top == 0:
        parts = []
        if hi:
            parts.append(f"add {dst}, {base_reg}, #{hi:#x}, lsl #12")
            base_reg = dst
        if lo or not parts:
            parts.append(f"add {dst}, {base_reg}, #{lo:#x}")
        return "\n".join(parts)
    return "\n".join((_mov32("w17", rva), f"add {dst}, {base_reg}, w17, uxtw"))


def _make_rebirth_stub(*, chain_alex: bool) -> bytes:
    miss_branch = (
        f"b {ALEX_REBIRTH_CAVE:#x}"
        if chain_alex
        else f"mov x20, xzr\nb {_DONE:#x}"
    )
    source = f"""
        cmp x21, #8
        b.ne missing
        ldr x8, [x22]
        {_constant('x9', SIONE_SOURCE_STR)}
        cmp x8, x9
        b.ne missing
        adrp x16, {SIONE_SCRATCH_VADDR & ~0xfff:#x}
        add x16, x16, #{SIONE_SCRATCH_VADDR & 0xfff}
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
        adrp x17, {_SIONE_DONOR & ~0xfff:#x}
        add x17, x17, #{_SIONE_DONOR & 0xfff}
        ldp x8, x9, [x17, #16]
        stp x8, x9, [x20, #16]
        ldp x8, x9, [x17, #32]
        stp x8, x9, [x20, #32]
        ldr x8, [x17, #48]
        str x8, [x20, #48]
        {_constant('x8', SIONE_SOURCE_STR)}
        str x8, [x16, #64]
        strb wzr, [x16, #72]
        {_constant('x8', SIONE_TARGET_STR)}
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
    code = _asm(source, SIONE_REBIRTH_CAVE)
    if len(code) > (SIONE_BACKWALK_CAVE - SIONE_REBIRTH_CAVE):
        raise ValueError(f"Sione rebirth stub too large: {len(code)}B")
    return code


def _make_backwalk_stubs(*, chain_alex: bool) -> bytes:
    chunks = bytearray()
    for idx, (_name, _site, _orig, len_reg, ptr_reg, inc_reg,
              loop_cont, hit_addr, miss_addr) in enumerate(BACKWALK_SPECS):
        addr = SIONE_BACKWALK_CAVE + idx * ALEX_BACKWALK_STRIDE
        # Alex's backwalk stub starts with `adds` (4B), `b.eq check_alex` (4B), `b loop_cont` (4B)
        # so `check_alex` is at `ALEX_BACKWALK_CAVE + idx * 64 + 12`.
        miss_target = (
            ALEX_BACKWALK_CAVE + idx * ALEX_BACKWALK_STRIDE + 12
            if chain_alex
            else miss_addr
        )
        source = f"""
            adds {inc_reg}, {inc_reg}, #0x38
            b.eq check_sione
            b {loop_cont:#x}
        check_sione:
            cmp {len_reg}, #8
            b.ne miss
            ldr x8, [{ptr_reg}]
            {_constant('x9', SIONE_TARGET_STR)}
            cmp x8, x9
            b.ne miss
            adrp x1, {SIONE_SOURCE_RODATA & ~0xfff:#x}
            add x1, x1, #{SIONE_SOURCE_RODATA & 0xfff}
            b {hit_addr:#x}
        miss:
            b {miss_target:#x}
        """
        code = _asm(source, addr)
        if len(code) > ALEX_BACKWALK_STRIDE:
            raise ValueError(f"Sione backwalk stub {idx} too large: {len(code)}B")
        chunks.extend((code + b"\x1f\x20\x03\xd5" * 16)[:ALEX_BACKWALK_STRIDE])
    return bytes(chunks)


def _make_skill_stubs(*, chain_alex: bool) -> tuple[bytes, bytes, bytes]:
    id_miss_target = (ALEX_ID_CAVE + 8) if chain_alex else _ID_NEXT
    recognition = _asm(f"""
        b.ne check_sione_id
        b {_ID_FOUND:#x}
    check_sione_id:
        {_mov32('w14', SIONE_AWAKE_SKILL_ID)}
        cmp x19, x14
        b.ne not_sione_id
        b {_ID_FOUND:#x}
    not_sione_id:
        b {id_miss_target:#x}
    """, SIONE_ID_CAVE)
    if len(recognition) > (SIONE_COST_CAVE - SIONE_ID_CAVE):
        raise ValueError(f"Sione ID stub too large: {len(recognition)}B")

    cost_miss_target = ALEX_COST_CAVE if chain_alex else _COST_MISSING
    cost = _asm(f"""
        {_mov32('w9', SIONE_AWAKE_SKILL_ID)}
        cmp x11, x9
        b.eq sione_cost
        b {cost_miss_target:#x}
    sione_cost:
        adrp x9, {SIONE_CANDIDATE_COST & ~0xfff:#x}
        add x9, x9, #{SIONE_CANDIDATE_COST & 0xfff}
        mov x8, x11
        b {_COST_FOUND:#x}
    """, SIONE_COST_CAVE)
    if len(cost) > (SIONE_CANDIDATE_COST - SIONE_COST_CAVE):
        raise ValueError(f"Sione cost stub too large: {len(cost)}B")

    cost_row = struct.pack("<11i", *CANDIDATE_COST_ROW)
    return recognition, cost, cost_row


def _make_client_anim_cave(
    *,
    chain_alex: bool,
    use_skill3_anim: bool = False,
) -> bytes:
    """Assemble Sione's post-Covault installer and animation hooks.

    If ``chain_alex`` is True, Alex's installer at 0xB2EA8C is called first,
    then Sione's handlers (which also handle Alex's 0x100185) overwrite
    0x2022FA0 and 0x1885DBC, validating against the live trampoline bytes
    written by Alex via PATCH_IL2CPP_HELPER.
    """
    def _check_skill_ids(skill_reg: str, tmp_reg: str, hit_label: str, fail_label: str) -> str:
        lines = [
            f"cbz {skill_reg}, {fail_label}",
            f"ldr {tmp_reg}, [{skill_reg}, #0x18]",
            f"cbz {tmp_reg}, {fail_label}",
            f"ldr w17, [{tmp_reg}, #0x10]",
            _mov32("w16", SIONE_AWAKE_SKILL_ID),
            "cmp w17, w16",
            f"b.eq {hit_label}",
        ]
        if chain_alex:
            lines.extend([
                _mov32("w16", ALEX_AWAKE_SKILL_ID),
                "cmp w17, w16",
                f"b.eq {hit_label}",
            ])
        lines.append(f"b {fail_label}")
        return "\n".join(lines)

    pre_call = _ALEX_CLIENT_CAVE_START if chain_alex else ORIG_LATE_LOG_FN

    if chain_alex:
        # Read Alex's already-installed 16-byte trampoline directly from il2cpp target
        #? Wait: even simpler! In il2cpp at (x19 + rva), Alex just wrote the 16-byte
        # trampoline. Copying those 16 bytes? No, we can verify the first 8 bytes
        # (ldr x16, #8; br x16) match 0x58000050 / 0xD61F0200 and pass [x19 + rva]
        #? No, to avoid blind trust we check words 0..1 == ldr/br and words 2..3 are
        # inside libfwt_local_server's Alex cave [0xB2EA8C..0xB2FAA0].
        # Actually, reading the 8-byte target from [x19 + rva + 8] and verifying it
        # equals (alex_cave_base + offset) is trivial, OR since we know the exact
        # bytes at (x19 + rva) only if we check them, let's check words 0..1 ==
        # (0x58000050, 0xD61F0200) and pass (x19 + rva) as expected if words 0..1 match!
        # Wait: even cleaner — we can pass `x2 = sp + 0x10` where we build:
        # [sp+0x10] = 0x58000050, [sp+0x14] = 0xD61F0200,
        # [sp+0x18] = *(uint64_t*)(x19 + rva + 8) ONLY after verifying
        # *(uint64_t*)(x19 + rva) == 0xD61F0200_58000050 and target is within
        # [alex_cave_runtime .. alex_cave_runtime + 4012)!
        def _install_hook(idx: int, rva: int, handler_label: str) -> str:
            return f"""
                {_mov32('w1', rva)}
                add x10, x19, w1, uxtw
                ldr x11, [x10]
                adr x12, tramp_hdr
                ldr x12, [x12]
                cmp x11, x12
                b.ne skip_hook_{idx}
                ldr x13, [x10, #8]
                adrp x14, {_ALEX_CLIENT_CAVE_START & ~0xfff:#x}
                add x14, x14, #{_ALEX_CLIENT_CAVE_START & 0xfff}
                cmp x13, x14
                b.lo skip_hook_{idx}
                add x14, x14, #4012
                cmp x13, x14
                b.hs skip_hook_{idx}
                str x11, [sp, #0x10]
                str x13, [sp, #0x18]
                add x2, sp, #0x10
                adr x9, {handler_label}
                str x9, [sp, #8]
                mov x0, x19
                mov x3, sp
                mov w4, #4
                adr x5, hook_name_{idx}
                bl {PATCH_IL2CPP_HELPER:#x}
            skip_hook_{idx}:
            """
    else:
        def _install_hook(idx: int, rva: int, handler_label: str) -> str:
            return f"""
                {_mov32('w1', rva)}
                adr x2, exp_{idx}
                adr x9, {handler_label}
                str x9, [sp, #8]
                mov x0, x19
                mov x3, sp
                mov w4, #4
                adr x5, hook_name_{idx}
                bl {PATCH_IL2CPP_HELPER:#x}
            """

    src = f"""
    installer_entry:
        sub sp, sp, #0x60
        stp x29, x30, [sp, #0x50]
        stp x19, x20, [sp, #0x40]
        add x29, sp, #0x50
        bl {pre_call:#x}
        {_load_il2cpp_base('x19')}
        cbz x19, installer_done
        {_mov32('w9', 0x58000050)}
        str w9, [sp]
        {_mov32('w9', 0xD61F0200)}
        str w9, [sp, #4]
        {_install_hook(0, RVA_SKILL_CONTAINER_GET_ANIM_HOOK, 'hook_get_anim_type')}
        {_install_hook(1, RVA_CASTING_ACTION_HOOK, 'hook_casting_action')}
    installer_done:
        ldp x19, x20, [sp, #0x40]
        ldp x29, x30, [sp, #0x50]
        add sp, sp, #0x60
        ret

    hook_get_anim_type:
        {_check_skill_ids('x0', 'x8', 'hgat_s3', 'hgat_orig')}
    hgat_s3:
        mov w0, #{0x10 if use_skill3_anim else 3}
    hgat_ret_epilogue:
        ldp x29, x30, [sp, #0x20]
        ldp x20, x19, [sp, #0x10]
        ldr x21, [sp], #0x30
        ret
    hgat_orig:
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_SKILL_IS_AWAKENING_SKILL)}
        blr x16
        tbz w0, #0, hgat_cont
        mov w0, #0x10
        b hgat_ret_epilogue
    hgat_cont:
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_SKILL_CONTAINER_GET_ANIM_CONT)}
        br x16

    hook_casting_action:
        {_check_skill_ids('x0', 'x8', 'hca_hit', 'hca_orig')}
    hca_hit:
        ldr x22, [x19, #0x10]
        cbz x22, hca_null
        b hca_attack
    hca_orig:
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_SKILL_IS_AWAKENING_SKILL)}
        blr x16
        ldr x22, [x19, #0x10]
        cbz x22, hca_null
        tbz w0, #0, hca_attack
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_CASTING_ACTION_AWAKE_STATE)}
        br x16
    hca_attack:
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_CASTING_ACTION_ATTACK_STATE)}
        br x16
    hca_null:
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_CASTING_ACTION_NULL_ERR)}
        br x16

    .p2align 3
    tramp_hdr:
        .word 0x58000050
        .word 0xD61F0200
    exp_0:
        .word {_ALEX_ANIM_HOOK_WORDS[0]:#010x}
        .word {_ALEX_ANIM_HOOK_WORDS[1]:#010x}
        .word {_ALEX_ANIM_HOOK_WORDS[2]:#010x}
        .word {_ALEX_ANIM_HOOK_WORDS[3]:#010x}
    exp_1:
        .word {_ALEX_CASTING_HOOK_WORDS[0]:#010x}
        .word {_ALEX_CASTING_HOOK_WORDS[1]:#010x}
        .word {_ALEX_CASTING_HOOK_WORDS[2]:#010x}
        .word {_ALEX_CASTING_HOOK_WORDS[3]:#010x}
    hook_name_0:
        .asciz "sione_anim_type"
    hook_name_1:
        .asciz "sione_casting_action"
    """
    code = _asm(src, SIONE_CLIENT_CAVE)
    if len(code) > (SIONE_NATIVE_CAVE_END - SIONE_CLIENT_CAVE):
        raise ValueError(f"Sione client anim cave too large: {len(code)}B")
    return code


def apply_sione_awakening_native(
    reference: bytes,
    patched: bytes,
    *,
    use_skill3_anim: bool = False,
) -> bytes:
    """Apply Sione 5★->6★ native server & client animation patches."""
    if hashlib.sha256(reference).hexdigest() != __import__("core.core_patches", fromlist=["REFERENCE_SO_SHA256"]).REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)

    # Detect whether Alex Awakening is already applied at _MISS and RELEASE_LATE_HOOK_SITE
    miss_off = translate_vaddr(loads, _MISS, 4)
    alex_rebirth_br = _asm(f"b {ALEX_REBIRTH_CAVE:#x}", _MISS)
    cur_miss = patched[miss_off:miss_off + 4]
    if cur_miss == _REBIRTH_MISS_STOCK:
        chain_alex_server = False
    elif cur_miss == alex_rebirth_br:
        chain_alex_server = True
    else:
        raise ValueError(f"Unexpected rebirth miss instruction at {_MISS:#x}: {cur_miss.hex()}")

    late_off = translate_vaddr(loads, RELEASE_LATE_HOOK_SITE, 4)
    alex_late_bl = _asm(f"bl {_ALEX_CLIENT_CAVE_START:#x}", RELEASE_LATE_HOOK_SITE)
    cur_late = patched[late_off:late_off + 4]
    if cur_late == RELEASE_LATE_HOOK_EXPECTED:
        chain_alex_client = False
    elif cur_late == alex_late_bl:
        chain_alex_client = True
    else:
        raise ValueError(f"Unexpected late hook instruction at {RELEASE_LATE_HOOK_SITE:#x}: {cur_late.hex()}")

    # Verify Sione's cave region is untouched
    cave_off = translate_vaddr(loads, SIONE_NATIVE_CAVE_START, SIONE_NATIVE_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, SIONE_NATIVE_CAVE_START, SIONE_NATIVE_CAVE_SIZE)
    if patched[cave_off:cave_off + SIONE_NATIVE_CAVE_SIZE] != reference[ref_cave_off:ref_cave_off + SIONE_NATIVE_CAVE_SIZE]:
        raise ValueError("Sione native cave region overlaps an existing patch")

    # Verify Sione 6-star skill row
    row_off = translate_vaddr(loads, SIONE_SIX_SKILL_ROW_VADDR, 24)
    if patched[row_off:row_off + 24] != SIONE_SIX_SKILL_ROW_STOCK:
        raise ValueError("Unexpected six-star Sione skill row")

    # Extend last writable PT_LOAD p_memsz to cover SIONE_SCRATCH_VADDR + SIONE_SCRATCH_SIZE
    from elftools.elf.elffile import ELFFile

    elf = ELFFile(io.BytesIO(patched))
    phoff = int(elf.header["e_phoff"])
    phsize = int(elf.header["e_phentsize"])
    segments = list(elf.iter_segments())
    writable = [
        i for i, seg in enumerate(segments)
        if seg["p_type"] == "PT_LOAD" and int(seg["p_flags"]) & 2
        and int(seg["p_vaddr"]) <= SIONE_SCRATCH_VADDR
        and int(seg["p_vaddr"]) + int(seg["p_memsz"]) >= 0xBE6268
    ]
    if len(writable) != 1:
        raise ValueError("Unexpected writable PT_LOAD segment layout for Sione scratch")
    seg_idx = writable[0]
    seg = segments[seg_idx]
    needed_end = SIONE_SCRATCH_VADDR + SIONE_SCRATCH_SIZE
    if needed_end > ((0xBE6268 + 0x3FFF) & ~0x3FFF):
        raise ValueError("Sione scratch crosses 16 KiB boundary")
    cur_end = int(seg["p_vaddr"]) + int(seg["p_memsz"])

    result = bytearray(patched)
    if cur_end < needed_end:
        new_memsz = needed_end - int(seg["p_vaddr"])
        struct.pack_into("<Q", result, phoff + seg_idx * phsize + 40, new_memsz)

    # Write Sione skill4 into kFwtCreatureSkillRows
    struct.pack_into("<I", result, row_off + 20, SIONE_AWAKE_SKILL_ID)

    # Assemble and write cave chunks
    rebirth_stub = _make_rebirth_stub(chain_alex=chain_alex_server)
    backwalk_stubs = _make_backwalk_stubs(chain_alex=chain_alex_server)
    id_stub, cost_stub, cost_row = _make_skill_stubs(chain_alex=chain_alex_server)
    client_cave = _make_client_anim_cave(
        chain_alex=chain_alex_client,
        use_skill3_anim=use_skill3_anim,
    )

    for vaddr, blob in (
        (SIONE_REBIRTH_CAVE, rebirth_stub),
        (SIONE_BACKWALK_CAVE, backwalk_stubs),
        (SIONE_ID_CAVE, id_stub),
        (SIONE_COST_CAVE, cost_stub),
        (SIONE_CANDIDATE_COST, cost_row),
        (SIONE_CLIENT_CAVE, client_cave),
    ):
        off = translate_vaddr(loads, vaddr, len(blob))
        result[off:off + len(blob)] = blob

    # Patch branch sites
    result[miss_off:miss_off + 4] = _asm(f"b {SIONE_REBIRTH_CAVE:#x}", _MISS)
    result[late_off:late_off + 4] = _asm(f"bl {SIONE_CLIENT_CAVE:#x}", RELEASE_LATE_HOOK_SITE)

    id_off = translate_vaddr(loads, _ID_HOOK_VADDR, 4)
    result[id_off:id_off + 4] = _asm(f"b {SIONE_ID_CAVE:#x}", _ID_HOOK_VADDR)

    cost_off = translate_vaddr(loads, _COST_HOOK_VADDR, 4)
    result[cost_off:cost_off + 4] = _asm(f"b {SIONE_COST_CAVE:#x}", _COST_HOOK_VADDR)

    for idx, (_name, site, _orig_hex, *_rest) in enumerate(BACKWALK_SPECS):
        bw_off = translate_vaddr(loads, site, 4)
        target = SIONE_BACKWALK_CAVE + idx * ALEX_BACKWALK_STRIDE
        result[bw_off:bw_off + 4] = _asm(f"b {target:#x}", site)

    return bytes(result)


def inspect_sione_awakening_native(data: bytes | bytearray) -> bool:
    """Independently verify Sione Awakening native server & client patches."""
    raw = bytes(data)
    loads = read_load_segments(raw)

    # Check 6-star skill4 row
    row_off = translate_vaddr(loads, SIONE_SIX_SKILL_ROW_VADDR, 24)
    expected_row = bytearray(SIONE_SIX_SKILL_ROW_STOCK)
    struct.pack_into("<I", expected_row, 20, SIONE_AWAKE_SKILL_ID)
    if raw[row_off:row_off + 24] != bytes(expected_row):
        return False

    # Check branch sites point to Sione caves (or Kitty's chained caves / Awake Auto wrapper)
    late_off = translate_vaddr(loads, RELEASE_LATE_HOOK_SITE, 4)
    valid_late_words = {
        _asm(f"bl {SIONE_CLIENT_CAVE:#x}", RELEASE_LATE_HOOK_SITE),
        _asm("bl 0xb2d520", RELEASE_LATE_HOOK_SITE),
        _asm("bl 0xb29800", RELEASE_LATE_HOOK_SITE),
    }
    if raw[late_off:late_off + 4] not in valid_late_words:
        return False

    checks = [
        (_MISS, {
            _asm(f"b {SIONE_REBIRTH_CAVE:#x}", _MISS),
            _asm("b 0xb2d2f8", _MISS),
            _asm("b 0xb2e630", _MISS),
        }),
        (_ID_HOOK_VADDR, {
            _asm(f"b {SIONE_ID_CAVE:#x}", _ID_HOOK_VADDR),
            _asm("b 0xb2d490", _ID_HOOK_VADDR),
            _asm("b 0xb2e7f0", _ID_HOOK_VADDR),
        }),
        (_COST_HOOK_VADDR, {
            _asm(f"b {SIONE_COST_CAVE:#x}", _COST_HOOK_VADDR),
            _asm("b 0xb2d4c0", _COST_HOOK_VADDR),
            _asm("b 0xb2e820", _COST_HOOK_VADDR),
        }),
    ]
    for idx, (_name, site, *_rest) in enumerate(BACKWALK_SPECS):
        target = SIONE_BACKWALK_CAVE + idx * ALEX_BACKWALK_STRIDE
        kitty_target = 0xB2D3D0 + idx * ALEX_BACKWALK_STRIDE
        lucas_target = 0xB2E730 + idx * ALEX_BACKWALK_STRIDE
        checks.append(
            (
                site,
                {
                    _asm(f"b {target:#x}", site),
                    _asm(f"b {kitty_target:#x}", site),
                    _asm(f"b {lucas_target:#x}", site),
                },
            )
        )

    for addr, expected_set in checks:
        off = translate_vaddr(loads, addr, 4)
        if raw[off:off + 4] not in expected_set:
            return False

    # Check candidate cost row
    cost_off = translate_vaddr(loads, SIONE_CANDIDATE_COST, 44)
    if raw[cost_off:cost_off + 44] != struct.pack("<11i", *CANDIDATE_COST_ROW):
        return False

    # Check writable PT_LOAD covers SIONE_SCRATCH_VADDR + SIONE_SCRATCH_SIZE
    from elftools.elf.elffile import ELFFile

    elf = ELFFile(io.BytesIO(raw))
    for seg in elf.iter_segments():
        if (
            seg["p_type"] == "PT_LOAD"
            and int(seg["p_flags"]) & 2
            and int(seg["p_vaddr"]) <= SIONE_SCRATCH_VADDR
            and int(seg["p_vaddr"]) + int(seg["p_memsz"]) >= SIONE_SCRATCH_VADDR + SIONE_SCRATCH_SIZE
        ):
            return True
    return False
