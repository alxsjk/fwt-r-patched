"""Guild Raid Mercenary Gem Bridge (Feature 07.14: --guild-raid-mercenary-gems).

In stock FWT 0.682, ``GameRule.CreateDummyInventoryCreature`` assigns each
cloned mercenary equipment row a synthetic **negative** ``equip_idx`` derived
from ``GameRule.localInstanceID`` (``+0xF0``), overwriting the original server
positive ``EquipmentInfo.equip_idx`` (``+0x10``). When battle or menu stat
calculators subsequently query
``InventoryGemsManager.GetBonusAttributes(long equipIdx)`` (0.682 RVA
``0x1EF0168``), the negative synthetic ID misses ``m_equipGems`` and returns
``EmptyGemAttributes``, zeroing all 9 gem stats on the Guild Raid
self-mercenary (including MP when paired with ``12.07 --mp-gem-bonus``).

This post-Covault client patch chains into the unused epilogue word
``0xAB3364`` (``add x1, x1, #0xeb7`` -> ``bl 0xB3BD7C``) in
``finalize_covault_code_permissions_after_startup`` and allocates 1,372 bytes
inside the free ``AbstractManglingParser::parseFunctionType`` region
(``0xB3BC10..0xB3C220``, 1,552 B):

- ``0xB3BC10..0xB3BCBC`` (172 B): ``hook_a_body`` — capture stub entered from
  ``0x16041B4`` (displacing ``0x16041B4..0x16041C0`` ending at
  ``str x8, [x21, #0x10]``, resuming at ``0x16041C4`` so the PC-relative ``bl``
  following ``0x16041C0`` stays untouched). Reads original
  ``EquipmentInfo.equip_idx`` at ``[x21, #0x10]`` before replaying the 4
  displaced words via ``replay_a_buf``, then reads the newly written synthetic
  ID at ``[x21, #0x10]``. When ``original > 0`` (server ``equip_idx`` starts at
  ``1``; ``0`` is uninitialized and ``-1`` is empty) and ``synthetic < 0``,
  appends ``{synthetic, original}`` to the 128-slot ring buffer at
  ``0xBE6338..0xBE6B38`` using the monotonic 8-byte cursor at
  ``0xBE6B38..0xBE6B40`` (overwriting the oldest slot on wraparound), restores
  all live registers, and continues at ``client_base + 0x16041C4``. Fails
  closed (still replaying the 4 displaced words) if ``x21`` or the side-table
  pointer is null.
- ``0xB3BCBC..0xB3BD3C`` (128 B): ``hook_b_body`` — remap stub entered from
  ``InventoryGemsManager.GetBonusAttributes(long equipIdx)`` (``0x1EF0168``).
  When ``x1 < 0``, scans the live window of up to 128 ring-buffer entries
  newest-to-oldest; on a hit with a strictly positive stored original index,
  replaces ``x1`` with that original index; on a miss or non-negative ``x1``,
  leaves ``x1`` untouched. Tail-jumps to ``replay_b_buf`` to execute the 4
  displaced prologue words and resume at ``client_base + 0x1EF0178``.
- ``0xB3BD40..0xB3BD7C`` (60 B, strictly below the 16 KB boundary ``0xB3C000``
  so all runtime-modified bytes ``0xB3BC10..0xB3BD7C`` stay on single 16 KB page
  ``0xB38000``):
  - ``0xB3BD40..0xB3BD54`` (20 B): ``replay_a_buf`` (4 copied Hook A words +
    ``ret``).
  - ``0xB3BD58..0xB3BD78`` (32 B): ``replay_b_buf`` (4 copied Hook B prologue
    words + ``ldr x16, #8 ; br x16 ; .quad client_base + 0x1EF0178``).
  - ``0xB3BD78..0xB3BD7C`` (4 B): ``installed_flag`` (``0`` -> ``0x47524D47``
    ``"GRMG"`` once both hooks succeed).
- ``0xB3BD7C..0xB3C16C`` (1,008 B, read-only): ``installer_entry``,
  ``install_mercenary_gems``, ``check_words_common``, ``emit_mov64``,
  ``const_pool``, and hook names. Reads and structurally validates both 4-word
  client sites at boot (exact 0.682 bytes are NOT DETERMINED on disk because
  ``libil2cpp.so`` is Covault-encrypted), flips 16 KB page ``0xB38000`` RWX via
  ``mprotect`` PLT ``0xB476D0``, zeroes the RW side table + cursor
  (``0xBE6338..0xBE6B40``), populates both replay buffers, patches the 5
  ASLR-resolved ``movz/movk`` slots in ``hook_a_body`` and ``hook_b_body``,
  flushes icache via ``__clear_cache`` (``0xB41794``), installs both 4-word
  absolute stubs via ``PATCH_IL2CPP_HELPER`` (``0xAB575C``), marks
  ``installed_flag``, and restores ``PROT_READ | PROT_EXEC``.

RW scratch ``0xBE6338..0xBE6B40`` (2,056 B) sits immediately after
``sione_awakening_scratch`` (``0xBE62D8..0xBE6338``) inside the loader-mapped
tail page of ``LOAD[4]`` (``p_vaddr=0xBE2CB0, p_memsz=0x35B8, end=0xBE6268``,
mapped RW through ``0xBE7000`` on 4 KB kernels and ``0xBE8000`` on 16 KB
kernels, leaving 1,216 B before ``0xBE7000``). Following ``07.10
guild_raid_skill_turn_gate``, this patch intentionally leaves ``LOAD[4].p_memsz``
untouched so ``core/alex_awakening.py``'s exact ``p_vaddr + p_memsz == 0xBE6268``
guard stays satisfied in combined builds.
"""
from __future__ import annotations

