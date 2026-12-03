"""MP Gem Bonus (Feature 12.07: --mp-gem-bonus, opt-in).

In stock FWT 0.682, gems grant 8 stats (HP, ATK, DEF, Crit Rate, Dodge,
Counter Rate, Hit Rate, Counter Damage) but not MP:
``StatContainer.GetMaxMPBonusConstant`` (0.682 client RVA ``0x16E4EBC``) never
queries ``InventoryGemsManager``, so ``GemAttributes._mp`` (``+0x4C``) is summed
into the struct and never consumed.

This post-Covault client hook chains into the unused epilogue word ``0xAB336C``
(``add x2, x2, #0x3fd`` -> ``bl 0xB30D98``) in
``finalize_covault_code_permissions_after_startup`` and allocates 876 bytes in
the free ``AbstractManglingParser::parseEncoding`` tail ``0xB30C88..0xB30FF4``:

- ``0xB30C88..0xB30D98`` (272 B): ``cave_body`` — replacement entry for
  ``StatContainer.GetMaxMPBonusConstant`` (no PC-relative addressing or literal
  loads). Preserves ``x19..x28``, ``d8..d10``, ``x29``, ``x30`` on a 16-byte
  aligned frame; calls the runtime replay buffer to obtain the stock float
  result; reads ``CreatureDataContainer.equipment`` (``+0xF8``) directly,
  caps the loop at ``min(max_length, 15)``, calls
  ``InventoryGemsManager.get_Instance()`` (``0x1EF3778``) once and
  ``InventoryGemsManager.GetBonusAttributes(long)`` (``0x1EF0168``) per
  non-null equipment item with ``InventoryEquipmentData._instanceId``
  (``+0x10``), adds ``GemAttributes._mp`` (``+0x4C``) when ``> 0`` (ignoring
  stock ``-1`` sentinels), and returns ``stock + gem_mp`` in ``s0``.
- ``0xB30D98..0xB30FBD`` (549 B): ``installer_entry`` +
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
- ``0xB30FD0..0xB30FF0`` (32 B): runtime ``replay_buf`` (4 copied client words
  + ``ldr x16, #8 ; br x16 ; .quad client_base + 0x16E4ECC``).
- ``0xB30FF0..0xB30FF4`` (4 B): idempotence flag (``0`` -> ``0x4D504742``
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
CAVE_BODY_SIZE = 272
INSTALLER_ENTRY_VADDR = CAVE_VADDR + CAVE_BODY_SIZE  # 0xB30D98
INSTALL_FN_VADDR = 0xB30DBC
REPLAY_ADDR_SLOT_OFFSET = 0x24  # 0xB30CAC inside cave_body (4x movz/movk x9)
IL2CPP_BASE_SLOT_OFFSET = 0x44  # 0xB30CCC inside cave_body (4x movz/movk x20)
REPLAY_VADDR = 0xB30FD0
REPLAY_SIZE = 32
FLAG_VADDR = 0xB30FF0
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

# Authoritative 0.682 client RVAs & field offsets (/home/alexbr/fwtr-decomp/dump/dump.cs):
# - StatContainer.GetMaxMPBonusConstant (dump.cs:611105): RVA 0x16E4EBC
#   Exact 0.682 prologue bytes are NOT DETERMINED at build time (Covault-encrypted on disk);
#   the runtime installer reads and structurally validates them after Covault finalizes.
RVA_GET_MAX_MP_BONUS_CONST = 0x16E4EBC
RVA_GET_MAX_MP_BONUS_CONT = RVA_GET_MAX_MP_BONUS_CONST + 0x10  # 0x16E4ECC
# - InventoryGemsManager.get_Instance() (dump.cs:505917): RVA 0x1EF3778
RVA_GEMS_MGR_GET_INSTANCE = 0x1EF3778
# - InventoryGemsManager.GetBonusAttributes(long equipIdx) (dump.cs:505978): RVA 0x1EF0168
RVA_GEMS_MGR_GET_BONUS_ATTRS = 0x1EF0168
# - CreatureDataContainer.equipment (InventoryEquipmentData[], dump.cs:452449): +0xF8
OFF_CREATURE_EQUIPMENT = 0xF8
# - IL2CPP array: max_length (uint64) +0x18, first element +0x20
OFF_ARRAY_MAX_LENGTH = 0x18
OFF_ARRAY_FIRST_ELEM = 0x20
MAX_EQUIP_SLOTS = 15  # stock GetEquipment(0..14)
# - InventoryEquipmentData._instanceId (long, dump.cs:571316): +0x10
OFF_EQUIP_INSTANCE_ID = 0x10
# - GemAttributes._mp (int, dump.cs:418147): +0x4C
OFF_GEM_ATTRS_MP = 0x4C

CAVE_BYTES = bytes.fromhex(
    "fd7bb8a9f35301a9f55b02a9f76303a9f96b04a9fb7305a9e827066dea3b00fdf30300aa09fa81d2"
    "6916a0f20900c0f20900e0f2890500b420013fd60840201e530500b4140080d21400a0f21400c0f2"
    "1400e0f2b40400b4757e40f9750400b4b60e40f9360400b4e90180d2df0209eb3681969ae0031faa"
    "09ef86d2e93da0f28902098b20013fd6000300b4f70300aa182d80d2f83da0f29802188bf9031faa"
    "ba8200913f0316eb02020054497b79f8690100b4210940f9e00317aae2031faa00033fd6c00000b4"
    "094c40b93f0100716d0000542101221e0829211e39070091f1ffff17e803271e0041201eea3b40fd"
    "e827466dfb7345a9f96b44a9f76343a9f55b42a9f35341a9fd7bc8a8c0035fd6fd7bbda9e00701a9"
    "e20f02a906000094e20f42a9e00741a9fd7bc3a842f40f91c0035fd6ff8301d1fd7b02a9f35303a9"
    "f55b04a9f76305a94f0e0010f7100010e80240b9e91d40b91f01096ba00a0054880500f013cd43f9"
    "530a00b488d789d2c82da0f27402088b882640a9e82701a9ec031faaed430091ee414129f11140b9"
    "a8796cb8090906120a80a2523f010a6b80080054091108120a00a2523f010a6b000800540a60a752"
    "09010a0a0a00a3523f010a6b6007005409010e0a3f01106b000100543f01116bc0000054ac060035"
    "e9a942290901090a3f010a6b210600548c0500919f1100f1cbfcff5435f0ff10b5c67292e00315aa"
    "010088d2e20080520e5a0094e004003596090010e82741a9c82600a96807005889420091c82601a9"
    "a0efff10e10316aa220180522400009420f0ff10e10313aa820280522000009480edff10a1080010"
    "2d420094a805005809edff10e82700a9e00313aa81d78952c12da072e2430091e303009184008052"
    "850500101412fe97f803002a78000034e8040018e80200b9e00315aa010088d2a2008052e9590094"
    "e003182a02000014e0031f2af76345a9f55b44a9f35343a9fd7b42a9ff830191c0035fd60950ba52"
    "2901022a2a3c001229150a2a094400b80954be522901022a6b00805221fc50d32a3c00122c150a2a"
    "0c4400b8290148116b05007141ffff54c0035fd61f2003d55000005800021fd6e00340ffe00300a9"
    "e003006de00ff0ffe00f10fc4247504d6d705f67656d5f626f6e7573000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000"
)
CAVE_SIZE = len(CAVE_BYTES)
CAVE_ORIGINAL_SHA256 = "539e246c74983293bbd88dbce52ab38beeabe42ca4b236fddd21e89c844913e0"

CAVES: tuple[tuple[int, bytes, str], ...] = (
    (CAVE_VADDR, CAVE_BYTES, CAVE_ORIGINAL_SHA256),
)
HOOKS: tuple[tuple[int, bytes, int], ...] = (
    (LATE_HOOK_SITE, LATE_HOOK_ORIGINAL, INSTALLER_ENTRY_VADDR),
)


def build_mp_gem_bonus_cave() -> bytes:
    """Assemble the complete 876-byte MP gem bonus cave with Keystone."""
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    page = IL2CPP_BASE_CACHE & ~0xFFF
    page_off = IL2CPP_BASE_CACHE & 0xFFF

    source = f"""
