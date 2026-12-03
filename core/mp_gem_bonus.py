"""MP Gem Bonus (Feature 12.07: --mp-gem-bonus, opt-in).

In stock FWT 0.682, gems grant 8 stats (HP, ATK, DEF, Crit Rate, Dodge,
Counter Rate, Hit Rate, Counter Damage) but not MP:
``StatContainer.GetMaxMPBonusConstant`` (0.682 client RVA ``0x16E4EBC``) never
queries ``InventoryGemsManager``, so ``GemAttributes._mp`` (``+0x4C``) is summed
into the struct and never consumed.

This post-Covault client hook chains into the unused epilogue word ``0xAB336C``
(``add x2, x2, #0x3fd`` -> ``bl 0xB30DB0``) in
``finalize_covault_code_permissions_after_startup`` and allocates 884 bytes in
the free ``AbstractManglingParser::parseEncoding`` tail ``0xB30C88..0xB30FFC``:

- ``0xB30C88..0xB30DB0`` (296 B): ``cave_body`` — replacement entry for
  ``StatContainer.GetMaxMPBonusConstant`` (no PC-relative addressing or literal
  loads). Preserves ``x19..x24``, ``d8``, ``x29``, ``x30`` on a 16-byte aligned
  frame; calls the runtime replay buffer to obtain the stock float result;
  verifies the runtime type of ``dataContainer`` (``ICharDataContainer``) by
  walking ``dataContainer->klass->vtable[0..min(vtable_count, 255)-1]`` for
  ``CreatureDataContainer.GetEquipment(int)`` (0.682 RVA ``0x1F714E0``) —
  bailing immediately with the stock result for ``EmptyDataContainer``,
  ``MapObjectDataContainer``, ``NpcDataContainer``, or any other non-creature
  type without ever touching object fields; calls
  ``InventoryGemsManager.get_Instance()`` (``0x1EF3778``) once; loops
  ``i = 0..14`` dispatching the matched ``GetEquipment(dataContainer, i, method)``
  vtable entry (skipping null returns), calling
  ``InventoryGemsManager.GetBonusAttributes(long)`` (``0x1EF0168``) with
  ``InventoryEquipmentData._instanceId`` (``+0x10``), adding
  ``GemAttributes._mp`` (``+0x4C``) when ``> 0`` (ignoring stock ``-1``
  sentinels), and returning ``stock + gem_mp`` in ``s0``.
- ``0xB30DB0..0xB30FD8`` (552 B): ``installer_entry`` +
  ``install_mp_gem_bonus`` + ``emit_mov64`` + constant pool + hook name.
  Reads the 4 stock client words at ``libil2cpp_base + 0x16E4EBC`` at boot
  (exact 0.682 bytes are NOT DETERMINED at build time because ``libil2cpp.so``
  is Covault-encrypted on disk), validates their prologue structure (word 0 is
  ``str d.., [sp, #-N]!`` or ``stp [sp, ...]``; words 1..3 are ``stp [sp, ...]``;
  rejects all branches, ``ret``, ``adr``, ``adrp``, and ``ldr <literal>``),
  flips the 16 KB cave page RWX via ``mprotect`` PLT ``0xB476D0``, copies the 4
  words + absolute jump to ``client_base + 0x16E4ECC`` into the replay buffer,
  patches the runtime ``replay_buf`` and ``libil2cpp_base`` addresses into
  ``cave_body``'s ``movz/movk`` slots, flushes icache via ``__clear_cache``
  (``0xB41794``), installs the 4-word absolute stub via
  ``PATCH_IL2CPP_HELPER`` (``0xAB575C``), sets the idempotence magic, and
  restores ``PROT_READ | PROT_EXEC``.
- ``0xB30FD8..0xB30FF8`` (32 B): runtime ``replay_buf`` (4 copied client words
  + ``ldr x16, #8 ; br x16 ; .quad client_base + 0x16E4ECC``).
- ``0xB30FF8..0xB30FFC`` (4 B): idempotence flag (``0`` -> ``0x4D504742``
  ``"MPGB"`` after successful installation).
"""
from __future__ import annotations