import hashlib
import struct
from collections.abc import Callable
from functools import partial

from core.elf_mapping import read_load_segments, translate_vaddr

# Cave layout inside AbstractManglingParser::parseFunctionType (0xB3BC10..0xB3C220)
CAVE_VADDR = 0xB3BC10
HOOK_A_BODY_VADDR = CAVE_VADDR  # 0xB3BC10
HOOK_A_BODY_SIZE = 172
HOOK_B_BODY_VADDR = HOOK_A_BODY_VADDR + HOOK_A_BODY_SIZE  # 0xB3BCBC
HOOK_B_BODY_SIZE = 128
REPLAY_A_VADDR = 0xB3BD40
REPLAY_A_SIZE = 20  # 4 displaced words + ret
REPLAY_B_VADDR = 0xB3BD58
REPLAY_B_SIZE = 32  # 4 displaced words + ldr x16, #8 + br x16 + .quad cont
FLAG_VADDR = 0xB3BD78
FLAG_SIZE = 4
INSTALLER_ENTRY_VADDR = 0xB3BD7C
INSTALL_FN_VADDR = 0xB3BDA0
INSTALLED_MAGIC = 0x47524D47  # "GRMG"

# Patched movz/movk slot offsets relative to CAVE_VADDR
HOOK_A_REPLAY_SLOT_OFFSET = 0x20  # 0xB3BC30 (4x movz/movk x16)
HOOK_A_TABLE_SLOT_OFFSET = 0x54   # 0xB3BC64 (4x movz/movk x11)
HOOK_A_CONT_SLOT_OFFSET = 0x80    # 0xB3BC90 (4x movz/movk x16)
HOOK_B_TABLE_SLOT_OFFSET = 0xB4   # 0xB3BCC4 (4x movz/movk x9)
HOOK_B_REPLAY_SLOT_OFFSET = 0x110  # 0xB3BD20 (4x movz/movk x16)

# Post-Covault epilogue hook in finalize_covault_code_permissions_after_startup
LATE_HOOK_SITE = 0xAB3364
LATE_HOOK_ORIGINAL = bytes.fromhex("21dc3a91")  # add x1, x1, #0xeb7

# Server ELF globals & helpers (reference libfwt_local_server.so 03ec76a1...)
IL2CPP_BASE_CACHE = 0xBE3798
PATCH_IL2CPP_HELPER = 0xAB575C  # patch_words(base, rva, expected, stub, count, name)
PLT_MPROTECT = 0xB476D0         # mprotect PLT (GOT 0xBDE120)
CLEAR_CACHE = 0xB41794          # __clear_cache(start, end)

# Writable RW tail side table (immediately after sione_awakening_scratch 0xBE62D8..0xBE6338)
SIDE_TABLE_VADDR = 0xBE6338
SIDE_TABLE_CAPACITY = 128
SIDE_TABLE_ENTRY_SIZE = 16  # {int64 key = synthetic_id, int64 value = original_equip_idx}
SIDE_TABLE_SIZE = SIDE_TABLE_CAPACITY * SIDE_TABLE_ENTRY_SIZE  # 0x800 (0xBE6338..0xBE6B38)
SIDE_TABLE_CURSOR_VADDR = SIDE_TABLE_VADDR + SIDE_TABLE_SIZE   # 0xBE6B38
SIDE_TABLE_CURSOR_SIZE = 8                                     # 0xBE6B38..0xBE6B40
SCRATCH_VADDR = SIDE_TABLE_VADDR                               # 0xBE6338
SCRATCH_SIZE = SIDE_TABLE_SIZE + SIDE_TABLE_CURSOR_SIZE        # 0x808 (0xBE6338..0xBE6B40)

