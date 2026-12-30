"""Native ELF construction for Kitty Awakening (Feature 12.09: --kitty-awakening).

Enables Kitty's 5-star -> 6-star evolution (0x110065 -> 0x110066) on the local
server using Rock-type donor Momo (0xBA33C8, Red Awakening Stones 2228245 x120),
binds her 6-star _skill4 slot to 0x100065 ("Overdrive Cannonball"), wires
reverse-identity backwalk stubs, and installs the post-Covault
SkillContainer.get_animationType / HandleInputState.CastingAction hooks so
Kitty's Awakening skill plays her Skill 3 animation clip cleanly.

Composes cleanly with Alex Awakening (12.01) and/or Sione Awakening (12.04) in
any combination.
"""

from __future__ import annotations

import hashlib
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
from core.sione_awakening_native import (
    ALEX_AWAKE_SKILL_ID,
    SIONE_AWAKE_SKILL_ID,
    SIONE_BACKWALK_CAVE,
    SIONE_CLIENT_CAVE,
    SIONE_COST_CAVE,
    SIONE_ID_CAVE,
    SIONE_NATIVE_CAVE_END,
    SIONE_NATIVE_CAVE_START,
    SIONE_REBIRTH_CAVE,
)

# Rock-type (creatureType == 1) grade-5 donor row in kFwtRebirthRules (Momo: Red Awakening Stones 2228245 x120)
_KITTY_DONOR = 0xBA33C8

KITTY_S2_SKILL_ID = 0x100062
KITTY_AWAKE_SKILL_ID = 0x100065

# GameRule::IsCastableSkillWithCoopPlay(this=x0, skill=x1) — live-verified 0.682 prologue
RVA_GAMERULE_IS_CASTABLE_WITH_COOP = 0x15D946C
RVA_GAMERULE_IS_CASTABLE_WITH_COOP_CONT = 0x15D947C
_COOP_HOOK_WORDS = (0xF81E0FF3, 0xA9017BFD, 0x910043FD, 0xB4000561)

# GameRule::CheckDirectionFactorCondition(caster=x0, castTarget=x1) — live-verified 0.682 prologue
RVA_CHECK_DIR_FACTOR_HOOK = 0x15D91CC
RVA_CHECK_DIR_FACTOR_CONT = 0x15D91DC
_DIR_CHK_HOOK_WORDS = (0xD101C3FF, 0x6D0133ED, 0x6D022BEB, 0x6D0323E9)

# Dead-code cave inside itanium_demangle::AbstractManglingParser (0xB2D2F8..0xB2D8D8, 1,504 B, page 0xB2C000)
KITTY_NATIVE_CAVE_START = 0xB2D2F8
KITTY_REBIRTH_CAVE = 0xB2D2F8         # 216 B reserved (0xB2D2F8..0xB2D3D0)
KITTY_BACKWALK_CAVE = 0xB2D3D0        # 3 * 64 B = 192 B (0xB2D3D0..0xB2D490)
KITTY_ID_CAVE = 0xB2D490              # 48 B (0xB2D490..0xB2D4C0)
KITTY_COST_CAVE = 0xB2D4C0            # 48 B (0xB2D4C0..0xB2D4F0)
KITTY_CANDIDATE_COST = 0xB2D4F0       # 44 B (0xB2D4F0..0xB2D51C)
KITTY_CLIENT_CAVE = 0xB2D520          # up to 0xB2D8D8 (952 B)
KITTY_NATIVE_CAVE_END = 0xB2D8D8
KITTY_NATIVE_CAVE_SIZE = KITTY_NATIVE_CAVE_END - KITTY_NATIVE_CAVE_START  # 1,504 B

# Loader-mapped RW tail page scratch (after story_skip_button 0xBE6B48..0xBE6B58; ends 0xBE6BB8 < 0xBE7000)
KITTY_SCRATCH_VADDR = 0xBE6B58
KITTY_SCRATCH_SIZE = 96               # 0xBE6B58..0xBE6BB8

KITTY_SOURCE_STR = int.from_bytes(b"00110065", "little")
KITTY_TARGET_STR = int.from_bytes(b"00110066", "little")
KITTY_SOURCE_RODATA = 0x2ED47D
KITTY_SIX_SKILL_ROW_VADDR = 0x6DA5EC
KITTY_SIX_SKILL_ROW_STOCK = bytes.fromhex("6600110061001000620010006400100063001000ffffffff")

