"""Solo-story 9-1 (Sia/Hella) rank-B fix (Feature 15.02).

Separated from the friend-delete limit cave (Feature 08.14) for clarity; the
two live in the same always-on post-Covault hook wrapper but have independent
constants and builders.
"""

from __future__ import annotations

from core.arm64_asm import assemble as _asm

LATE_HOOK_SITE = 0xAB0118
PATCH_IL2CPP_HELPER = 0xAB575C
IL2CPP_BASE_CACHE = 0xBE3798
CAVE_VADDR = 0xB3D544

SOLO_STORY_RANK_CAVE_VADDR = 0xB2B650  # free tail of parseName after Merlin 14.01
SOLO_STORY_RANK_CAVE_SIZE = 0x100

# Always-on client fix for the scripted Hella-only Sia 9-1 story battle.
SOLO_STORY_RANK_CLIENT_RVA = 0x01AB6690
SOLO_STORY_RANK_EXPECTED_WORDS = (
    0x4B1A0286,  # sub w6, w20, w26
    0x4B1702C2,  # sub w2, w22, w23
    0xAA1303E0,  # mov x0, x19
    0x2A1503E1,  # mov w1, w21
)
SOLO_STORY_RANK_CLIENT_RESUME = 0x01AB66A0


def build_solo_story_rank_wrapper() -> bytes:
    """Build the boot wrapper that runs friend-delete then the solo-rank hook."""
    cache_page = IL2CPP_BASE_CACHE & ~0xFFF
    cache_off = IL2CPP_BASE_CACHE & 0xFFF
    src = f"""
    wrapper:
        sub sp, sp, #0x60
        stp x29, x30, [sp, #0x10]
        stp x19, x20, [sp, #0x20]
        stp x21, x22, [sp, #0x30]
        bl {CAVE_VADDR:#x}
        mov w21, w0
        adrp x19, {cache_page}
        ldr x19, [x19, #{cache_off}]
        cbz x19, wrapper_done
        movz w1, #0x6690
        movk w1, #0x01AB, lsl #16
        movz x8, #0x0050
        movk x8, #0x5800, lsl #16
        movk x8, #0x0200, lsl #32
        movk x8, #0xd61f, lsl #48
        adr x9, rank_body
        stp x8, x9, [sp]
        mov x0, x19
        adr x2, rank_expected
        mov x3, sp
        mov w4, #4
        adr x5, rank_tag
        bl {PATCH_IL2CPP_HELPER:#x}
    wrapper_done:
        mov w0, w21
        ldp x29, x30, [sp, #0x10]
        ldp x19, x20, [sp, #0x20]
        ldp x21, x22, [sp, #0x30]
        add sp, sp, #0x60
        ret
    rank_body:
        ldr w17, [x8, #0x10]
        movz w16, #0x1010
        movk w16, #0x12, lsl #16
        sub w17, w17, w16
        cmp w17, #2
        b.hi rank_normal
        mov w6, wzr
        b rank_continue
    rank_normal:
        sub w6, w20, w26
    rank_continue:
        sub w2, w22, w23
        mov x0, x19
        mov w1, w21
        adrp x16, {cache_page}
        ldr x16, [x16, #{cache_off}]
        movz w17, #0x66A0
        movk w17, #0x01AB, lsl #16
        add x16, x16, x17
        br x16
    rank_tag:
        .asciz "rank91"
        .balign 4
    rank_expected:
        .word 0x4b1a0286
        .word 0x4b1702c2
        .word 0xaa1303e0
        .word 0x2a1503e1
    """
    code = _asm(src, SOLO_STORY_RANK_CAVE_VADDR)
    if len(code) > SOLO_STORY_RANK_CAVE_SIZE:
        raise RuntimeError(
            f"solo-story rank wrapper overflow: {len(code)} > "
            f"{SOLO_STORY_RANK_CAVE_SIZE}"
        )
    return code