# Authoritative 0.682 client RVAs & field offsets (0.682 dump/dump.cs):
# - GameRule.CreateDummyInventoryCreature overloads (dump.cs:391710..391717):
#   0x1603BA8, 0x1603CDC, 0x16043E4. Capture site inside 0x1603CDC overload:
#   0x16041C0 is `str x8, [x21, #0x10]` overwriting EquipmentInfo.equip_idx (+0x10,
#   dump.cs:605969) with the synthetic negative ID from GameRule.localInstanceID (+0xF0,
#   dump.cs:390635). Displace 0x16041B4..0x16041C0 and resume at 0x16041C4 so the
#   PC-relative instruction following 0x16041C0 is never relocated.
RVA_CAPTURE_SITE = 0x16041B4
RVA_CAPTURE_STR = 0x16041C0
RVA_CAPTURE_CONT = 0x16041C4
# - InventoryGemsManager.GetBonusAttributes(long equipIdx) (dump.cs:505978): RVA 0x1EF0168.
#   Exact 0.682 prologue bytes are NOT DETERMINED at build time (Covault-encrypted on disk);
#   the runtime installer reads and structurally validates the 4 prologue words and resumes
#   at 0x1EF0178.
RVA_GET_BONUS_ATTRS = 0x1EF0168
RVA_GET_BONUS_ATTRS_CONT = 0x1EF0178
# - EquipmentInfo.equip_idx (long, dump.cs:605969): +0x10 (server IDs start at 1, > 0).
OFF_EQUIP_INFO_IDX = 0x10
CAPTURE_STR_WORD = 0xF9000AA8  # str x8, [x21, #0x10]

CAVE_BYTES = bytes.fromhex(
    "fd7bbca9e92b01a9eb3302a9f11b00f9f0031faa550000b4b00a40f9f01f00f9100080d21000a0f2"
    "1000c0f21000e0f2900200b400023fd6550200b4e91f40f93f0100f1ed010054aa0a40f95f0100f1"
    "8a0100540b0080d20b00a0f20b00c0f20b00e0f2eb0000b46c0144f991050091710104f98c194092"
    "71110c8b2a2600a9100080d21000a0f21000c0f21000e0f2f11b40f9eb3342a9e92b41a9fd7bc4a8"
    "500000b400021fd6c0035fd63f0000f10a030054090080d20900a0f20900c0f20900e0f2690200b4"
    "2a0144f92a0200b40b1080d25f010beb6b818a9a4a0500d14c1940922c110c8b8d3940a9bf0101eb"
    "a00000544a0500d16b0500f121ffff5404000014df0100f14d000054e1030eaa100080d21000a0f2"
    "1000c0f21000e0f2500000b400021fd6c0035fd61f2003d500000000000000000000000000000000"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000fd7bbda9e00701a9e20f02a906000094e20f42a9e00741a9fd7bc3a821dc3a91c0035fd6"
    "ff0302d1fd7b03a9f35304a9f55b05a9f76306a9f96b07a9991a0010f7fdff10e80240b9291c0018"
    "1f01096be01100544805009013cd43f9931100b4883688d2082ca0f27402088b882640a9e82701a9"
    "e81f40b9290b40b91f01096b61100054e04300912100805288000094e00f0034082d80d2e83da0f2"
    "7602088bc82640a9e82702a9e0830091e1031f2a7f000094c00e0034ed830091ec031faa2ec34129"
    "311740b9a8796cb809010e0a3f01106b400300543f01116b00030054292b43290b01090a7f010a6b"
    "800200546c010035292b44290b01090a7f010a6be0010054291b40b92a2b40b90b01090a7f010a6b"
    "400100545d00001429ab45290b01090a7f010a6ba000005429ab46290b01090a7f010a6ba10a0054"
    "8c0500919f1100f12bfcff5475eaff10b5c67292e00315aa010088d2e2008052fe2d009460090035"
    "5a0500f05ae30c91e8031aaa091080521f7d81a829050071c1ffff541f0100f908f2ff10e92b41a9"
    "092900a9293f40b9091100b928f2ff10e92b42a9092900a9290340f9ca420091092901a920e8ff10"
    "81f0ff10020280526400009440e9ff10e1031aaa620180526000009420eaff108142009102028052"
    "5c00009440ebff10e1031aaa2201805258000094a0edff1041efff100202805254000094a0e4ff10"
    "c1efff1004160094280340f929e4ff10e82700a9e00313aa8102134be2430091e303009184008052"
    "250d0010ece5fd97f803002af8010034280340f909e8ff10e82700a9e00313aac102134be2830091"
    "e303009184008052250c0010e0e5fd97f803002a78000034080b0018e80200b9e00315aa010088d2"
    "a2008052b52d0094e003182a02000014e0031f2af96b47a9f76346a9f55b45a9f35344a9fd7b43a9"
    "ff030291c0035fd6ec031faa08786cb8880400341f05003140040054090906120a80a2523f010a6b"
    "c0030054091108120a00a2523f010a6b400300540a60a75209010a0a0a00a3523f010a6ba0020054"
    "e10100340a40a1524a111b3209010a0a0a00a1524a111b323f010a6ba00100540ae0a3524a111b32"
    "09010a0a0a20a2524a111b323f010a6bc00000548c0500919f1100f1cbfbff5420008052c0035fd6"
    "e0031f2ac0035fd60950ba522901022a2a3c001229150a2a094400b80954be522901022a6b008052"
    "21fc50d32a3c00122c150a2a0c4400b8290148116b05007141ffff54c0035fd65000005800021fd6"
    "a80a00f9e00340ffe00300a9e003006dff0380fffd030091e00ff0ffe00f10f8ff0300d1e0ffe0ff"
    "e00300aae003c0ffe00300f9c0035fd6474d52476d6572635f67656d735f6361700000006d657263"
    "5f67656d735f6d6170000000"
)
CAVE_SIZE = len(CAVE_BYTES)
CAVE_ORIGINAL_SHA256 = "771f1511cf5c5528899e5f6c6603462fb477007a4e7dca20781b28b993fe7a1e"