import hashlib
import struct
from collections.abc import Callable
from functools import partial

from core.elf_mapping import read_load_segments, translate_vaddr

# Cave layout inside AbstractManglingParser::parseEncoding tail (0xB30C88..0xB3101C)
CAVE_VADDR = 0xB30C88
CAVE_BODY_SIZE = 296
INSTALLER_ENTRY_VADDR = CAVE_VADDR + CAVE_BODY_SIZE  # 0xB30DB0
INSTALL_FN_VADDR = 0xB30DD4
REPLAY_ADDR_SLOT_OFFSET = 0x18  # 0xB30CA0 inside cave_body (4x movz/movk x9)
IL2CPP_BASE_SLOT_OFFSET = 0x3C  # 0xB30CC4 inside cave_body (4x movz/movk x20)
REPLAY_VADDR = 0xB30FD8
REPLAY_SIZE = 32
FLAG_VADDR = 0xB30FF8
FLAG_SIZE = 4
INSTALLED_MAGIC = 0x4D504742  # "MPGB"

# Post-Covault epilogue hook in finalize_covault_code_permissions_after_startup
LATE_HOOK_SITE = 0xAB336C
LATE_HOOK_ORIGINAL = bytes.fromhex("42f40f91")  # add x2, x2, #0x3fd

# Server ELF globals & helpers (reference libfwt_local_server.so 03ec76a1...)
IL2CPP_BASE_CACHE = 0xBE3798
PATCH_IL2CPP_HELPER = 0xAB575C  # patch_words(base, rva, expected, stub, count, name)
PLT_MPROTECT = 0xB476D0         # mprotect PLT (GOT 0xBDE120)
CLEAR_CACHE = 0xB41794          # __clear_cache(start, end)

