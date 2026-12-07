"""Reference-checked composition for the experimental Alex Awakening patch.

The caller must provide the original reference ELF and the already-patched ELF.
The patch remains gated on complete runtime and packaging verification.
"""

from __future__ import annotations

import hashlib
import io
import struct

from core.elf_mapping import read_load_segments, translate_vaddr


def _server_ranges(reference: bytes) -> list[tuple[int, int]]:
    from elftools.elf.elffile import ELFFile

    from core.alex_awakening_native import (
        _BACKWALK_CAVE,
        _BACKWALK_STRIDE,
        _CANDIDATE_COST,
        BACKWALK_SPECS,
        CANDIDATE_COST_ROW,
    )

    elf = ELFFile(io.BytesIO(reference))
    segments = list(elf.iter_segments())
    writable = [
        index for index, segment in enumerate(segments)
        if segment["p_type"] == "PT_LOAD" and int(segment["p_flags"]) & 2
        and int(segment["p_vaddr"]) + int(segment["p_memsz"]) == 0xBE6268
    ]
    if len(writable) != 1:
        raise ValueError("Unexpected writable segment")
    ph_offset = int(elf.header["e_phoff"]) + writable[0] * int(elf.header["e_phentsize"]) + 40
    loads = read_load_segments(reference)
    specs = [
        (0x9029B8, 4), (0xB34D44, 288), (0x6DADFC, 24),
        (0x8C39D0, 4), (0x800E00, 4),
        (_CANDIDATE_COST, len(CANDIDATE_COST_ROW) * 4),
        (_BACKWALK_CAVE, len(BACKWALK_SPECS) * _BACKWALK_STRIDE),
        *((site, 4) for _name, site, *_rest in BACKWALK_SPECS),
    ]
    return [(ph_offset, 8)] + [
        (translate_vaddr(loads, address, size), size) for address, size in specs
    ]


def apply_alex_awakening(
    reference: bytes,
    patched: bytes,
    *,
    diagnostics: bool = False,
    use_skill3_anim: bool = False,
) -> bytes:
    """Compose native and client hooks, rejecting overlap with other patches."""
    from core.alex_awakening_client import (
        CLIENT_CAVE_START,
        RELEASE_LATE_HOOK_EXPECTED,
        RELEASE_LATE_HOOK_SITE,
        SPLASH_CAVE_VADDR,
        assemble_client_cave,
        assemble_splash_cave,
    )
    from core.alex_awakening_native import _candidate_in_memory

    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")
    candidate = _candidate_in_memory(reference)
    output = bytearray(patched)
    for offset, size in _server_ranges(reference):
        if patched[offset:offset + size] != reference[offset:offset + size]:
            raise ValueError(f"Alex Awakening overlaps an existing patch at {offset:#x}")
        output[offset:offset + size] = candidate[offset:offset + size]

    late_branch, cave_bytes = assemble_client_cave(
        diagnostics=diagnostics,
        use_skill3_anim=use_skill3_anim,
    )
    splash_bytes = assemble_splash_cave()
    loads = read_load_segments(reference)
    cave_offset = translate_vaddr(loads, CLIENT_CAVE_START, len(cave_bytes))
    splash_offset = translate_vaddr(loads, SPLASH_CAVE_VADDR, len(splash_bytes))
    late_offset = translate_vaddr(loads, RELEASE_LATE_HOOK_SITE, len(late_branch))
    for offset, size in (
        (cave_offset, len(cave_bytes)),
        (splash_offset, len(splash_bytes)),
        (late_offset, len(late_branch)),
    ):
        if patched[offset:offset + size] != reference[offset:offset + size]:
            raise ValueError(f"Alex Awakening overlaps an existing patch at {offset:#x}")
    if patched[late_offset:late_offset + len(late_branch)] != RELEASE_LATE_HOOK_EXPECTED:
        raise ValueError("Unexpected post-AppSealing call")
    output[cave_offset:cave_offset + len(cave_bytes)] = cave_bytes
    output[splash_offset:splash_offset + len(splash_bytes)] = splash_bytes
    output[late_offset:late_offset + len(late_branch)] = late_branch
    return bytes(output)