CAVES: tuple[tuple[int, bytes, str], ...] = (
    (CAVE_VADDR, CAVE_BYTES, CAVE_ORIGINAL_SHA256),
)
HOOKS: tuple[tuple[int, bytes, int], ...] = (
    (LATE_HOOK_SITE, LATE_HOOK_ORIGINAL, INSTALLER_ENTRY_VADDR),
)


def build_guild_raid_mercenary_gems_cave() -> bytes:
    """Assemble the complete 1,372-byte Guild Raid mercenary gem bridge cave with Keystone."""
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    il2cpp_page = IL2CPP_BASE_CACHE & ~0xFFF
    il2cpp_off = IL2CPP_BASE_CACHE & 0xFFF
    tbl_page = SIDE_TABLE_VADDR & ~0xFFF
    tbl_off = SIDE_TABLE_VADDR & 0xFFF

    source = f"""
hook_a_body:
    // Hook A: GameRule.CreateDummyInventoryCreature capture at 0x16041B4..0x16041C0.
    // Preserve x29, x30, x9..x12, x17 on a 16-byte aligned 0x40-byte frame;
    // [sp, #0x38] saves original EquipmentInfo.equip_idx (+0x10) across replay_a_buf.
    stp x29, x30, [sp, #-0x40]!
    stp x9, x10, [sp, #0x10]
    stp x11, x12, [sp, #0x20]
    str x17, [sp, #0x30]

    // Read original [x21, #0x10] before the displaced store overwrites it.
    mov x16, xzr
    cbz x21, hook_a_save_orig
    ldr x16, [x21, #{OFF_EQUIP_INFO_IDX:#x}]
hook_a_save_orig:
    str x16, [sp, #0x38]

hook_a_replay_slot:
    // Runtime replay_a_buf address (patched at boot; 0 fails closed).
    movz x16, #0x0
    movk x16, #0x0, lsl #16
    movk x16, #0x0, lsl #32
    movk x16, #0x0, lsl #48
    cbz x16, hook_a_done
    blr x16

    // Capture {{synthetic, original}} only when x21 != null, original > 0, synthetic < 0.
    // Server EquipmentInfo.equip_idx starts at 1 (> 0); 0 is uninitialized, -1 is empty.
    cbz x21, hook_a_done
    ldr x9, [sp, #0x38]
    cmp x9, #0
    b.le hook_a_done
    ldr x10, [x21, #{OFF_EQUIP_INFO_IDX:#x}]
    cmp x10, #0
    b.ge hook_a_done

hook_a_table_slot:
    // Runtime ASLR-resolved SIDE_TABLE_VADDR (0xBE6338; 0 fails closed).
    movz x11, #0x0
    movk x11, #0x0, lsl #16
    movk x11, #0x0, lsl #32
    movk x11, #0x0, lsl #48
    cbz x11, hook_a_done

    // Ring-buffer eviction: slot = cursor & 0x7F; cursor lives at table + 0x800.
    ldr x12, [x11, #{SIDE_TABLE_SIZE:#x}]
    add x17, x12, #1
    str x17, [x11, #{SIDE_TABLE_SIZE:#x}]
    and x12, x12, #{SIDE_TABLE_CAPACITY - 1:#x}
    add x17, x11, x12, lsl #4
    stp x10, x9, [x17]

hook_a_done:
hook_a_cont_slot:
    // Runtime libil2cpp_base + 0x16041C4 (patched at boot; 0 returns safely).
    movz x16, #0x0
    movk x16, #0x0, lsl #16
    movk x16, #0x0, lsl #32
    movk x16, #0x0, lsl #48
    ldr x17, [sp, #0x30]
    ldp x11, x12, [sp, #0x20]
    ldp x9, x10, [sp, #0x10]
    ldp x29, x30, [sp], #0x40
    cbz x16, hook_a_fail_ret
    br x16
hook_a_fail_ret:
    ret

hook_b_body:
    // Hook B: InventoryGemsManager.GetBonusAttributes(x0=this, x1=equipIdx, x2=method).
    // Fast path: non-negative equipIdx (>= 0) skips table scan.
    cmp x1, #0
    b.ge hook_b_replay

hook_b_table_slot:
    // Runtime ASLR-resolved SIDE_TABLE_VADDR (0xBE6338; 0 fails closed).
    movz x9, #0x0
    movk x9, #0x0, lsl #16
    movk x9, #0x0, lsl #32
    movk x9, #0x0, lsl #48
    cbz x9, hook_b_replay

    // Empty table check on monotonic cursor at table + 0x800.
    ldr x10, [x9, #{SIDE_TABLE_SIZE:#x}]
    cbz x10, hook_b_replay

    // Scan min(cursor, 128) entries newest-to-oldest starting at cursor - 1.
    mov x11, #{SIDE_TABLE_CAPACITY}
    cmp x10, x11
    csel x11, x11, x10, hi
    sub x10, x10, #1

hook_b_loop:
    and x12, x10, #{SIDE_TABLE_CAPACITY - 1:#x}
    add x12, x9, x12, lsl #4
    ldp x13, x14, [x12]
    cmp x13, x1
    b.eq hook_b_hit
    sub x10, x10, #1
    subs x11, x11, #1
    b.ne hook_b_loop
    b hook_b_replay

hook_b_hit:
    // Only remap to a strictly positive stored original equip_idx.
    cmp x14, #0
    b.le hook_b_replay
    mov x1, x14

hook_b_replay:
hook_b_replay_slot:
    // Runtime replay_b_buf address (patched at boot; 0 returns safely).
    movz x16, #0x0
    movk x16, #0x0, lsl #16
    movk x16, #0x0, lsl #32
    movk x16, #0x0, lsl #48
    cbz x16, hook_b_fail_ret
    br x16
hook_b_fail_ret:
    ret

    nop
replay_a_buf:
    .word 0
    .word 0
    .word 0
    .word 0
    .word 0
    .word 0
replay_b_buf:
    .word 0
    .word 0
    .word 0
    .word 0
    .word 0
    .word 0
    .word 0
    .word 0
replay_end:
installed_flag:
    .word 0

installer_entry:
    // Hooked from 0xAB3364 (add x1, x1, #0xeb7): preserve live x0..x3 for __android_log_print.
    stp x29, x30, [sp, #-0x30]!
    stp x0, x1, [sp, #0x10]
    stp x2, x3, [sp, #0x20]
    bl install_mercenary_gems
    ldp x2, x3, [sp, #0x20]
    ldp x0, x1, [sp, #0x10]
    ldp x29, x30, [sp], #0x30
    add x1, x1, #0xeb7
    ret

install_mercenary_gems:
    sub sp, sp, #0x80
    stp x29, x30, [sp, #0x30]
    stp x19, x20, [sp, #0x40]
    stp x21, x22, [sp, #0x50]
    stp x23, x24, [sp, #0x60]
    stp x25, x26, [sp, #0x70]

    // 1. Idempotence guard: skip if both hooks are already installed.
    adr x25, const_pool
    adr x23, installed_flag
    ldr w8, [x23]
    ldr w9, const_magic
    cmp w8, w9
    b.eq inst_ret_zero

    // 2. Read cached libil2cpp.so base (0xBE3798); bail out if zero.
    adrp x8, {il2cpp_page:#x}
    ldr x19, [x8, #{il2cpp_off:#x}]
    cbz x19, inst_ret_zero

    // 3. Copy Hook A's 4 words at libil2cpp_base + 0x16041B4 onto [sp, #0x10..0x1F].
    movz x8, #{RVA_CAPTURE_SITE & 0xFFFF:#x}
    movk x8, #{(RVA_CAPTURE_SITE >> 16) & 0xFFFF:#x}, lsl #16
    add x20, x19, x8
    ldp x8, x9, [x20]
    stp x8, x9, [sp, #0x10]

    // Validate Hook A word 3 == str x8, [x21, #0x10] (0xF9000AA8) and no PC-rel/SP ops.
    ldr w8, [sp, #0x1c]
    ldr w9, [x25, #0x08]
    cmp w8, w9
    b.ne inst_ret_zero

    add x0, sp, #0x10
    mov w1, #1
    bl check_words_common
    cbz w0, inst_ret_zero

    // 4. Copy Hook B's 4 words at libil2cpp_base + 0x1EF0168 onto [sp, #0x20..0x2F].
    movz x8, #{RVA_GET_BONUS_ATTRS & 0xFFFF:#x}
    movk x8, #{(RVA_GET_BONUS_ATTRS >> 16) & 0xFFFF:#x}, lsl #16
    add x22, x19, x8
    ldp x8, x9, [x22]
    stp x8, x9, [sp, #0x20]

    // Validate Hook B: no PC-rel/branch words and valid AArch64 prologue structure.
    add x0, sp, #0x20
    mov w1, wzr
    bl check_words_common
    cbz w0, inst_ret_zero

    add x13, sp, #0x20
    mov x12, xzr
    ldp w14, w16, [x25, #0x0c]  // stp mask (0xFF4003E0), GP stp (0xA90003E0)
    ldr w17, [x25, #0x14]       // FP stp (0x6D0003E0)
check_b_loop:
    ldr w8, [x13, x12, lsl #2]
    and w9, w8, w14
    cmp w9, w16
    b.eq check_b_next
    cmp w9, w17
    b.eq check_b_next
    // add x29, sp, #imm: (w & 0xFF8003FF) == 0x910003FD
    ldp w9, w10, [x25, #0x18]
    and w11, w8, w9
    cmp w11, w10
    b.eq check_b_next
    // Word 0 may also be str x.., [sp, #-N]! or sub sp, sp, #imm.
    cbnz w12, check_b_other
    ldp w9, w10, [x25, #0x20]
    and w11, w8, w9
    cmp w11, w10
    b.eq check_b_next
    ldr w9, [x25, #0x18]
    ldr w10, [x25, #0x28]
    and w11, w8, w9
    cmp w11, w10
    b.eq check_b_next
    b inst_ret_zero
check_b_other:
    // Words 1..3 may also be mov xRd, xRm or str x.., [sp, #imm].
    ldp w9, w10, [x25, #0x2c]
    and w11, w8, w9
    cmp w11, w10
    b.eq check_b_next
    ldp w9, w10, [x25, #0x34]
    and w11, w8, w9
    cmp w11, w10
    b.ne inst_ret_zero
check_b_next:
    add x12, x12, #1
    cmp x12, #4
    b.lt check_b_loop

    // 5. Flip the 16 KB page containing hook_a_body..installed_flag RWX (0xB38000).
    adr x21, hook_a_body
    and x21, x21, #0xffffffffffffc000
    mov x0, x21
    mov x1, #0x4000
    mov w2, #7
    bl {PLT_MPROTECT:#x}
    cbnz w0, inst_ret_zero

    // 6. Resolve runtime ASLR address of SIDE_TABLE_VADDR and zero all 128 entries + cursor.
    adrp x26, {tbl_page:#x}
    add x26, x26, #{tbl_off:#x}
    mov x8, x26
    mov w9, #{SIDE_TABLE_CAPACITY}
zero_tbl_loop:
    stp xzr, xzr, [x8], #16
    subs w9, w9, #1
    b.ne zero_tbl_loop
    str xzr, [x8]

    // 7. Populate replay_a_buf (4 Hook A words + ret) and replay_b_buf (4 Hook B words + abs jmp).
    adr x8, replay_a_buf
    ldp x9, x10, [sp, #0x10]
    stp x9, x10, [x8, #0x00]
    ldr w9, [x25, #0x3c]
    str w9, [x8, #0x10]

    adr x8, replay_b_buf
    ldp x9, x10, [sp, #0x20]
    stp x9, x10, [x8, #0x00]
    ldr x9, [x25, #0x00]
    add x10, x22, #0x10
    stp x9, x10, [x8, #0x10]

    // 8. Patch runtime addresses into Hook A & Hook B movz/movk slots.
    adr x0, hook_a_replay_slot
    adr x1, replay_a_buf
    mov w2, #16
    bl emit_mov64

    adr x0, hook_a_table_slot
    mov x1, x26
    mov w2, #11
    bl emit_mov64

    adr x0, hook_a_cont_slot
    add x1, x20, #0x10
    mov w2, #16
    bl emit_mov64

    adr x0, hook_b_table_slot
    mov x1, x26
    mov w2, #9
    bl emit_mov64

    adr x0, hook_b_replay_slot
    adr x1, replay_b_buf
    mov w2, #16
    bl emit_mov64

    // 9. Flush icache across hook_a_body..replay_end before installing client stubs.
    adr x0, hook_a_body
    adr x1, replay_end
    bl {CLEAR_CACHE:#x}

    // 10. Install Hook A via PATCH_IL2CPP_HELPER (0xAB575C).
    ldr x8, [x25, #0x00]
    adr x9, hook_a_body
    stp x8, x9, [sp, #0x00]
    mov x0, x19
    sub w1, w20, w19
    add x2, sp, #0x10
    mov x3, sp
    mov w4, #4
    adr x5, hook_a_name
    bl {PATCH_IL2CPP_HELPER:#x}
    mov w24, w0
    cbz w24, inst_restore_rx

    // 11. Install Hook B via PATCH_IL2CPP_HELPER (0xAB575C).
    ldr x8, [x25, #0x00]
    adr x9, hook_b_body
    stp x8, x9, [sp, #0x00]
    mov x0, x19
    sub w1, w22, w19
    add x2, sp, #0x20
    mov x3, sp
    mov w4, #4
    adr x5, hook_b_name
    bl {PATCH_IL2CPP_HELPER:#x}
    mov w24, w0
    cbz w24, inst_restore_rx

    // Mark installed only when BOTH hooks succeeded.
    ldr w8, const_magic
    str w8, [x23]

inst_restore_rx:
    mov x0, x21
    mov x1, #0x4000
    mov w2, #5
    bl {PLT_MPROTECT:#x}
    mov w0, w24
    b inst_epilogue

inst_ret_zero:
    mov w0, wzr

inst_epilogue:
    ldp x25, x26, [sp, #0x70]
    ldp x23, x24, [sp, #0x60]
    ldp x21, x22, [sp, #0x50]
    ldp x19, x20, [sp, #0x40]
    ldp x29, x30, [sp, #0x30]
    add sp, sp, #0x80
    ret

check_words_common:
    // Validate 4 words at [x0..x0+15]: reject 0, 0xFFFFFFFF, branches/ret/sys, adr/adrp,
    // ldr/ldrsw/prfm literal. When w1 != 0 also reject SP load/store and SP add/sub imm.
    mov x12, xzr
cwc_loop:
    ldr w8, [x0, x12, lsl #2]
    cbz w8, cwc_fail
    cmn w8, #1
    b.eq cwc_fail
    and w9, w8, #0x1c000000
    movz w10, #0x1400, lsl #16
    cmp w9, w10
    b.eq cwc_fail
    and w9, w8, #0x1f000000
    movz w10, #0x1000, lsl #16
    cmp w9, w10
    b.eq cwc_fail
    movz w10, #0x3b00, lsl #16
    and w9, w8, w10
    movz w10, #0x1800, lsl #16
    cmp w9, w10
    b.eq cwc_fail
    cbz w1, cwc_next
    movz w10, #0x0a00, lsl #16
    orr w10, w10, #0x03e0
    and w9, w8, w10
    movz w10, #0x0800, lsl #16
    orr w10, w10, #0x03e0
    cmp w9, w10
    b.eq cwc_fail
    movz w10, #0x1f00, lsl #16
    orr w10, w10, #0x03e0
    and w9, w8, w10
    movz w10, #0x1100, lsl #16
    orr w10, w10, #0x03e0
    cmp w9, w10
    b.eq cwc_fail
cwc_next:
    add x12, x12, #1
    cmp x12, #4
    b.lt cwc_loop
    mov w0, #1
    ret
cwc_fail:
    mov w0, wzr
    ret

emit_mov64:
    // Emit movz x<w2>, imm0; movk x<w2>, imm1, lsl #16; ... #32; ... #48 at [x0..x0+15].
    movz w9, #0xd280, lsl #16
    orr w9, w9, w2
    and w10, w1, #0xffff
    orr w9, w9, w10, lsl #5
    str w9, [x0], #4
    movz w9, #0xf2a0, lsl #16
    orr w9, w9, w2
    mov w11, #3
emit_mov64_loop:
    lsr x1, x1, #16
    and w10, w1, #0xffff
    orr w12, w9, w10, lsl #5
    str w12, [x0], #4
    add w9, w9, #0x200, lsl #12
    subs w11, w11, #1
    b.ne emit_mov64_loop
    ret

.p2align 3
const_pool:
    .word 0x58000050            // +0x00: ldr x16, .+8
    .word 0xd61f0200            // +0x04: br x16
    .word {CAPTURE_STR_WORD:#010x}  // +0x08: str x8, [x21, #0x10]
    .word 0xff4003e0            // +0x0c: stp [sp, ...] mask
    .word 0xa90003e0            // +0x10: GP 64-bit stp [sp, ...]
    .word 0x6d0003e0            // +0x14: FP 64-bit stp [sp, ...]
    .word 0xff8003ff            // +0x18: add/sub sp/x29 mask
    .word 0x910003fd            // +0x1c: add x29, sp, #imm
    .word 0xfff00fe0            // +0x20: str x.., [sp, #-N]! mask
    .word 0xf8100fe0            // +0x24: str x.., [sp, #-N]! expected
    .word 0xd10003ff            // +0x28: sub sp, sp, #imm
    .word 0xffe0ffe0            // +0x2c: mov xRd, xRm mask
    .word 0xaa0003e0            // +0x30: mov xRd, xRm expected
    .word 0xffc003e0            // +0x34: str x.., [sp, #imm] mask
    .word 0xf90003e0            // +0x38: str x.., [sp, #imm] expected
    .word 0xd65f03c0            // +0x3c: ret
const_magic:
    .word {INSTALLED_MAGIC:#010x}
hook_a_name:
    .asciz "merc_gems_cap"
    .space 2, 0
hook_b_name:
    .asciz "merc_gems_map"
    .space 2, 0
"""
    ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    encoding, _ = ks.asm(source, CAVE_VADDR)
    if encoding is None:
        raise RuntimeError(
            f"Keystone failed to assemble guild_raid_mercenary_gems cave at {CAVE_VADDR:#x}"
        )
    return bytes(encoding)