# Authoritative 0.682 client RVAs & field offsets (0.682 dump.cs & il2cpp.h):
# - StatContainer.GetMaxMPBonusConstant (dump.cs:611105): RVA 0x16E4EBC
#   Exact 0.682 prologue bytes are NOT DETERMINED at build time (Covault-encrypted on disk);
#   the runtime installer reads and structurally validates them after Covault finalizes.
RVA_GET_MAX_MP_BONUS_CONST = 0x16E4EBC
RVA_GET_MAX_MP_BONUS_CONT = RVA_GET_MAX_MP_BONUS_CONST + 0x10  # 0x16E4ECC
# - CreatureDataContainer.GetEquipment(int) (dump.cs:452984, Slot 146): RVA 0x1F714E0
#   Other ICharDataContainer implementers have distinct RVAs and NO `equipment` field:
#     EmptyDataContainer.GetEquipment(int)     (dump.cs:453715): RVA 0x20740E0
#     MapObjectDataContainer.GetEquipment(int) (dump.cs:454617): RVA 0x19AC134
#     NpcDataContainer.GetEquipment(int)       (dump.cs:455467): RVA 0x19E596C
#   InventoryCreatureData inherits CreatureDataContainer.GetEquipment (RVA 0x1F714E0).
RVA_CREATURE_GET_EQUIPMENT = 0x1F714E0
# - InventoryGemsManager.get_Instance() (dump.cs:505917): RVA 0x1EF3778
RVA_GEMS_MGR_GET_INSTANCE = 0x1EF3778
# - InventoryGemsManager.GetBonusAttributes(long equipIdx) (dump.cs:505978): RVA 0x1EF0168
RVA_GEMS_MGR_GET_BONUS_ATTRS = 0x1EF0168
#
# Il2CppClass layout derived from 0.682 il2cpp.h (AArch64 LP64 ABI: ptr/size_t = 8 B):
#   Il2CppType (0x10 B):
#     void* data (+0x00, 8), unsigned int bits (+0x08, 4), tail padding (+0x0C, 4)
#   Il2CppClass_1 (0xB8 B):
#     image (+0x00), gc_desc (+0x08), name (+0x10), namespaze (+0x18),
#     byval_arg (+0x20, 0x10), this_arg (+0x30, 0x10),
#     element_class (+0x40), castClass (+0x48), declaringType (+0x50), parent (+0x58),
#     generic_class (+0x60), typeDefinition (+0x68), interopData (+0x70), klass (+0x78),
#     fields (+0x80), events (+0x88), properties (+0x90), methods (+0x98),
#     nestedTypes (+0xA0), implementedInterfaces (+0xA8), interfaceOffsets (+0xB0)
#   Il2CppClass prefix before _2:
#     _1 (+0x000, 0xB8), static_fields (+0xB8, 8), rgctx_data (+0xC0, 8) => _2 at +0xC8
#   Il2CppClass_2 (0x68 B, offsets relative to _2 at +0xC8):
#     typeHierarchy (+0x00, 8), unity_user_data (+0x08, 8),
#     initializationExceptionGCHandle (+0x10, 4), cctor_started (+0x14, 4),
#     cctor_finished (+0x18, 4), [4 B align pad +0x1C..+0x1F before size_t],
#     cctor_thread (+0x20, 8), genericContainerIndex (+0x28, 4), instance_size (+0x2C, 4),
#     actualSize (+0x30, 4), element_size (+0x34, 4), native_size (+0x38, 4),
#     static_fields_size (+0x3C, 4), thread_static_fields_size (+0x40, 4),
#     thread_static_fields_offset (+0x44, 4), flags (+0x48, 4), token (+0x4C, 4),
#     method_count (+0x50, 2), property_count (+0x52, 2), field_count (+0x54, 2),
#     event_count (+0x56, 2), nested_type_count (+0x58, 2),
#     vtable_count (+0x5A, 2)  => Il2CppClass + (0xC8 + 0x5A) = +0x122,
#     interfaces_count (+0x5C, 2), interface_offsets_count (+0x5E, 2),
#     typeHierarchyDepth..bitflags2 (8 x uint8_t, +0x60..+0x67)
#   Il2CppClass.vtable:
#     starts after _2 at 0xC8 + 0x68 = +0x130 (VirtualInvokeData[255], 0x10 B/slot:
#     Il2CppMethodPointer methodPtr at +0x00, const MethodInfo* method at +0x08).
OFF_CLASS_VTABLE_COUNT = 0x122
OFF_CLASS_VTABLE = 0x130
VIRTUAL_INVOKE_DATA_SIZE = 0x10
MAX_VTABLE_SLOTS = 255
MAX_EQUIP_SLOTS = 15  # stock CreatureDataContainer.GetEquipment(0..14)
# - InventoryEquipmentData._instanceId (long, dump.cs:571316): +0x10
OFF_EQUIP_INSTANCE_ID = 0x10
# - GemAttributes._mp (int, dump.cs:418147): +0x4C
OFF_GEM_ATTRS_MP = 0x4C