def inspect_alex_awakening_native(data: bytes | bytearray) -> bool:
    """Independently check the fixed reference-build native patch fingerprints."""
    from core.alex_awakening_client import (
        SPLASH_CAVE_VADDR,
        assemble_client_cave,
        assemble_splash_cave,
    )

    raw = bytes(data)
    loads = read_load_segments(raw)
    default_client = assemble_client_cave()[1]
    splash_bytes = assemble_splash_cave()
    valid_client_hashes = {
        hashlib.sha256(default_client).hexdigest(),
        hashlib.sha256(assemble_client_cave(use_skill3_anim=True)[1]).hexdigest(),
    }
    hashes: tuple[tuple[int, int, set[str]], ...] = (
        (0xB2EA8C, len(default_client), valid_client_hashes),
        (SPLASH_CAVE_VADDR, len(splash_bytes), {hashlib.sha256(splash_bytes).hexdigest()}),
        (0xB34D44, 524, {"080c6b41acf00777b178b811ff2cb34e65b79427e6a75605535a874327508091"}),
    )
    signatures = (
        (0x6DADFC, "860113008101100082011000840110008301100085011000"),
        (0x9029B8, "e3c80814"), (0x8C39D0, "0ec50914"),
        (0x800E00, "10d00c14"), (0xA3608C, "76fb0314"),
        (0x8C3B70, "cdc40914"), (0xA11EF4, "fc8b0414"),
        (0xAB3378, "c5ed0194"),
    )
    for address, size, expected_digests in hashes:
        offset = translate_vaddr(loads, address, size)
        if hashlib.sha256(raw[offset:offset + size]).hexdigest() not in expected_digests:
            return False
    chained_signatures: dict[int, set[str]] = {
        0x9029B8: {"4c9a0814"},   # b 0xB292E8 (Sione -> Alex)
        0x8C39D0: {"ac960914"},   # b 0xB29480
        0x800E00: {"aca10c14"},   # b 0xB294B0
        0xA3608C: {"cdcc0314"},   # b 0xB293C0
        0x8C3B70: {"24960914"},   # b 0xB29400
        0xA11EF4: {"535d0414"},   # b 0xB29440
        0xAB3378: {"66d80194", "22d90194"},   # bl 0xB29510 (Sione) or bl 0xB29800 (awake clips)
    }
    for address, expected_hex in signatures:
        expected = bytes.fromhex(expected_hex)
        offset = translate_vaddr(loads, address, len(expected))
        actual = raw[offset:offset + len(expected)]
        if actual != expected:
            chained_hexes = chained_signatures.get(address, set())
            if actual.hex() not in chained_hexes:
                return False
    if len(raw) < 64 or raw[:4] != b"\x7fELF" or raw[4] != 2 or raw[5] != 1:
        return False
    e_phoff = struct.unpack_from("<Q", raw, 32)[0]
    e_phentsize = struct.unpack_from("<H", raw, 54)[0]
    e_phnum = struct.unpack_from("<H", raw, 56)[0]
    if e_phentsize < 56 or e_phoff + e_phnum * e_phentsize > len(raw):
        return False
    for idx in range(e_phnum):
        ph = e_phoff + idx * e_phentsize
        p_type, p_flags = struct.unpack_from("<II", raw, ph)
        if p_type != 1 or not (p_flags & 2):
            continue
        p_vaddr = struct.unpack_from("<Q", raw, ph + 16)[0]
        p_memsz = struct.unpack_from("<Q", raw, ph + 40)[0]
        if p_vaddr + p_memsz >= 0xBE62C8 and p_memsz >= 0x3618:
            return True
    return False
