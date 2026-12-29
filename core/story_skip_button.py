"""Story Dialogue Skip Button (Feature 01.11: --story-skip-button).

In stock FWT 0.682, both dungeon cutscenes and the Lobby Story section
(``SubScenarioMenuGUI`` -> ``SubSceneDialogueMgr``) reuse ``DialogGUI``
(``UIPanel`` depth 50). Dungeons spawn the standalone ``ScenarioSkipButton``
widget (``UIPanel`` depth 60, top-right corner, localized "Skip" label),
whereas ``SubSceneDialogueMgr`` opens ``DialogGUI.OpenDialogueWindow`` with
``isSubScene = true`` and never creates a skip button — forcing players to tap
through every line of 180+ hero stories manually.

The embedded local server only handles ``GET_MY_READ_SUB_STORY_INFO``,
``READ_SUB_STORY``, and ``RECV_REWARD_SUB_STORY``; it does not count individual
dialogue taps. When ``DialogGUI.CloseWindowWithTween()`` finishes, it invokes
``DialogGUI.OnEndDialog()`` -> ``SubSceneDialogueMgr.OnCloseDialogEvent()`` ->
``SubScenarioMenuGUI.OnCompleteReadSubScenario(subID)`` -> ``READ_SUB_STORY``.

This post-Covault client patch hooks the free epilogue word ``0xAB3368``
(``adrp x2, #0x57e000`` -> ``bl installer_entry``) in
``finalize_covault_code_permissions_after_startup`` and places all code and
replay buffers inside the unused ``itanium_demangle`` function
``AbstractManglingParser::parseUnresolvedName(bool)``
(``0xB323EC..0xB329D8``, 1,516 B, single 16 KB page ``0xB30000``):

- ``hook_a_body`` (entered from ``DialogGUI.OpenDialogueWindow``, 0.682 RVA
  ``0x1787194``): calls the original method via ``replay_a_buf``. When
  ``isSubScene != 0``, records ``g_active_dialog`` at ``0xBE6B48``, lazily
  instantiates ``WidgetGUIPrefabs.scenarioSkipPrefab`` under
  ``GUIManager.instance.uiAnchor`` via ``NGUITools.AddChild`` (recreating if
  Unity destroyed the previous instance), saves ``g_skip_button_go`` at
  ``0xBE6B50``, and activates it with ``GameObject.SetActive(true)``.
- ``hook_b_body`` (entered from ``ScenarioSkipButton.OnSkipSceneButtonPressed``
  + ``0x60``, 0.682 RVA ``0x1AB1970``, after ``SoundManager.PlayTouchSound``):
  if stock ``OnSkipSceneEvent`` (``[x19, #0x20]``) is non-null (dungeon),
  restores the frame and branches to ``client_base + 0x1AB1980`` untouched.
  Otherwise, if ``g_active_dialog`` is set and
  ``Component.get_gameObject(this) == g_skip_button_go``, clears
  ``g_active_dialog``, hides the skip button, calls
  ``MonoBehaviour.StopAllCoroutines(dialog)``, and invokes
  ``DialogGUI.CloseWindowWithTween(dialog)``.
- ``hook_c_body`` (entered from ``SubSceneDialogueMgr.OnCloseDialogEvent``,
  0.682 RVA ``0x1D24104``): clears ``g_active_dialog`` and hides
  ``g_skip_button_go`` (if still alive) when a story finishes normally without
  clicking Skip, then tail-branches to ``replay_c_buf``.

RW scratch ``0xBE6B48..0xBE6B58`` (16 B, ``{DialogGUI*, GameObject*}``) sits in
the loader-mapped ``LOAD[4]`` RW tail page immediately after
``daily_reset_battle_fix`` (``0xBE6B40..0xBE6B44``), leaving ``LOAD[4].p_memsz``
untouched for ``alex_awakening`` compatibility.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable
from functools import lru_cache
from typing import Any

from core.arm64_asm import assemble as _asm
from core.elf_mapping import read_load_segments, translate_vaddr

# Cave inside itanium_demangle::AbstractManglingParser::parseUnresolvedName(bool)
# (0xB323EC..0xB329D8, 1,516 B, single 16 KB page 0xB30000).
CAVE_VADDR = 0xB323EC
CAVE_END = 0xB329D8
CAVE_MAX_SIZE = CAVE_END - CAVE_VADDR  # 1,516 B
CAVE_PAGE = CAVE_VADDR & ~0x3FFF  # 0xB30000

# Post-Covault epilogue hook in finalize_covault_code_permissions_after_startup
LATE_HOOK_SITE = 0xAB3368
LATE_HOOK_ORIGINAL = bytes.fromhex("42d6fff0")  # adrp x2, #0x57e000

# Server ELF globals & helpers (reference libfwt_local_server.so 03ec76a1...)
IL2CPP_BASE_CACHE = 0xBE3798
PATCH_IL2CPP_HELPER = 0xAB575C  # patch_words(base, rva, expected, stub, count, name)
PLT_MPROTECT = 0xB476D0         # mprotect(addr, len, prot)
CLEAR_CACHE = 0xB41794          # __clear_cache(start, end)

# Writable RW tail scratch (after daily_reset_battle_fix 0xBE6B40..0xBE6B44)
SCRATCH_VADDR = 0xBE6B48
SCRATCH_SIZE = 16  # 0xBE6B48: g_active_dialog (8B), 0xBE6B50: g_skip_button_go (8B)

INSTALLED_MAGIC = 0x53534B50  # "SSKP"

# Authoritative 0.682 client RVAs (verified in dump.cs + live RAM)
RVA_OPEN_DIALOGUE_WINDOW = 0x1787194
RVA_OPEN_DIALOGUE_CONT = RVA_OPEN_DIALOGUE_WINDOW + 0x10  # 0x17871A4
RVA_CLOSE_WITH_TWEEN = 0x1789BA8
RVA_SKIP_BTN_HOOK = 0x1AB1970          # ScenarioSkipButton.OnSkipSceneButtonPressed + 0x60
RVA_SKIP_BTN_STOCK_BRANCH = 0x1AB1980  # b ScenarioSkipButton.OnSkipSceneHandler.Invoke
RVA_ON_CLOSE_DIALOG_EVENT = 0x1D24104
RVA_ON_CLOSE_DIALOG_CONT = RVA_ON_CLOSE_DIALOG_EVENT + 0x10  # 0x1D24114

RVA_GUIMANAGER_INSTANCE = 0x1901420
RVA_GUIMANAGER_GETWINDOW = 0x1902250
RVA_GET_SKIP_PREFAB = 0x1674E4C
RVA_NGUITOOLS_ADDCHILD = 0x1F284B4
RVA_COMP_GET_GO = 0x27F56FC
RVA_GO_SETACTIVE = 0x27FE46C
RVA_OBJECT_OP_EQ = 0x26E239C
RVA_OBJECT_OP_NE = 0x26E50B4
RVA_STOP_COROUTINES = 0x26E211C

# Verified 4-word sequence at ScenarioSkipButton.OnSkipSceneButtonPressed + 0x60 (0x1AB1970)
HOOK_B_EXPECTED_WORDS: tuple[int, int, int, int] = (
    0xF9401260,  # ldr x0, [x19, #0x20]
    0xB4000080,  # cbz x0, #0x1ab1984
    0xA9417BFD,  # ldp x29, x30, [sp, #0x10]
    0xA8C24FF4,  # ldp x20, x19, [sp], #0x20
)

# ARM64 instructions emitted into replay buffers and client stubs
INSN_LDR_X16_PC8 = 0x58000050  # ldr x16, #8
INSN_BR_X16 = 0xD61F0200       # br x16


def _adr_pair(reg: str, addr: int) -> str:
    return f"adrp {reg}, {addr & ~0xFFF}\n        add {reg}, {reg}, #{addr & 0xFFF}"


def _mov_rva_call(rva: int) -> str:
    lo = rva & 0xFFFF
    hi = (rva >> 16) & 0xFFFF
    return f"""
        movz x16, #{lo}
        movk x16, #{hi}, lsl #16
        add x16, x22, x16
        blr x16
    """


def build_story_skip_button_cave() -> tuple[bytes, bytes, dict[str, int]]:
    """Assemble ``(late_hook_bl, cave_bytes, layout)`` for Feature 01.11."""
    cache_page = IL2CPP_BASE_CACHE & ~0xFFF
    cache_off = IL2CPP_BASE_CACHE & 0xFFF
    scratch_page = SCRATCH_VADDR & ~0xFFF
    scratch_off = SCRATCH_VADDR & 0xFFF

    # Fixed data block at start of cave so every offset is 8-byte aligned and
    # statically known:
    #   +0x00..+0x20 (32 B): replay_a_buf (4 copied words + ldr x16,#8 + br x16 + .quad cont_a)
    #   +0x20..+0x40 (32 B): replay_c_buf (4 copied words + ldr x16,#8 + br x16 + .quad cont_c)
    #   +0x40..+0x44 ( 4 B): installed_flag (0 -> INSTALLED_MAGIC)
    #   +0x44..+0x48 ( 4 B): padding
    #   +0x48..      code: hook_a_body, hook_b_body, hook_c_body, installer_entry,
    #                      install_fn, validate_4words, data pool
    replay_a_vaddr = CAVE_VADDR + 0x00
    replay_c_vaddr = CAVE_VADDR + 0x20
    flag_vaddr = CAVE_VADDR + 0x40
    code_start = CAVE_VADDR + 0x48

    b_stock_lo = RVA_SKIP_BTN_STOCK_BRANCH & 0xFFFF
    b_stock_hi = (RVA_SKIP_BTN_STOCK_BRANCH >> 16) & 0xFFFF

    magic_lo = INSTALLED_MAGIC & 0xFFFF
    magic_hi = (INSTALLED_MAGIC >> 16) & 0xFFFF

    # Assemble hook bodies first to know their exact addresses
    hooks_src = f"""
    hook_a_body:
        stp x29, x30, [sp, #-0x40]!
        mov x29, sp
        stp x19, x20, [sp, #0x10]
        stp x21, x22, [sp, #0x20]
        stp x23, x24, [sp, #0x30]

        mov x19, x0
        and w20, w4, #1

        bl {replay_a_vaddr}

        cbz w20, hook_a_ret

        adrp x22, {cache_page}
        ldr x22, [x22, #{cache_off}]
        cbz x22, hook_a_ret

        adrp x23, {scratch_page}
        add x23, x23, #{scratch_off}
        str x19, [x23]

        ldr x21, [x23, #8]
        cbz x21, hook_a_create

        mov x0, x21
        mov x1, xzr
        mov x2, xzr
        {_mov_rva_call(RVA_OBJECT_OP_EQ)}
        cbz w0, hook_a_show

    hook_a_create:
        mov x0, xzr
        {_mov_rva_call(RVA_GUIMANAGER_INSTANCE)}
        cbz x0, hook_a_ret
        mov x24, x0

        ldr x0, [x24, #0x18]
        cbz x0, hook_a_ret
        mov x1, xzr
        {_mov_rva_call(RVA_COMP_GET_GO)}
        cbz x0, hook_a_ret
        mov x21, x0

        mov x0, x24
        mov w1, #0x40
        mov x2, xzr
        {_mov_rva_call(RVA_GUIMANAGER_GETWINDOW)}
        cbz x0, hook_a_ret

        mov x1, xzr
        {_mov_rva_call(RVA_GET_SKIP_PREFAB)}
        cbz x0, hook_a_ret

        mov x1, xzr
        {_mov_rva_call(RVA_COMP_GET_GO)}
        cbz x0, hook_a_ret

        mov x1, x0
        mov x0, x21
        mov x2, xzr
        {_mov_rva_call(RVA_NGUITOOLS_ADDCHILD)}
        cbz x0, hook_a_ret
        mov x21, x0
        str x21, [x23, #8]

    hook_a_show:
        mov x0, x21
        mov w1, #1
        mov x2, xzr
        {_mov_rva_call(RVA_GO_SETACTIVE)}

    hook_a_ret:
        ldp x23, x24, [sp, #0x30]
        ldp x21, x22, [sp, #0x20]
        ldp x19, x20, [sp, #0x10]
        ldp x29, x30, [sp], #0x40
        ret
    """
    hook_a_bytes = _asm(hooks_src, code_start)
    hook_a_vaddr = code_start
    hook_b_vaddr = hook_a_vaddr + len(hook_a_bytes)

    hook_b_src = f"""
    hook_b_body:
        ldr x0, [x19, #0x20]
        cbnz x0, hook_b_stock

        adrp x9, {scratch_page}
        add x9, x9, #{scratch_off}
        ldr x10, [x9]
        cbz x10, hook_b_ret
        ldr x11, [x9, #8]
        cbz x11, hook_b_ret

        stp x29, x30, [sp, #-0x30]!
        mov x29, sp
        stp x21, x22, [sp, #0x10]
        stp x23, x24, [sp, #0x20]

        mov x21, x10
        mov x23, x9
        mov x24, x11

        adrp x22, {cache_page}
        ldr x22, [x22, #{cache_off}]
        cbz x22, hook_b_nested_ret

        mov x0, x19
        mov x1, xzr
        {_mov_rva_call(RVA_COMP_GET_GO)}
        cmp x0, x24
        b.ne hook_b_nested_ret

        str xzr, [x23]

        mov x0, x24
        mov w1, wzr
        mov x2, xzr
        {_mov_rva_call(RVA_GO_SETACTIVE)}

        mov x0, x21
        mov x1, xzr
        {_mov_rva_call(RVA_STOP_COROUTINES)}

        mov x0, x21
        mov x1, xzr
        {_mov_rva_call(RVA_CLOSE_WITH_TWEEN)}

    hook_b_nested_ret:
        ldp x23, x24, [sp, #0x20]
        ldp x21, x22, [sp, #0x10]
        ldp x29, x30, [sp], #0x30

    hook_b_ret:
        ldp x29, x30, [sp, #0x10]
        ldp x20, x19, [sp], #0x20
        ret

    hook_b_stock:
        adrp x16, {cache_page}
        ldr x16, [x16, #{cache_off}]
        movz x17, #{b_stock_lo}
        movk x17, #{b_stock_hi}, lsl #16
        add x16, x16, x17
        ldp x29, x30, [sp, #0x10]
        ldp x20, x19, [sp], #0x20
        br x16
    """
    hook_b_bytes = _asm(hook_b_src, hook_b_vaddr)
    hook_c_vaddr = hook_b_vaddr + len(hook_b_bytes)

    hook_c_src = f"""
    hook_c_body:
        stp x29, x30, [sp, #-0x30]!
        mov x29, sp
        stp x19, x20, [sp, #0x10]
        stp x21, x22, [sp, #0x20]

        mov x19, x0
        mov x20, x1

        adrp x9, {scratch_page}
        add x9, x9, #{scratch_off}
        str xzr, [x9]
        ldr x21, [x9, #8]
        cbz x21, hook_c_tail

        adrp x22, {cache_page}
        ldr x22, [x22, #{cache_off}]
        cbz x22, hook_c_tail

        mov x0, x21
        mov x1, xzr
        mov x2, xzr
        {_mov_rva_call(RVA_OBJECT_OP_NE)}
        cbz w0, hook_c_tail

        mov x0, x21
        mov w1, wzr
        mov x2, xzr
        {_mov_rva_call(RVA_GO_SETACTIVE)}

    hook_c_tail:
        mov x0, x19
        mov x1, x20
        ldp x21, x22, [sp, #0x20]
        ldp x19, x20, [sp, #0x10]
        ldp x29, x30, [sp], #0x30
        b {replay_c_vaddr}
    """
    hook_c_bytes = _asm(hook_c_src, hook_c_vaddr)
    installer_entry_vaddr = hook_c_vaddr + len(hook_c_bytes)

    # Installer entry (called from 0xAB3368): preserves x0..x5, x19..x29, x30,
    # runs install_fn, then replays `adrp x2, #0x57e000` before returning.
    #
    # install_fn:
    #   1. Check flag_vaddr == INSTALLED_MAGIC; if already installed, return.
    #   2. Read client_base from IL2CPP_BASE_CACHE; if 0, return.
    #   3. Validate 4 prologue words at Site A (0x1787194) and Site C (0x1D24104)
    #      contain no PC-relative or branch instructions (fail closed).
    #   4. mprotect(CAVE_PAGE, 0x4000, PROT_READ|PROT_WRITE|PROT_EXEC).
    #   5. Zero SCRATCH_VADDR (16 B).
    #   6. Populate replay_a_buf & replay_c_buf (4 copied words + ldr x16,#8 +
    #      br x16 + .quad client_base + cont_rva).
    #   7. Write installed_flag = INSTALLED_MAGIC.
    #   8. __clear_cache(replay_a_vaddr, flag_vaddr + 4).
    #   9. mprotect(CAVE_PAGE, 0x4000, PROT_READ|PROT_EXEC).
    #  10. Install 4-word absolute stubs at Site A, Site B, Site C via
    #      PATCH_IL2CPP_HELPER (using stack buffers for expected & stub).
    ldr_x16_lo = INSN_LDR_X16_PC8 & 0xFFFF
    ldr_x16_hi = (INSN_LDR_X16_PC8 >> 16) & 0xFFFF
    br_x16_lo = INSN_BR_X16 & 0xFFFF
    br_x16_hi = (INSN_BR_X16 >> 16) & 0xFFFF

    installer_src = f"""
    installer_entry:
        sub sp, sp, #0x70
        stp x29, x30, [sp, #0x10]
        stp x19, x20, [sp, #0x20]
        stp x21, x22, [sp, #0x30]
        stp x23, x24, [sp, #0x40]
        stp x0, x1, [sp, #0x50]
        stp x2, x3, [sp, #0x60]
        stp x4, x5, [sp]

        bl install_fn

        ldp x4, x5, [sp]
        ldp x2, x3, [sp, #0x60]
        ldp x0, x1, [sp, #0x50]
        ldp x23, x24, [sp, #0x40]
        ldp x21, x22, [sp, #0x30]
        ldp x19, x20, [sp, #0x20]
        ldp x29, x30, [sp, #0x10]
        add sp, sp, #0x70
        adrp x2, #0x57e000
        ret

    install_fn:
        stp x29, x30, [sp, #-0x50]!
        mov x29, sp
        // [sp, #0x10..#0x20]: 16 B expected buffer on stack
        // [sp, #0x20..#0x30]: 16 B stub buffer on stack
        // [sp, #0x30..#0x50]: saved x19..x22
        stp x19, x20, [sp, #0x30]
        stp x21, x22, [sp, #0x40]

        // 1. Idempotence check
        {_adr_pair("x8", flag_vaddr)}
        ldr w9, [x8]
        movz w10, #{magic_lo}
        movk w10, #{magic_hi}, lsl #16
        cmp w9, w10
        b.eq install_done

        // 2. Read client_base
        adrp x19, {cache_page}
        ldr x19, [x19, #{cache_off}]
        cbz x19, install_done

        // 3. Validate 4 prologue words at Site A and Site C
        movz x0, #{RVA_OPEN_DIALOGUE_WINDOW & 0xFFFF}
        movk x0, #{(RVA_OPEN_DIALOGUE_WINDOW >> 16) & 0xFFFF}, lsl #16
        add x0, x19, x0
        bl check_4words
        cbz w0, install_done

        movz x0, #{RVA_ON_CLOSE_DIALOG_EVENT & 0xFFFF}
        movk x0, #{(RVA_ON_CLOSE_DIALOG_EVENT >> 16) & 0xFFFF}, lsl #16
        add x0, x19, x0
        bl check_4words
        cbz w0, install_done

        // 4. mprotect(CAVE_PAGE, 0x4000, 7)
        adrp x0, {CAVE_PAGE}
        mov x1, #0x4000
        mov w2, #7
        bl {PLT_MPROTECT}
        cbnz w0, install_done

        // 5. Zero RW scratch (g_active_dialog, g_skip_button_go)
        adrp x8, {scratch_page}
        add x8, x8, #{scratch_off}
        stp xzr, xzr, [x8]

        // Prepare LDR X16,#8 and BR X16 constants in w21, w22
        movz w21, #{ldr_x16_lo}
        movk w21, #{ldr_x16_hi}, lsl #16
        movz w22, #{br_x16_lo}
        movk w22, #{br_x16_hi}, lsl #16

        // 6a. Populate replay_a_buf
        movz x8, #{RVA_OPEN_DIALOGUE_WINDOW & 0xFFFF}
        movk x8, #{(RVA_OPEN_DIALOGUE_WINDOW >> 16) & 0xFFFF}, lsl #16
        add x8, x19, x8
        {_adr_pair("x9", replay_a_vaddr)}
        ldp x10, x11, [x8]
        stp x10, x11, [x9]
        stp w21, w22, [x9, #0x10]
        add x12, x8, #0x10
        str x12, [x9, #0x18]

        // 6b. Populate replay_c_buf
        movz x8, #{RVA_ON_CLOSE_DIALOG_EVENT & 0xFFFF}
        movk x8, #{(RVA_ON_CLOSE_DIALOG_EVENT >> 16) & 0xFFFF}, lsl #16
        add x8, x19, x8
        {_adr_pair("x9", replay_c_vaddr)}
        ldp x10, x11, [x8]
        stp x10, x11, [x9]
        stp w21, w22, [x9, #0x10]
        add x12, x8, #0x10
        str x12, [x9, #0x18]

        // 7. Mark installed_flag = INSTALLED_MAGIC
        {_adr_pair("x8", flag_vaddr)}
        movz w9, #{magic_lo}
        movk w9, #{magic_hi}, lsl #16
        str w9, [x8]

        // 8. Flush icache on replay buffers
        {_adr_pair("x0", replay_a_vaddr)}
        add x1, x0, #0x44
        bl {CLEAR_CACHE}

        // 9. Restore CAVE_PAGE to PROT_READ|PROT_EXEC (5)
        adrp x0, {CAVE_PAGE}
        mov x1, #0x4000
        mov w2, #5
        bl {PLT_MPROTECT}

        // 10a. Patch Site A (DialogGUI.OpenDialogueWindow -> hook_a_body)
        {_adr_pair("x8", replay_a_vaddr)}
        ldp x10, x11, [x8]
        stp x10, x11, [sp, #0x10]
        stp w21, w22, [sp, #0x20]
        {_adr_pair("x12", hook_a_vaddr)}
        str x12, [sp, #0x28]
        mov x0, x19
        movz w1, #{RVA_OPEN_DIALOGUE_WINDOW & 0xFFFF}
        movk w1, #{(RVA_OPEN_DIALOGUE_WINDOW >> 16) & 0xFFFF}, lsl #16
        add x2, sp, #0x10
        add x3, sp, #0x20
        mov w4, #4
        adr x5, tag_a
        bl {PATCH_IL2CPP_HELPER}

        // 10b. Patch Site B (ScenarioSkipButton + 0x60 -> hook_b_body)
        adr x8, hook_b_exp
        ldp x10, x11, [x8]
        stp x10, x11, [sp, #0x10]
        stp w21, w22, [sp, #0x20]
        {_adr_pair("x12", hook_b_vaddr)}
        str x12, [sp, #0x28]
        mov x0, x19
        movz w1, #{RVA_SKIP_BTN_HOOK & 0xFFFF}
        movk w1, #{(RVA_SKIP_BTN_HOOK >> 16) & 0xFFFF}, lsl #16
        add x2, sp, #0x10
        add x3, sp, #0x20
        mov w4, #4
        adr x5, tag_b
        bl {PATCH_IL2CPP_HELPER}

        // 10c. Patch Site C (SubSceneDialogueMgr.OnCloseDialogEvent -> hook_c_body)
        {_adr_pair("x8", replay_c_vaddr)}
        ldp x10, x11, [x8]
        stp x10, x11, [sp, #0x10]
        stp w21, w22, [sp, #0x20]
        {_adr_pair("x12", hook_c_vaddr)}
        str x12, [sp, #0x28]
        mov x0, x19
        movz w1, #{RVA_ON_CLOSE_DIALOG_EVENT & 0xFFFF}
        movk w1, #{(RVA_ON_CLOSE_DIALOG_EVENT >> 16) & 0xFFFF}, lsl #16
        add x2, sp, #0x10
        add x3, sp, #0x20
        mov w4, #4
        adr x5, tag_c
        bl {PATCH_IL2CPP_HELPER}

    install_done:
        ldp x21, x22, [sp, #0x40]
        ldp x19, x20, [sp, #0x30]
        ldp x29, x30, [sp], #0x50
        ret

    // Validate 4 words at x0 contain no branches (B/BL/B.cond/CBZ/TBZ/BR/BLR/RET),
    // ADR/ADRP, or LDR literal. Returns w0 = 1 if safe, 0 otherwise.
    check_4words:
        mov w1, #4
        movz w4, #0x1000, lsl #16
        movz w5, #0x1400, lsl #16
        movz w6, #0x3B00, lsl #16
        movz w7, #0x1800, lsl #16
    chk_loop:
        ldr w2, [x0], #4
        cbz w2, chk_fail
        // Reject ADR / ADRP: (w & 0x1F000000) == 0x10000000
        and w3, w2, #0x1F000000
        cmp w3, w4
        b.eq chk_fail
        // Reject B / BL / CBZ / CBNZ / TBZ / TBNZ / B.cond / BR / BLR / RET:
        // (w & 0x1C000000) == 0x14000000
        and w3, w2, #0x1C000000
        cmp w3, w5
        b.eq chk_fail
        // Reject LDR literal: (w & 0x3B000000) == 0x18000000
        and w3, w2, w6
        cmp w3, w7
        b.eq chk_fail
        subs w1, w1, #1
        b.ne chk_loop
        mov w0, #1
        ret
    chk_fail:
        mov w0, wzr
        ret

    .balign 4
    hook_b_exp:
        .word {HOOK_B_EXPECTED_WORDS[0]}
        .word {HOOK_B_EXPECTED_WORDS[1]}
        .word {HOOK_B_EXPECTED_WORDS[2]}
        .word {HOOK_B_EXPECTED_WORDS[3]}
    tag_a:
        .asciz "story_skip_a"
    tag_b:
        .asciz "story_skip_b"
    tag_c:
        .asciz "story_skip_c"
        .balign 4
    """
    installer_bytes = _asm(installer_src, installer_entry_vaddr)

    header_bytes = b"\x00" * 0x48  # replay_a (32B) + replay_c (32B) + flag (4B) + pad (4B)
    cave_bytes = header_bytes + hook_a_bytes + hook_b_bytes + hook_c_bytes + installer_bytes
    if len(cave_bytes) > CAVE_MAX_SIZE:
        raise RuntimeError(
            f"story_skip_button cave overflow: {len(cave_bytes)} > {CAVE_MAX_SIZE}"
        )

    hook_bl = _asm(f"bl {installer_entry_vaddr}", LATE_HOOK_SITE)
    layout = {
        "replay_a_vaddr": replay_a_vaddr,
        "replay_c_vaddr": replay_c_vaddr,
        "flag_vaddr": flag_vaddr,
        "hook_a_vaddr": hook_a_vaddr,
        "hook_b_vaddr": hook_b_vaddr,
        "hook_c_vaddr": hook_c_vaddr,
        "installer_entry_vaddr": installer_entry_vaddr,
        "cave_size": len(cave_bytes),
    }
    return hook_bl, cave_bytes, layout


@lru_cache(maxsize=1)
def _cached_cave() -> tuple[bytes, bytes, dict[str, int], str]:
    """Build and cache the cave lazily (import must not require Keystone)."""
    hook_bl, cave_bytes, layout = build_story_skip_button_cave()
    return hook_bl, cave_bytes, layout, hashlib.sha256(cave_bytes).hexdigest()


# Deterministic cave size; avoids assembling at import time.
CAVE_SIZE = 1484
# SHA-256 of the stock bytes in the dead function body replaced by the cave.
STOCK_CAVE_SHA256 = "49c2aa3be28cac20df8a000dfbb53d8e90f1c27d6c6ff03d7af3bece265fea65"


def __getattr__(name: str) -> Any:
    if name == "CAVE_SHA256":
        return _cached_cave()[3]
    if name == "INSTALLER_ENTRY_VADDR":
        return _cached_cave()[2]["installer_entry_vaddr"]
    if name == "LAYOUT":
        return _cached_cave()[2]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def apply_story_skip_button(
    buf: bytearray,
    vaddr_to_offset: Callable[[int], int] | None = None,
) -> int:
    """Apply Feature 01.11 to ``libfwt_local_server.so``. Returns 1 on patch, 0 if already applied."""
    if vaddr_to_offset is None:
        segs = read_load_segments(bytes(buf))
        def _resolve(va: int) -> int:
            return translate_vaddr(segs, va)
        vaddr_to_offset = _resolve

    cached_bl, cached_cave, _layout, _sha = _cached_cave()
    hook_off = vaddr_to_offset(LATE_HOOK_SITE)
    cave_off = vaddr_to_offset(CAVE_VADDR)
    cur_hook = bytes(buf[hook_off : hook_off + 4])
    cur_cave = bytes(buf[cave_off : cave_off + CAVE_SIZE])

    if cur_hook == cached_bl and cur_cave == cached_cave:
        return 0
    if cur_hook != LATE_HOOK_ORIGINAL:
        raise RuntimeError(
            f"story_skip_button: unexpected bytes at 0x{LATE_HOOK_SITE:x}: "
            f"{cur_hook.hex()} (expected {LATE_HOOK_ORIGINAL.hex()})"
        )
    if cur_cave != cached_cave and hashlib.sha256(cur_cave).hexdigest() != STOCK_CAVE_SHA256:
        raise RuntimeError(
            f"story_skip_button: cave region at 0x{CAVE_VADDR:x} is not stock bytes"
        )

    buf[cave_off : cave_off + CAVE_SIZE] = cached_cave
    buf[hook_off : hook_off + 4] = cached_bl
    return 1


def inspect_story_skip_button(
    so_bytes: bytes | bytearray,
    vaddr_to_offset: Callable[[int], int] | None = None,
) -> tuple[bool, str]:
    """Independently verify Feature 01.11 in ``libfwt_local_server.so``."""
    if vaddr_to_offset is None:
        segs = read_load_segments(bytes(so_bytes))
        def _resolve(va: int) -> int:
            return translate_vaddr(segs, va)
        vaddr_to_offset = _resolve

    cached_bl, cached_cave, _layout, _sha = _cached_cave()
    hook_off = vaddr_to_offset(LATE_HOOK_SITE)
    cave_off = vaddr_to_offset(CAVE_VADDR)
    cur_hook = bytes(so_bytes[hook_off : hook_off + 4])
    cur_cave = bytes(so_bytes[cave_off : cave_off + CAVE_SIZE])

    if cur_hook == cached_bl and cur_cave == cached_cave:
        return True, f"story_skip_button active ({CAVE_SIZE} B @ 0x{CAVE_VADDR:X})"
    if cur_hook == LATE_HOOK_ORIGINAL:
        return False, "stock"
    return False, f"unexpected bytes at 0x{LATE_HOOK_SITE:X}: {cur_hook.hex()}"


__all__ = [
    "CAVE_END",
    "CAVE_MAX_SIZE",
    "CAVE_PAGE",
    "CAVE_SHA256",  # noqa: F822 - provided lazily by __getattr__
    "CAVE_SIZE",
    "CAVE_VADDR",
    "HOOK_B_EXPECTED_WORDS",
    "INSTALLED_MAGIC",
    "INSTALLER_ENTRY_VADDR",  # noqa: F822 - provided lazily by __getattr__
    "LATE_HOOK_ORIGINAL",
    "LATE_HOOK_SITE",
    "LAYOUT",  # noqa: F822 - provided lazily by __getattr__
    "SCRATCH_SIZE",
    "SCRATCH_VADDR",
    "apply_story_skip_button",
    "build_story_skip_button_cave",
    "inspect_story_skip_button",
]