CANDIDATE_COST_ROW: tuple[int, ...] = (
    KITTY_AWAKE_SKILL_ID, 113, 227, 340, 453, 567, 680, 793, 907, 1020, -1
)

_REBIRTH_MISS_STOCK = bytes.fromhex("f4031faa")
_ID_HOOK_VADDR = 0x8C39D0
_COST_HOOK_VADDR = 0x800E00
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


def _make_rebirth_stub(*, upstream: str) -> bytes:
    if upstream == "sione":
        miss_branch = f"b {SIONE_REBIRTH_CAVE:#x}"
    elif upstream == "alex":
        miss_branch = f"b {ALEX_REBIRTH_CAVE:#x}"
    else:
        miss_branch = f"mov x20, xzr\nb {_DONE:#x}"

    source = f"""
        cmp x21, #8
        b.ne missing
        ldr x8, [x22]
        {_constant('x9', KITTY_SOURCE_STR)}
        cmp x8, x9
        b.ne missing
        adrp x16, {KITTY_SCRATCH_VADDR & ~0xfff:#x}
        add x16, x16, #{KITTY_SCRATCH_VADDR & 0xfff}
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
        adrp x17, {_KITTY_DONOR & ~0xfff:#x}
        add x17, x17, #{_KITTY_DONOR & 0xfff}
        ldp x8, x9, [x17, #16]
        stp x8, x9, [x20, #16]
        ldp x8, x9, [x17, #32]
        stp x8, x9, [x20, #32]
        ldr x8, [x17, #48]
        str x8, [x20, #48]
        {_constant('x8', KITTY_SOURCE_STR)}
        str x8, [x16, #64]
        strb wzr, [x16, #72]
        {_constant('x8', KITTY_TARGET_STR)}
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
    code = _asm(source, KITTY_REBIRTH_CAVE)
    if len(code) > (KITTY_BACKWALK_CAVE - KITTY_REBIRTH_CAVE):
        raise ValueError(f"Kitty rebirth stub too large: {len(code)}B")
    return code


def _make_backwalk_stubs(*, upstream: str) -> bytes:
    chunks = bytearray()
    for idx, (_name, _site, _orig, len_reg, ptr_reg, inc_reg,
              loop_cont, hit_addr, miss_addr) in enumerate(BACKWALK_SPECS):
        addr = KITTY_BACKWALK_CAVE + idx * ALEX_BACKWALK_STRIDE
        if upstream == "sione":
            miss_target = SIONE_BACKWALK_CAVE + idx * ALEX_BACKWALK_STRIDE + 12
        elif upstream == "alex":
            miss_target = ALEX_BACKWALK_CAVE + idx * ALEX_BACKWALK_STRIDE + 12
        else:
            miss_target = miss_addr
        source = f"""
            adds {inc_reg}, {inc_reg}, #0x38
            b.eq check_kitty
            b {loop_cont:#x}
        check_kitty:
            cmp {len_reg}, #8
            b.ne miss
            ldr x8, [{ptr_reg}]
            {_constant('x9', KITTY_TARGET_STR)}
            cmp x8, x9
            b.ne miss
            adrp x1, {KITTY_SOURCE_RODATA & ~0xfff:#x}
            add x1, x1, #{KITTY_SOURCE_RODATA & 0xfff}
            b {hit_addr:#x}
        miss:
            b {miss_target:#x}
        """
        code = _asm(source, addr)
        if len(code) > ALEX_BACKWALK_STRIDE:
            raise ValueError(f"Kitty backwalk stub {idx} too large: {len(code)}B")
        chunks.extend((code + b"\x1f\x20\x03\xd5" * 16)[:ALEX_BACKWALK_STRIDE])
    return bytes(chunks)


def _make_skill_stubs(*, upstream: str) -> tuple[bytes, bytes, bytes]:
    if upstream == "sione":
        id_miss_target = SIONE_ID_CAVE + 8
        cost_miss_target = SIONE_COST_CAVE
    elif upstream == "alex":
        id_miss_target = ALEX_ID_CAVE + 8
        cost_miss_target = ALEX_COST_CAVE
    else:
        id_miss_target = _ID_NEXT
        cost_miss_target = _COST_MISSING

    recognition = _asm(f"""
        b.ne check_kitty_id
        b {_ID_FOUND:#x}
    check_kitty_id:
        {_mov32('w14', KITTY_AWAKE_SKILL_ID)}
        cmp x19, x14
        b.ne not_kitty_id
        b {_ID_FOUND:#x}
    not_kitty_id:
        b {id_miss_target:#x}
    """, KITTY_ID_CAVE)
    if len(recognition) > (KITTY_COST_CAVE - KITTY_ID_CAVE):
        raise ValueError(f"Kitty ID stub too large: {len(recognition)}B")

    cost = _asm(f"""
        {_mov32('w9', KITTY_AWAKE_SKILL_ID)}
        cmp x11, x9
        b.eq kitty_cost
        b {cost_miss_target:#x}
    kitty_cost:
        adrp x9, {KITTY_CANDIDATE_COST & ~0xfff:#x}
        add x9, x9, #{KITTY_CANDIDATE_COST & 0xfff}
        mov x8, x11
        b {_COST_FOUND:#x}
    """, KITTY_COST_CAVE)
    if len(cost) > (KITTY_CANDIDATE_COST - KITTY_COST_CAVE):
        raise ValueError(f"Kitty cost stub too large: {len(cost)}B")

    cost_row = struct.pack("<11i", *CANDIDATE_COST_ROW)
    return recognition, cost, cost_row


def _make_client_anim_cave(
    *,
    upstream: str,
    has_alex: bool,
    has_sione: bool,
    use_skill3_anim: bool = False,
) -> bytes:
    """Assemble Kitty's post-Covault installer and animation hooks."""
    if upstream == "sione":
        pre_call = SIONE_CLIENT_CAVE
        prev_range_start = SIONE_NATIVE_CAVE_START
        prev_range_size = SIONE_NATIVE_CAVE_END - SIONE_NATIVE_CAVE_START
    elif upstream == "alex":
        pre_call = _ALEX_CLIENT_CAVE_START
        prev_range_start = _ALEX_CLIENT_CAVE_START
        prev_range_size = 4012
    else:
        pre_call = ORIG_LATE_LOG_FN
        prev_range_start = 0
        prev_range_size = 0

    def _check_anim_ids() -> str:
        # Alex, Sione, and Kitty all use slot 0x10 (Awake _Skill3 clip) when 12.08 is enabled,
        # falling back to Skill 3 clip (animType = 3) otherwise.
        lines = [
            "cbz x0, hgat_orig",
            "ldr x8, [x0, #0x18]",
            "cbz x8, hgat_orig",
            "ldr w17, [x8, #0x10]",
            _mov32("w16", KITTY_AWAKE_SKILL_ID),
            "cmp w17, w16",
            "b.eq hgat_peer_anim",
        ]
        if has_sione:
            lines.extend([
                _mov32("w16", SIONE_AWAKE_SKILL_ID),
                "cmp w17, w16",
                "b.eq hgat_peer_anim",
            ])
        if has_alex:
            lines.extend([
                _mov32("w16", ALEX_AWAKE_SKILL_ID),
                "cmp w17, w16",
                "b.eq hgat_peer_anim",
            ])
        lines.append("b hgat_orig")
        return "\n".join(lines)

    def _check_casting_ids() -> str:
        lines = [
            "cbz x0, hca_orig",
            "ldr x8, [x0, #0x18]",
            "cbz x8, hca_orig",
            "ldr w17, [x8, #0x10]",
            _mov32("w16", KITTY_AWAKE_SKILL_ID),
            "cmp w17, w16",
            "b.eq hca_hit",
        ]
        if has_sione:
            lines.extend([
                _mov32("w16", SIONE_AWAKE_SKILL_ID),
                "cmp w17, w16",
                "b.eq hca_hit",
            ])
        if has_alex:
            lines.extend([
                _mov32("w16", ALEX_AWAKE_SKILL_ID),
                "cmp w17, w16",
                "b.eq hca_hit",
            ])
        lines.append("b hca_orig")
        return "\n".join(lines)

    if upstream in ("sione", "alex"):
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
                adrp x14, {prev_range_start & ~0xfff:#x}
                add x14, x14, #{prev_range_start & 0xfff}
                cmp x13, x14
                b.lo skip_hook_{idx}
                add x14, x14, #{prev_range_size}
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
        // Install GameRule::IsCastableSkillWithCoopPlay + CheckDirectionFactorCondition hooks
        {_mov32('w1', RVA_GAMERULE_IS_CASTABLE_WITH_COOP)}
        adr x2, exp_coop
        adr x9, hook_kitty_s2_coop
        adr x5, hook_name_coop
        bl patch_direct
        {_mov32('w1', RVA_CHECK_DIR_FACTOR_HOOK)}
        adr x2, exp_dir_chk
        adr x9, hook_kitty_s2_dir_chk
        adr x5, hook_name_dir
        bl patch_direct
    installer_done:
        ldp x19, x20, [sp, #0x40]
        ldp x29, x30, [sp, #0x50]
        add sp, sp, #0x60
        ret

    patch_direct:
        str x9, [sp, #8]
        mov x0, x19
        mov x3, sp
        mov w4, #4
        b {PATCH_IL2CPP_HELPER:#x}

    hook_get_anim_type:
        {_check_anim_ids()}
    hgat_peer_anim:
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
        {_check_casting_ids()}
    hca_hit:
        ldr x22, [x19, #0x10]
        cbz x22, hca_null
        b {'hca_awake' if use_skill3_anim else 'hca_attack'}
    hca_orig:
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_SKILL_IS_AWAKENING_SKILL)}
        blr x16
        ldr x22, [x19, #0x10]
        cbz x22, hca_null
        tbz w0, #0, hca_attack
    hca_awake:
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

    // GameRule::IsCastableSkillWithCoopPlay(this=x0, skill=x1) -> bool w0
    // Allows Kitty Skill 2 (0x100062) to participate in cooperative attacks despite Push (type 122).
    hook_kitty_s2_coop:
        cbz x1, hksc_ret_true
        ldr x8, [x1, #0x18]
        cbz x8, hksc_orig
        ldr w9, [x8, #0x10]
        {_mov32('w10', KITTY_S2_SKILL_ID)}
        cmp w9, w10
        b.eq hksc_ret_true
    hksc_orig:
        str x19, [sp, #-0x20]!
        stp x29, x30, [sp, #0x10]
        add x29, sp, #0x10
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_GAMERULE_IS_CASTABLE_WITH_COOP_CONT)}
        br x16
    hksc_ret_true:
        mov w0, #1
        ret

    // GameRule::CheckDirectionFactorCondition(caster=x0, castTarget=x1) -> bool w0
    // Shows the on-screen Direction Bonus indicator for every enemy in Kitty Skill 2 (0x100062).
    hook_kitty_s2_dir_chk:
        cbz x0, hksdk_orig
        ldr x8, [x0, #0x40]
        cbz x8, hksdk_orig
        ldr x9, [x8, #0x18]
        cbz x9, hksdk_orig
        ldrsw x10, [x8, #0x20]
        ldr w8, [x9, #0x18]
        cmp x10, x8
        b.hs hksdk_orig
        add x9, x9, #0x20
        ldr x8, [x9, x10, lsl #3]
        cbz x8, hksdk_orig
        ldr x8, [x8, #0x18]
        cbz x8, hksdk_orig
        ldr w8, [x8, #0x10]
        {_mov32('w9', KITTY_S2_SKILL_ID)}
        cmp w8, w9
        b.eq hksc_ret_true
    hksdk_orig:
        sub sp, sp, #0x70
        stp d13, d12, [sp, #0x10]
        stp d11, d10, [sp, #0x20]
        stp d9, d8, [sp, #0x30]
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_CHECK_DIR_FACTOR_CONT)}
        br x16

    .p2align 3
    tramp_hdr:
        .word 0x58000050
        .word 0xD61F0200
    {'' if upstream in ('sione', 'alex') else f'''exp_0:
        .word {_ALEX_ANIM_HOOK_WORDS[0]:#010x}
        .word {_ALEX_ANIM_HOOK_WORDS[1]:#010x}
        .word {_ALEX_ANIM_HOOK_WORDS[2]:#010x}
        .word {_ALEX_ANIM_HOOK_WORDS[3]:#010x}
    exp_1:
        .word {_ALEX_CASTING_HOOK_WORDS[0]:#010x}
        .word {_ALEX_CASTING_HOOK_WORDS[1]:#010x}
        .word {_ALEX_CASTING_HOOK_WORDS[2]:#010x}
        .word {_ALEX_CASTING_HOOK_WORDS[3]:#010x}'''}
    exp_coop:
        .word {_COOP_HOOK_WORDS[0]:#010x}
        .word {_COOP_HOOK_WORDS[1]:#010x}
        .word {_COOP_HOOK_WORDS[2]:#010x}
        .word {_COOP_HOOK_WORDS[3]:#010x}
    exp_dir_chk:
        .word {_DIR_CHK_HOOK_WORDS[0]:#010x}
        .word {_DIR_CHK_HOOK_WORDS[1]:#010x}
        .word {_DIR_CHK_HOOK_WORDS[2]:#010x}
        .word {_DIR_CHK_HOOK_WORDS[3]:#010x}
    hook_name_0:
        .asciz "kanim"
    hook_name_1:
        .asciz "kcast"
    hook_name_coop:
        .asciz "kcoop"
    hook_name_dir:
        .asciz "kdir"
    """
    code = _asm(src, KITTY_CLIENT_CAVE)
    if len(code) > (KITTY_NATIVE_CAVE_END - KITTY_CLIENT_CAVE):
        raise ValueError(f"Kitty client anim cave too large: {len(code)}B")
    return code


def apply_kitty_awakening_native(
    reference: bytes,
    patched: bytes,
    *,
    use_skill3_anim: bool = False,
) -> bytes:
    """Apply Kitty 5★->6★ native server & client animation patches."""
    if hashlib.sha256(reference).hexdigest() != __import__("core.core_patches", fromlist=["REFERENCE_SO_SHA256"]).REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)

    # Detect upstream server chain (Sione, Alex, or stock)
    miss_off = translate_vaddr(loads, _MISS, 4)
    sione_rebirth_br = _asm(f"b {SIONE_REBIRTH_CAVE:#x}", _MISS)
    alex_rebirth_br = _asm(f"b {ALEX_REBIRTH_CAVE:#x}", _MISS)
    cur_miss = patched[miss_off:miss_off + 4]
    if cur_miss == sione_rebirth_br:
        upstream_server = "sione"
    elif cur_miss == alex_rebirth_br:
        upstream_server = "alex"
    elif cur_miss == _REBIRTH_MISS_STOCK:
        upstream_server = "stock"
    else:
        raise ValueError(f"Unexpected rebirth miss instruction at {_MISS:#x}: {cur_miss.hex()}")

    # Detect upstream client chain at 0xAB3378
    late_off = translate_vaddr(loads, RELEASE_LATE_HOOK_SITE, 4)
    sione_late_bl = _asm(f"bl {SIONE_CLIENT_CAVE:#x}", RELEASE_LATE_HOOK_SITE)
    alex_late_bl = _asm(f"bl {_ALEX_CLIENT_CAVE_START:#x}", RELEASE_LATE_HOOK_SITE)
    cur_late = patched[late_off:late_off + 4]
    if cur_late == sione_late_bl:
        upstream_client = "sione"
    elif cur_late == alex_late_bl:
        upstream_client = "alex"
    elif cur_late == RELEASE_LATE_HOOK_EXPECTED:
        upstream_client = "stock"
    else:
        raise ValueError(f"Unexpected late hook instruction at {RELEASE_LATE_HOOK_SITE:#x}: {cur_late.hex()}")

    # Detect whether Alex and/or Sione are active in the chain
    alex_row_off = translate_vaddr(loads, 0x6DADFC, 24)
    has_alex = upstream_client == "alex" or (
        upstream_client == "sione"
        and struct.unpack_from("<I", patched, alex_row_off + 20)[0] == ALEX_AWAKE_SKILL_ID
    )
    has_sione = upstream_client == "sione"

    # Verify Kitty's cave region is untouched
    cave_off = translate_vaddr(loads, KITTY_NATIVE_CAVE_START, KITTY_NATIVE_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, KITTY_NATIVE_CAVE_START, KITTY_NATIVE_CAVE_SIZE)
    if patched[cave_off:cave_off + KITTY_NATIVE_CAVE_SIZE] != reference[ref_cave_off:ref_cave_off + KITTY_NATIVE_CAVE_SIZE]:
        raise ValueError("Kitty native cave region overlaps an existing patch")

    # Verify Kitty 6-star skill row
    row_off = translate_vaddr(loads, KITTY_SIX_SKILL_ROW_VADDR, 24)
    if patched[row_off:row_off + 24] != KITTY_SIX_SKILL_ROW_STOCK:
        raise ValueError("Unexpected six-star Kitty skill row")

    result = bytearray(patched)
    struct.pack_into("<I", result, row_off + 20, KITTY_AWAKE_SKILL_ID)

    rebirth_stub = _make_rebirth_stub(upstream=upstream_server)
    backwalk_stubs = _make_backwalk_stubs(upstream=upstream_server)
    id_stub, cost_stub, cost_row = _make_skill_stubs(upstream=upstream_server)
    client_cave = _make_client_anim_cave(
        upstream=upstream_client,
        has_alex=has_alex,
        has_sione=has_sione,
        use_skill3_anim=use_skill3_anim,
    )

    for vaddr, blob in (
        (KITTY_REBIRTH_CAVE, rebirth_stub),
        (KITTY_BACKWALK_CAVE, backwalk_stubs),
        (KITTY_ID_CAVE, id_stub),
        (KITTY_COST_CAVE, cost_stub),
        (KITTY_CANDIDATE_COST, cost_row),
        (KITTY_CLIENT_CAVE, client_cave),
    ):
        off = translate_vaddr(loads, vaddr, len(blob))
        result[off:off + len(blob)] = blob

    result[miss_off:miss_off + 4] = _asm(f"b {KITTY_REBIRTH_CAVE:#x}", _MISS)
    result[late_off:late_off + 4] = _asm(f"bl {KITTY_CLIENT_CAVE:#x}", RELEASE_LATE_HOOK_SITE)

    id_off = translate_vaddr(loads, _ID_HOOK_VADDR, 4)
    result[id_off:id_off + 4] = _asm(f"b {KITTY_ID_CAVE:#x}", _ID_HOOK_VADDR)

    cost_off = translate_vaddr(loads, _COST_HOOK_VADDR, 4)
    result[cost_off:cost_off + 4] = _asm(f"b {KITTY_COST_CAVE:#x}", _COST_HOOK_VADDR)

    for idx, (_name, site, _orig_hex, *_rest) in enumerate(BACKWALK_SPECS):
        bw_off = translate_vaddr(loads, site, 4)
        target = KITTY_BACKWALK_CAVE + idx * ALEX_BACKWALK_STRIDE
        result[bw_off:bw_off + 4] = _asm(f"b {target:#x}", site)

    return bytes(result)


def inspect_kitty_awakening_native(data: bytes | bytearray) -> bool:
    """Independently verify Kitty Awakening native server & client patches."""
    raw = bytes(data)
    loads = read_load_segments(raw)

    row_off = translate_vaddr(loads, KITTY_SIX_SKILL_ROW_VADDR, 24)
    expected_row = bytearray(KITTY_SIX_SKILL_ROW_STOCK)
    struct.pack_into("<I", expected_row, 20, KITTY_AWAKE_SKILL_ID)
    if raw[row_off:row_off + 24] != bytes(expected_row):
        return False

    late_off = translate_vaddr(loads, RELEASE_LATE_HOOK_SITE, 4)
    valid_late_words = {
        _asm(f"bl {KITTY_CLIENT_CAVE:#x}", RELEASE_LATE_HOOK_SITE),
        _asm("bl 0xb29800", RELEASE_LATE_HOOK_SITE),
    }
    if raw[late_off:late_off + 4] not in valid_late_words:
        return False

    checks = [
        (_MISS, {
            _asm(f"b {KITTY_REBIRTH_CAVE:#x}", _MISS),
            _asm("b 0xb2e630", _MISS),
        }),
        (_ID_HOOK_VADDR, {
            _asm(f"b {KITTY_ID_CAVE:#x}", _ID_HOOK_VADDR),
            _asm("b 0xb2e7f0", _ID_HOOK_VADDR),
        }),
        (_COST_HOOK_VADDR, {
            _asm(f"b {KITTY_COST_CAVE:#x}", _COST_HOOK_VADDR),
            _asm("b 0xb2e820", _COST_HOOK_VADDR),
        }),
    ]
    for idx, (_name, site, *_rest) in enumerate(BACKWALK_SPECS):
        target = KITTY_BACKWALK_CAVE + idx * ALEX_BACKWALK_STRIDE
        lucas_target = 0xB2E730 + idx * ALEX_BACKWALK_STRIDE
        checks.append(
            (
                site,
                {
                    _asm(f"b {target:#x}", site),
                    _asm(f"b {lucas_target:#x}", site),
                },
            )
        )

    for addr, expected_set in checks:
        off = translate_vaddr(loads, addr, 4)
        if raw[off:off + 4] not in expected_set:
            return False

    cost_off = translate_vaddr(loads, KITTY_CANDIDATE_COST, 44)
    return raw[cost_off:cost_off + 44] == struct.pack("<11i", *CANDIDATE_COST_ROW)
