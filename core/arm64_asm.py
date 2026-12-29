"""Shared AArch64 assembly helpers for feature modules.

Keystone is imported lazily so importing any feature module never requires the
optional ``[assets]``/``[dev]`` extras.  The branch encoders are pure Python
and are also used at module import time (e.g. deterministic hook sites).
"""

from __future__ import annotations

import struct


def encode_branch(source: int, target: int, *, link: bool = False) -> bytes:
    """Encodes an AArch64 ``b``/``bl`` instruction word."""
    delta = target - source
    if delta % 4:
        raise ValueError(f"Unaligned ARM64 branch delta: 0x{source:x} -> 0x{target:x}")
    if not -(1 << 27) <= delta < (1 << 27):
        raise ValueError(
            f"ARM64 branch target out of range: 0x{source:x} -> 0x{target:x} "
            f"(delta {delta:+#x}, max +/- 128 MiB)"
        )
    opcode = (0x94000000 if link else 0x14000000) | ((delta // 4) & 0x03FFFFFF)
    return struct.pack("<I", opcode)


def branch_target(word: int, pc: int) -> int:
    """Decodes the absolute target of an AArch64 unconditional ``b``/``bl``."""
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return (pc + (imm << 2)) & 0xFFFFFFFFFFFFFFFF


def assemble(source: str, address: int) -> bytes:
    """Assembles AArch64 assembly at ``address`` with lazy Keystone import."""
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    encoding, count = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(
        source, addr=address
    )
    if not count or encoding is None:
        raise ValueError(f"Keystone failed to assemble at {address:#x}")
    return bytes(encoding)