CAVE_BYTES = bytes.fromhex(
    "fd7bbba9f35301a9f55b02a9f76303a9e82300fdf30300aa09fb81d26916a0f20900c0f20900e0f2"
    "e803271e090700b420013fd60840201eb30600b4140080d21400a0f21400c0f21400e0f2140600b4"
    "690240f9c90500b42a4542798a050034eb1f80525f010b6b6a818a1a159c82d2f53ea0f29502158b"
    "2bc104916c0541f89f0115eb800000544a05007181ffff541f00001476815ff8e0031faa09ef86d2"
    "e93da0f28902098b20013fd6000300b4f70300aa182d80d2f83da0f29802188bf4031f2ae00313aa"
    "e103142ae20316aaa0023fd6600100b4010840f9e00317aae2031faa00033fd6c00000b4094c40b9"
    "3f0100716d0000542101221e0829211e940600119f3e0071e3fdff540041201ee82340fdf76343a9"
    "f55b42a9f35341a9fd7bc5a8c0035fd6fd7bbda9e00701a9e20f02a906000094e20f42a9e00741a9"
    "fd7bc3a842f40f91c0035fd6ff8301d1fd7b02a9f35303a9f55b04a9f76305a90f0e001077100010"
    "e80240b9e91d40b91f01096b800a0054880500f013cd43f9330a00b488d789d2c82da0f27402088b"
    "882640a9e82701a9ec031faaed430091ee414129f11140b9a8796cb8090906120a80a2523f010a6b"
    "60080054091108120a00a2523f010a6be00700540a60a75209010a0a0a00a3523f010a6b40070054"
    "09010e0a3f01106b000100543f01116bc00000548c060035e9a942290901090a3f010a6b01060054"
    "8c0500919f1100f1cbfcff5475efff10b5c67292e00315aa010088d2e2008052085a0094c0040035"
    "16090010e82741a9c82600a92807005889420091c82601a980eeff10e10316aa2201805223000094"
    "20efff10e10313aa820280521f000094c0ecff1021080010274200946805005849ecff10e82700a9"
    "e00313aa8102134be2430091e303009184008052650500100f12fe97f803002a78000034c8040018"
    "e80200b9e00315aa010088d2a2008052e4590094e003182a02000014e0031f2af76345a9f55b44a9"
    "f35343a9fd7b42a9ff830191c0035fd60950ba522901022a2a3c001229150a2a094400b80954be52"
    "2901022a6b00805221fc50d32a3c00122c150a2a0c4400b8290148116b05007141ffff54c0035fd6"
    "5000005800021fd6e00340ffe00300a9e003006de00ff0ffe00f10fc4247504d6d705f67656d5f62"
    "6f6e7573000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000"
)
CAVE_SIZE = len(CAVE_BYTES)
CAVE_ORIGINAL_SHA256 = "41e47bcac18f1bb38c27c7aca54092d82c2ae85d8a88765fedf9fc5c92a17d12"

CAVES: tuple[tuple[int, bytes, str], ...] = (
    (CAVE_VADDR, CAVE_BYTES, CAVE_ORIGINAL_SHA256),
)
HOOKS: tuple[tuple[int, bytes, int], ...] = (
    (LATE_HOOK_SITE, LATE_HOOK_ORIGINAL, INSTALLER_ENTRY_VADDR),
)