def _branch_link(source: int, target: int) -> bytes:
    diff = target - source
    if diff % 4 or not -(1 << 27) <= diff < (1 << 27):
        raise ValueError("Unsupported ARM64 branch-link distance")
    return struct.pack("<I", 0x94000000 | ((diff >> 2) & 0x03FFFFFF))


def _code_state(data: bytes | bytearray, offset: Callable[[int], int]) -> str:
    states = []
    for addr, original, target in HOOKS:
        off = offset(addr)
        current = bytes(data[off:off + 4])
        states.append(
            "stock"
            if current == original
            else "patched"
            if current == _branch_link(addr, target)
            else "invalid"
        )
    for addr, payload, digest in CAVES:
        off = offset(addr)
        current = bytes(data[off:off + len(payload)])
        states.append(
            "stock"
            if hashlib.sha256(current).hexdigest() == digest
            else "patched"
            if current == payload
            else "invalid"
        )
    if len(set(states)) != 1 or states[0] == "invalid":
        raise ValueError("Unexpected or partially patched Guild Raid mercenary gems code")
    return states[0]


def apply_guild_raid_mercenary_gems(
    buf: bytearray, offset: Callable[[int], int] | None = None
) -> int:
    """Install the post-Covault Guild Raid mercenary gem bridge if stock."""
    if offset is None:
        segments = read_load_segments(buf)
        offset = partial(translate_vaddr, segments)
    state = _code_state(buf, offset)
    if state == "patched":
        return 0
    for addr, payload, _digest in CAVES:
        off = offset(addr)
        buf[off:off + len(payload)] = payload
    for addr, _original, target in HOOKS:
        off = offset(addr)
        buf[off:off + 4] = _branch_link(addr, target)
    return len(HOOKS) + len(CAVES)


def inspect_guild_raid_mercenary_gems(
    data: bytes | bytearray, offset: Callable[[int], int] | None = None
) -> bool:
    """Verify the native hook and cave for the Guild Raid mercenary gem bridge."""
    try:
        if offset is None:
            segments = read_load_segments(data)
            offset = partial(translate_vaddr, segments)
        return _code_state(data, offset) == "patched"
    except (ValueError, IndexError, struct.error):
        return False
