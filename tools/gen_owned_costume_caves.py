"""Experimental ARM64 branches for inspecting owned-costume package behavior.

Not integrated into the patcher. Candidate cave addresses are unverified: do not
install without dead-code, hash, CFI, and device validation.
"""
from __future__ import annotations

from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

CAVES = (0xB2A3AC, 0xB2A4AC)
HOOKS = (0x9846A8, 0x9846B8)
MAX_FILTER_CAVE = 0xB358C0
MAX_FILTER_HOOK = 0x987C50


def generate_max_filter() -> bytes:
    """Generate the 02.08 helper cave skipping costumes with upgrade_costume >= 5."""
    upg_lo = int.from_bytes(b"upgrade_", "little")
    upg_hi = int.from_bytes(b"costume\x00", "little")

    def _mov64(reg: str, val: int) -> str:
        parts = [f"movz {reg}, #{val & 0xFFFF:#x}"]
        for shift in (16, 32, 48):
            chunk = (val >> shift) & 0xFFFF
            if chunk:
                parts.append(f"movk {reg}, #{chunk:#x}, lsl #{shift}")
        return "\n        ".join(parts)

    code = f"""
        sub sp, sp, #0x60
        stp x29, x30, [sp, #0x50]
        stp x0, x1, [sp, #0x00]
        stp x2, x8, [sp, #0x10]
        add x29, sp, #0x50

        add x12, sp, #0x20
        str xzr, [x12]
        str xzr, [x12, #8]
        str xzr, [x12, #16]
        mov w9, #0x1e
        strb w9, [x12]
        {_mov64('x10', upg_lo)}
        stur x10, [x12, #1]
        {_mov64('x11', upg_hi)}
        stur x11, [x12, #9]

        add x1, sp, #0x20
        mov x2, xzr
        bl 0x7e08b8
        cmp x0, #5
        b.lt not_maxed

        ldp x2, x8, [sp, #0x10]
        str xzr, [x8]
        str xzr, [x8, #8]
        str xzr, [x8, #16]
        ldp x29, x30, [sp, #0x50]
        add sp, sp, #0x60
        ret

    not_maxed:
        ldp x0, x1, [sp, #0x00]
        ldp x2, x8, [sp, #0x10]
        ldp x29, x30, [sp, #0x50]
        add sp, sp, #0x60
        b 0x7e3f74
    """
    blob = _assemble(code, MAX_FILTER_CAVE)
    if len(blob) > 0x404:
        raise ValueError("02.08 max-filter cave exceeds budget")
    return blob


def _context(eligible: bool, address: int) -> str:
    # Scratch x13-x17 only; neither x8 (string flags) nor x9/x11/x12 is touched.
    # Require both return sites and a five-byte libc++ short shop-code string.
    save = """
    cave_entry:
        sub sp, sp, #0x30
        stp x13, x14, [sp]
        stp x15, x16, [sp, #0x10]
        str x17, [sp, #0x20]
        mrs x17, nzcv
    """
    prefix = f"""
        ldr x13, [x29, #8]
        adr x14, cave_entry
        movz x16, #{(address - 0x98461C) & 0xffff}
        movk x16, #{(address - 0x98461C) >> 16}, lsl #16
        sub x14, x14, x16
        cmp x13, x14
        b.ne stock
        ldr x15, [x29]
    """ if eligible else "mov x15, x29\n"
    context = f"""
        ldr x13, [x15, #8]
        adr x14, cave_entry
        movz x16, #{(address - 0x990C80) & 0xffff}
        movk x16, #{(address - 0x990C80) >> 16}, lsl #16
        sub x14, x14, x16
        cmp x13, x14
        b.ne stock
        ldr x15, [x15]
        sub x15, x15, #0x88
        ldrb w13, [x15]
        cmp w13, #10
        b.ne stock
        ldur w13, [x15, #1]
        movz w14, #0x3537
        movk w14, #0x3531, lsl #16
        cmp w13, w14
        b.ne stock
        ldrb w13, [x15, #5]
        cmp w13, #0x30
        b.eq selected
        cmp w13, #0x36
        b.ne stock
        ldrb w13, [x15, #4]
        cmp w13, #0x38
        b.ne stock
        b selected
    """
    return save + prefix + context.replace("cmp w13, w14\n        b.ne stock", """cmp w13, w14
        b.eq prefix_7515
        movz w14, #0x3537
        movk w14, #0x3831, lsl #16
        cmp w13, w14
        b.ne stock
        ldrb w13, [x15, #5]
        cmp w13, #0x36
        b.ne stock
        b selected
    prefix_7515:""").replace("        cmp w13, #0x36\n        b.ne stock\n        ldrb w13, [x15, #4]\n        cmp w13, #0x38\n        b.ne stock\n        b selected\n", "        b stock\n")


def _assemble(source: str, address: int) -> bytes:
    encoded, _ = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(source, address)
    return bytes(encoded)


def _restore() -> str:
    return """
        msr nzcv, x17
        ldp x13, x14, [sp]
        ldp x15, x16, [sp, #0x10]
        ldr x17, [sp, #0x20]
        add sp, sp, #0x30
    """


def generate() -> tuple[bytes, bytes]:
    """Prototype sequential selection of the existing eligible costume vector."""
    select = _context(False, CAVES[0]) + """
    selected:
    """ + _restore() + """
        str x11, [sp, #0x40]
        mov x20, x22
        b 0x9846ac
    stock:
    """ + _restore() + """
        msub x20, x12, x11, x9
        b 0x9846ac
    """
    bounds = _context(False, CAVES[1]) + """
    selected:
        ldr x16, [sp, #0x70]
        cmp x20, x16
        b.hs out_of_bounds
    stock:
    """ + _restore() + """
        mov w8, #0x18
        b 0x9846bc
    out_of_bounds:
    """ + _restore() + """
        b 0x9846d4
    """
    blobs = tuple(_assemble(code, addr) for code, addr in zip((select, bounds), CAVES, strict=True))
    if any(len(blob) > 0x100 for blob in blobs):
        raise ValueError("experimental cave exceeds its 0x100-byte budget")
    return blobs[0], blobs[1]