def build_mp_gem_bonus_cave() -> bytes:
    """Assemble the complete 884-byte MP gem bonus cave with Keystone."""
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    page = IL2CPP_BASE_CACHE & ~0xFFF
    page_off = IL2CPP_BASE_CACHE & 0xFFF

    source = f"""
cave_entry:
    // Preserve callee-saved GP + FP registers used by cave_body on a 16-byte aligned frame.
    // Stock StatContainer.GetMaxMPBonusConstant saves/restores its own callee-saved set.
    stp x29, x30, [sp, #-0x50]!
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    str d8, [sp, #0x40]

    // Save dataContainer (x0); keep x0..x4 intact for the stock body call.
    mov x19, x0

replay_addr_slot:
    // Runtime replay_buf address (patched by install_mp_gem_bonus at boot).
    movz x9, #{REPLAY_VADDR & 0xFFFF:#x}
    movk x9, #{(REPLAY_VADDR >> 16) & 0xFFFF:#x}, lsl #16
    movk x9, #0x0, lsl #32
    movk x9, #0x0, lsl #48
    fmov s8, wzr
    cbz x9, done
    blr x9
    fmov s8, s0

    // Fail closed if dataContainer is null.
    cbz x19, done

il2cpp_base_slot:
    // Runtime libil2cpp.so base address (patched by install_mp_gem_bonus at boot).
    movz x20, #0x0
    movk x20, #0x0, lsl #16
    movk x20, #0x0, lsl #32
    movk x20, #0x0, lsl #48
    cbz x20, done

    // 1. klass = dataContainer->klass (+0x00); bail to stock result if null.
    ldr x9, [x19]
    cbz x9, done

    // 2. Load Il2CppClass._2.vtable_count (uint16_t at +0x122); clamp to min(count, 255).
    ldrh w10, [x9, #{OFF_CLASS_VTABLE_COUNT:#x}]
    cbz w10, done
    mov w11, #{MAX_VTABLE_SLOTS}
    cmp w10, w11
    csel w10, w11, w10, hi

    // 3. Target = libil2cpp_base + 0x1F714E0 (CreatureDataContainer.GetEquipment(int)).
    movz x21, #{RVA_CREATURE_GET_EQUIPMENT & 0xFFFF:#x}
    movk x21, #{(RVA_CREATURE_GET_EQUIPMENT >> 16) & 0xFFFF:#x}, lsl #16
    add x21, x20, x21

    // Walk klass->vtable[0..count-1] (+0x130, 16 B per VirtualInvokeData).
    // If no slot matches, bail untouched (never touch non-creature object fields).
    add x11, x9, #{OFF_CLASS_VTABLE:#x}
vtable_loop:
    ldr x12, [x11], #{VIRTUAL_INVOKE_DATA_SIZE:#x}
    cmp x12, x21
    b.eq vtable_found
    subs w10, w10, #1
    b.ne vtable_loop
    b done

vtable_found:
    // Preserve VirtualInvokeData.method (const MethodInfo*) from the matched slot.
    ldur x22, [x11, #-0x08]

    // InventoryGemsManager.get_Instance() (0.682 RVA 0x1EF3778, dump.cs:505917).
    mov x0, xzr
    movz x9, #{RVA_GEMS_MGR_GET_INSTANCE & 0xFFFF:#x}
    movk x9, #{(RVA_GEMS_MGR_GET_INSTANCE >> 16) & 0xFFFF:#x}, lsl #16
    add x9, x20, x9
    blr x9
    cbz x0, done
    mov x23, x0

    // InventoryGemsManager.GetBonusAttributes(long) (0.682 RVA 0x1EF0168, dump.cs:505978).
    movz x24, #{RVA_GEMS_MGR_GET_BONUS_ATTRS & 0xFFFF:#x}
    movk x24, #{(RVA_GEMS_MGR_GET_BONUS_ATTRS >> 16) & 0xFFFF:#x}, lsl #16
    add x24, x20, x24

    // 4. Loop i = 0..14 calling matched CreatureDataContainer.GetEquipment(x19, i, method).
    // Reuse x20 as loop counter (il2cpp_base is no longer needed).
    mov w20, wzr
equip_loop:
    mov x0, x19
    mov w1, w20
    mov x2, x22
    blr x21
    cbz x0, next_equip

    // 5. InventoryEquipmentData._instanceId at +0x10 (0.682 dump.cs:571316).
    ldr x1, [x0, #{OFF_EQUIP_INSTANCE_ID:#x}]
    mov x0, x23
    mov x2, xzr
    blr x24
    cbz x0, next_equip

    // GemAttributes._mp at +0x4C (0.682 dump.cs:418147); ignore <= 0 (-1 sentinel).
    ldr w9, [x0, #{OFF_GEM_ATTRS_MP:#x}]
    cmp w9, #0
    b.le next_equip
    scvtf s1, w9
    fadd s8, s8, s1

next_equip:
    add w20, w20, #1
    cmp w20, #{MAX_EQUIP_SLOTS}
    b.lo equip_loop

done:
    fmov s0, s8
    ldr d8, [sp, #0x40]
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x50
    ret

installer_entry:
    // Hooked from 0xAB336C (add x2, x2, #0x3fd): preserve live x0..x3 for __android_log_print.
    stp x29, x30, [sp, #-0x30]!
    stp x0, x1, [sp, #0x10]
    stp x2, x3, [sp, #0x20]
    bl install_mp_gem_bonus
    ldp x2, x3, [sp, #0x20]
    ldp x0, x1, [sp, #0x10]
    ldp x29, x30, [sp], #0x30
    add x2, x2, #0x3fd
    ret

install_mp_gem_bonus:
    sub sp, sp, #0x60
    stp x29, x30, [sp, #0x20]
    stp x19, x20, [sp, #0x30]
    stp x21, x22, [sp, #0x40]
    stp x23, x24, [sp, #0x50]

    // 1. Idempotence guard: skip if already installed.
    adr x15, const_pool
    adr x23, installed_flag
    ldr w8, [x23]
    ldr w9, [x15, #0x1c]
    cmp w8, w9
    b.eq inst_ret_zero

    // 2. Read cached libil2cpp.so base (0xBE3798); bail out if zero.
    adrp x8, {page:#x}
    ldr x19, [x8, #{page_off:#x}]
    cbz x19, inst_ret_zero

    // 3. Read the 4 words at libil2cpp_base + 0x16E4EBC onto [sp, #0x10..0x1F].
    movz x8, #{RVA_GET_MAX_MP_BONUS_CONST & 0xFFFF:#x}
    movk x8, #{(RVA_GET_MAX_MP_BONUS_CONST >> 16) & 0xFFFF:#x}, lsl #16
    add x20, x19, x8
    ldp x8, x9, [x20]
    stp x8, x9, [sp, #0x10]

    // 4. Validate prologue structure (not exact bytes).
    mov x12, xzr
    add x13, sp, #0x10
    ldp w14, w16, [x15, #0x08]  // w14 = 0xFF4003E0 (stp mask), w16 = 0xA90003E0 (GP stp)
    ldr w17, [x15, #0x10]       // w17 = 0x6D0003E0 (FP stp)
check_word_loop:
    ldr w8, [x13, x12, lsl #2]

    // Reject all branches, ret, br, blr, system instructions: (w & 0x1C000000) == 0x14000000
    and w9, w8, #0x1c000000
    movz w10, #0x1400, lsl #16
    cmp w9, w10
    b.eq inst_ret_zero

    // Reject adr / adrp: (w & 0x1F000000) == 0x10000000
    and w9, w8, #0x1f000000
    movz w10, #0x1000, lsl #16
    cmp w9, w10
    b.eq inst_ret_zero

    // Reject ldr <literal> / ldrsw <literal> / prfm: (w & 0x3B000000) == 0x18000000
    movz w10, #0x3b00, lsl #16
    and w9, w8, w10
    movz w10, #0x1800, lsl #16
    cmp w9, w10
    b.eq inst_ret_zero

    // Allow GP 64-bit stp [sp, ...] or FP 64-bit stp [sp, ...] in words 0..3.
    and w9, w8, w14
    cmp w9, w16
    b.eq check_word_next
    cmp w9, w17
    b.eq check_word_next

    // Word 0 may also be str d.., [sp, #-N]! ((w & 0xFFF00FE0) == 0xFC100FE0).
    cbnz w12, inst_ret_zero
    ldp w9, w10, [x15, #0x14]
    and w9, w8, w9
    cmp w9, w10
    b.ne inst_ret_zero

check_word_next:
    add x12, x12, #1
    cmp x12, #4
    b.lt check_word_loop

    // 5. Make the 16 KB cave page RWX via mprotect PLT (0xB476D0).
    adr x21, cave_entry
    and x21, x21, #0xffffffffffffc000
    mov x0, x21
    mov x1, #0x4000
    mov w2, #7
    bl {PLT_MPROTECT:#x}
    cbnz w0, inst_ret_zero

    // 6. Populate replay_buf: 4 copied words + ldr x16, #8; br x16; .quad rva+0x10.
    adr x22, replay_buf
    ldp x8, x9, [sp, #0x10]
    stp x8, x9, [x22, #0x00]
    ldr x8, const_pool
    add x9, x20, #0x10
    stp x8, x9, [x22, #0x10]

    // 7. Patch runtime replay_buf and libil2cpp.so base into cave_body movz/movk slots.
    adr x0, replay_addr_slot
    mov x1, x22
    mov w2, #9
    bl emit_mov64

    adr x0, il2cpp_base_slot
    mov x1, x19
    mov w2, #20
    bl emit_mov64

    // 8. Flush icache for cave_body..replay_end before installing client stub.
    adr x0, cave_entry
    adr x1, replay_end
    bl {CLEAR_CACHE:#x}

    // 9. Build 4-word absolute stub on stack and install via PATCH_IL2CPP_HELPER (0xAB575C).
    ldr x8, const_pool
    adr x9, cave_entry
    stp x8, x9, [sp, #0x00]

    mov x0, x19
    sub w1, w20, w19
    add x2, sp, #0x10
    mov x3, sp
    mov w4, #4
    adr x5, hook_name
    bl {PATCH_IL2CPP_HELPER:#x}
    mov w24, w0
    cbz w24, inst_restore_rx

    // Mark installed only when PATCH_IL2CPP_HELPER succeeded.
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
    ldp x23, x24, [sp, #0x50]
    ldp x21, x22, [sp, #0x40]
    ldp x19, x20, [sp, #0x30]
    ldp x29, x30, [sp, #0x20]
    add sp, sp, #0x60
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
    .word 0x58000050            // ldr x16, .+8
    .word 0xd61f0200            // br x16
    .word 0xff4003e0            // stp [sp, ...] mask (signed offset or pre-index)
    .word 0xa90003e0            // GP 64-bit stp [sp, ...]
    .word 0x6d0003e0            // FP 64-bit stp [sp, ...]
    .word 0xfff00fe0            // str d.., [sp, #-N]! mask
    .word 0xfc100fe0            // str d.., [sp, #-N]! expected
const_magic:
    .word {INSTALLED_MAGIC:#010x}
hook_name:
    .asciz "mp_gem_bonus"
    .space 3, 0
replay_buf:
    .space {REPLAY_SIZE}, 0
replay_end:
installed_flag:
    .word 0
"""
    ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    encoding, _ = ks.asm(source, CAVE_VADDR)
    if encoding is None:
        raise RuntimeError(f"Keystone failed to assemble mp_gem_bonus cave at {CAVE_VADDR:#x}")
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
        raise ValueError("Unexpected or partially patched MP gem bonus code")
    return states[0]