cave_entry:
    // Preserve callee-saved GP + FP registers and LR on a 16-byte aligned frame.
    // Stock StatContainer.GetMaxMPBonusConstant saves d10/d9/d8 and x28..x21.
    stp x29, x30, [sp, #-0x80]!
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    stp x25, x26, [sp, #0x40]
    stp x27, x28, [sp, #0x50]
    stp d8, d9, [sp, #0x60]
    str d10, [sp, #0x70]

    // Save dataContainer (x0); keep x0..x4 intact for the stock body call.
    mov x19, x0

replay_addr_slot:
    // Runtime replay_buf address (patched by install_mp_gem_bonus at boot).
    movz x9, #{REPLAY_VADDR & 0xFFFF:#x}
    movk x9, #{(REPLAY_VADDR >> 16) & 0xFFFF:#x}, lsl #16
    movk x9, #0x0, lsl #32
    movk x9, #0x0, lsl #48
    cbz x9, return_zero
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

    // CreatureDataContainer.equipment at +0xF8 (0.682 dump.cs:452449).
    ldr x21, [x19, #{OFF_CREATURE_EQUIPMENT:#x}]
    cbz x21, done

    // IL2CPP array max_length (uint64) at +0x18; cap at min(max_length, 15).
    ldr x22, [x21, #{OFF_ARRAY_MAX_LENGTH:#x}]
    cbz x22, done
    mov x9, #{MAX_EQUIP_SLOTS}
    cmp x22, x9
    csel x22, x9, x22, hi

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

    mov x25, xzr
    add x26, x21, #{OFF_ARRAY_FIRST_ELEM:#x}

equip_loop:
    cmp x25, x22
    b.hs done
    ldr x9, [x26, x25, lsl #3]
    cbz x9, next_equip
    // InventoryEquipmentData._instanceId at +0x10 (0.682 dump.cs:571316).
    ldr x1, [x9, #{OFF_EQUIP_INSTANCE_ID:#x}]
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
    add x25, x25, #1
    b equip_loop

return_zero:
    fmov s8, wzr

done:
    fmov s0, s8
    ldr d10, [sp, #0x70]
    ldp d8, d9, [sp, #0x60]
    ldp x27, x28, [sp, #0x50]
    ldp x25, x26, [sp, #0x40]
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x80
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
    movz w1, #{RVA_GET_MAX_MP_BONUS_CONST & 0xFFFF:#x}
    movk w1, #{(RVA_GET_MAX_MP_BONUS_CONST >> 16) & 0xFFFF:#x}, lsl #16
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
    .space 11, 0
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
    """Verify the native hook and cave for the MP gem bonus feature."""
    try:
        if offset is None:
            segments = read_load_segments(data)
            offset = partial(translate_vaddr, segments)
        return _code_state(data, offset) == "patched"
    except (ValueError, IndexError, struct.error):
        return False