def apply_mp_gem_bonus(
    buf: bytearray, offset: Callable[[int], int] | None = None
) -> int:
    """Install the post-Covault MP gem bonus client hook if stock."""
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


def inspect_mp_gem_bonus(
    data: bytes | bytearray, offset: Callable[[int], int] | None = None
) -> bool:
    """Verify the native hook and cave for the MP gem bonus feature.

    Invariant: ``CAVE_BYTES`` must type-check ``dataContainer`` (``ICharDataContainer``)
    via ``klass->vtable`` (``Il2CppClass._2.vtable_count`` at ``+0x122`` clamped to
    ``min(count, 255)``, ``Il2CppClass.vtable`` at ``+0x130``) for
    ``CreatureDataContainer.GetEquipment(int)`` (0.682 RVA ``0x1F714E0``) and dispatch
    through that vtable slot rather than reading ``+0xF8`` directly, because
    ``EmptyDataContainer``, ``MapObjectDataContainer``, and ``NpcDataContainer`` do
    not define ``equipment`` and would otherwise fault on non-hero battle units.
    """
    try:
        if offset is None:
            segments = read_load_segments(data)
            offset = partial(translate_vaddr, segments)
        return _code_state(data, offset) == "patched"
    except (ValueError, IndexError, struct.error):
        return False
