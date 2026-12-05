"""Native ELF patches for Soul Gear & Costume One-Click Max Upgrades (Features 03.13–03.16).

  * ``03.13`` (``--soulgear-enhance-max``): Hooks ``SoulgearGrowthStateAccess::apply``
    at ``0x8B2E80`` into cave ``0xB37724..0xB37B4C`` (``FoldExpr::printLeft``) to
    sum remaining per-step Soul Stone (``0x6BC010``) and gold (``0x6BC068``) costs
    for levels ``L..9``, and patches the ``is_enchant == 1`` lambda write at
    ``0xA1C300`` from ``add x0, x0, #1`` to ``mov x0, #10``.
  * ``03.14`` (``--soulgear-upgrade-max``): In-place patches inside the
    ``is_enchant == 0`` branch of ``SoulgearGrowthStateAccess::apply``
    (``0x8B2D60``: ``add x24, x0, #1`` -> ``mov x24, #1`` for first-step price
    100,000 Soul Stones + 10 Perfect Gear Pieces) and its lambda (``0xA1C368``:
    ``add x0, x0, #1`` -> ``mov x0, #5``).
  * ``03.15`` (``--costume-enchant-max``): In-place patches inside the
    ``is_enchant == 1`` branch of ``CostumeGrowthStateAccess::apply`` lambda
    (``0xA1B624``: ``add x22, x0, #1`` -> ``mov x22, #1`` for first-step price
    5 costume items + 200 Manastone; ``0xA1B890``: ``mov x0, x22`` ->
    ``mov x0, #10``).
  * ``03.16`` (``--costume-upgrade-max``): In-place patches inside the
    ``is_enchant == 0`` branch of ``CostumeGrowthStateAccess::apply`` lambda
    (``0xA1B704``: ``lsl x8, x21, #3`` -> ``mov x8, xzr`` for first-step price
    1 costume item + 1,000 Manastone; ``0xA1BA50``: ``add x22, x21, #1`` ->
    ``mov x22, #5``).
"""

from __future__ import annotations

import hashlib

from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

from core.elf_mapping import read_load_segments, translate_vaddr

# Audited demangler-only cave: FoldExpr::printLeft (0xB37724..0xB37B4C)
SOULGEAR_COSTUME_CAVE_START = 0xB37724
SOULGEAR_COSTUME_CAVE_END = 0xB37B4C
SOULGEAR_COSTUME_CAVE_SIZE = SOULGEAR_COSTUME_CAVE_END - SOULGEAR_COSTUME_CAVE_START  # 1,064 B

# 03.13: Soul Gear Enhance Max
SG_ENH_COST_SITE = 0x8B2E80
SG_ENH_COST_STOCK = bytes.fromhex("296968f8")  # ldr x9, [x9, x8]
SG_ENH_COST_CONT = 0x8B2E88
SG_ENH_WRITE_SITE = 0xA1C300
SG_ENH_WRITE_STOCK = bytes.fromhex("00040091")  # add x0, x0, #1
SG_ENH_WRITE_PATCH = bytes.fromhex("400180d2")  # mov x0, #10

# 03.14: Soul Gear Upgrade Max
SG_UPG_COST_SITE = 0x8B2D60
SG_UPG_COST_STOCK = bytes.fromhex("18040091")  # add x24, x0, #1
SG_UPG_COST_PATCH = bytes.fromhex("380080d2")  # mov x24, #1
SG_UPG_WRITE_SITE = 0xA1C368
SG_UPG_WRITE_STOCK = bytes.fromhex("00040091")  # add x0, x0, #1
SG_UPG_WRITE_PATCH = bytes.fromhex("a00080d2")  # mov x0, #5

# 03.15: Costume Enchant Max
COS_ENCH_COST_SITE = 0xA1B624
COS_ENCH_COST_STOCK = bytes.fromhex("16040091")  # add x22, x0, #1
COS_ENCH_COST_PATCH = bytes.fromhex("360080d2")  # mov x22, #1
COS_ENCH_WRITE_SITE = 0xA1B890
COS_ENCH_WRITE_STOCK = bytes.fromhex("e00316aa")  # mov x0, x22
COS_ENCH_WRITE_PATCH = bytes.fromhex("400180d2")  # mov x0, #10

# 03.16: Costume Upgrade Max
COS_UPG_COST_SITE = 0xA1B704
COS_UPG_COST_STOCK = bytes.fromhex("a8f27dd3")  # lsl x8, x21, #3
COS_UPG_COST_PATCH = bytes.fromhex("e8031faa")  # mov x8, xzr
COS_UPG_WRITE_SITE = 0xA1BA50
COS_UPG_WRITE_STOCK = bytes.fromhex("b6060091")  # add x22, x21, #1
COS_UPG_WRITE_PATCH = bytes.fromhex("b60080d2")  # mov x22, #5


def _asm(source: str, address: int) -> bytes:
    code, count = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(source, addr=address)
    if not count or code is None:
        raise ValueError(f"Keystone failed to assemble soulgear_costume_max at {address:#x}")
    return bytes(code)


def build_soulgear_enhance_cost_cave() -> bytes:
    """Assemble the Soul Gear Enhance total-cost accumulator at ``SOULGEAR_COSTUME_CAVE_START``.

    On entry from ``0x8B2E80``:
      * ``x8`` = ``cur_level << 3`` (byte offset into 8-byte cost tables; ``cur_level`` in ``1..10``)
      * ``x9`` = ``0x6BC010`` (``soulgear_enchant_soulstone_cost::costs``)
      * ``x10`` = ``0x6BC068`` (``soulgear_enchant_gold_cost::costs``)
      * ``x11`` = ``cur_level - 1`` (preserved for ``str x11, [sp, #0x10]`` at ``0x8B2EA4``)
    On exit to ``0x8B2E88``:
      * ``x9`` = sum of Soul Stone costs for ``i = cur_level..9`` (or stock ``costs[10]`` if ``cur_level == 10``)
      * ``x20`` = sum of Gold costs for ``i = cur_level..9`` (or stock ``costs[10]`` if ``cur_level == 10``)
    """
    source = f"""
    sg_enh_cost_entry:
        cmp x8, #0x48
        b.hi sg_enh_single
        mov x12, x9            // ss_table base
        mov x13, x10           // gold_table base
        mov x9, xzr            // ss_sum = 0
        mov x20, xzr           // gold_sum = 0
    sg_enh_loop:
        ldr x14, [x12, x8]
        ldr x15, [x13, x8]
        add x9, x9, x14
        add x20, x20, x15
        add x8, x8, #8
        cmp x8, #0x48
        b.ls sg_enh_loop
        b {SG_ENH_COST_CONT:#x}
    sg_enh_single:
        ldr x9, [x9, x8]
        ldr x20, [x10, x8]
        b {SG_ENH_COST_CONT:#x}
    """
    cave = _asm(source, SOULGEAR_COSTUME_CAVE_START)
    if len(cave) > SOULGEAR_COSTUME_CAVE_SIZE:
        raise ValueError(
            f"Soul Gear Enhance cave ({len(cave)} B) exceeds budget ({SOULGEAR_COSTUME_CAVE_SIZE} B)"
        )
    return cave


def _apply_pair(
    reference: bytes,
    patched: bytes,
    sites: tuple[tuple[int, bytes, bytes], ...],
    label: str,
) -> bytes:
    from core.core_patches import REFERENCE_SO_SHA256

    if hashlib.sha256(reference).hexdigest() != REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    loads = read_load_segments(patched)
    resolved = [(va, translate_vaddr(loads, va, len(stock)), stock, new) for va, stock, new in sites]
    if all(patched[off:off + len(new)] == new for _, off, _, new in resolved):
        return bytes(patched)
    for va, off, stock, _ in resolved:
        if patched[off:off + len(stock)] != stock:
            raise ValueError(
                f"{label}: unexpected bytes at {va:#x}: {patched[off:off + len(stock)].hex()}"
            )
    out = bytearray(patched)
    for _, off, _, new in resolved:
        out[off:off + len(new)] = new
    return bytes(out)


def _inspect_pair(data: bytes | bytearray, sites: tuple[tuple[int, bytes], ...]) -> bool:
    raw = bytes(data)
    loads = read_load_segments(raw)
    return all(
        raw[translate_vaddr(loads, va, len(new)):translate_vaddr(loads, va, len(new)) + len(new)] == new
        for va, new in sites
    )


def apply_soulgear_enhance_max(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 03.13 (``--soulgear-enhance-max``) onto ``patched``."""
    from core.core_patches import REFERENCE_SO_SHA256

    if hashlib.sha256(reference).hexdigest() != REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    cave = build_soulgear_enhance_cost_cave()
    cost_br = _asm(f"b {SOULGEAR_COSTUME_CAVE_START:#x}", SG_ENH_COST_SITE)

    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)
    cave_off = translate_vaddr(loads, SOULGEAR_COSTUME_CAVE_START, SOULGEAR_COSTUME_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, SOULGEAR_COSTUME_CAVE_START, SOULGEAR_COSTUME_CAVE_SIZE)
    cost_off = translate_vaddr(loads, SG_ENH_COST_SITE, 4)
    write_off = translate_vaddr(loads, SG_ENH_WRITE_SITE, 4)

    if (
        patched[cave_off:cave_off + len(cave)] == cave
        and patched[cost_off:cost_off + 4] == cost_br
        and patched[write_off:write_off + 4] == SG_ENH_WRITE_PATCH
    ):
        return bytes(patched)

    if (
        patched[cave_off:cave_off + SOULGEAR_COSTUME_CAVE_SIZE]
        != reference[ref_cave_off:ref_cave_off + SOULGEAR_COSTUME_CAVE_SIZE]
    ):
        raise ValueError(f"Soul Gear Enhance cave overlaps an existing patch at {SOULGEAR_COSTUME_CAVE_START:#x}")
    if patched[cost_off:cost_off + 4] != SG_ENH_COST_STOCK:
        raise ValueError(f"Unexpected instruction at {SG_ENH_COST_SITE:#x}: {patched[cost_off:cost_off + 4].hex()}")
    if patched[write_off:write_off + 4] != SG_ENH_WRITE_STOCK:
        raise ValueError(f"Unexpected instruction at {SG_ENH_WRITE_SITE:#x}: {patched[write_off:write_off + 4].hex()}")

    out = bytearray(patched)
    out[cave_off:cave_off + len(cave)] = cave
    out[cost_off:cost_off + 4] = cost_br
    out[write_off:write_off + 4] = SG_ENH_WRITE_PATCH
    return bytes(out)


def inspect_soulgear_enhance_max(data: bytes | bytearray) -> bool:
    """Independently verify Feature 03.13 (``--soulgear-enhance-max``)."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    cave = build_soulgear_enhance_cost_cave()
    cave_off = translate_vaddr(loads, SOULGEAR_COSTUME_CAVE_START, len(cave))
    cost_off = translate_vaddr(loads, SG_ENH_COST_SITE, 4)
    write_off = translate_vaddr(loads, SG_ENH_WRITE_SITE, 4)
    return (
        raw[cave_off:cave_off + len(cave)] == cave
        and raw[cost_off:cost_off + 4] == _asm(f"b {SOULGEAR_COSTUME_CAVE_START:#x}", SG_ENH_COST_SITE)
        and raw[write_off:write_off + 4] == SG_ENH_WRITE_PATCH
    )


def apply_soulgear_upgrade_max(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 03.14 (``--soulgear-upgrade-max``) onto ``patched``."""
    return _apply_pair(
        reference,
        patched,
        (
            (SG_UPG_COST_SITE, SG_UPG_COST_STOCK, SG_UPG_COST_PATCH),
            (SG_UPG_WRITE_SITE, SG_UPG_WRITE_STOCK, SG_UPG_WRITE_PATCH),
        ),
        "soulgear_upgrade_max",
    )


def inspect_soulgear_upgrade_max(data: bytes | bytearray) -> bool:
    """Independently verify Feature 03.14 (``--soulgear-upgrade-max``)."""
    return _inspect_pair(
        data,
        (
            (SG_UPG_COST_SITE, SG_UPG_COST_PATCH),
            (SG_UPG_WRITE_SITE, SG_UPG_WRITE_PATCH),
        ),
    )


def apply_costume_enchant_max(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 03.15 (``--costume-enchant-max``) onto ``patched``."""
    return _apply_pair(
        reference,
        patched,
        (
            (COS_ENCH_COST_SITE, COS_ENCH_COST_STOCK, COS_ENCH_COST_PATCH),
            (COS_ENCH_WRITE_SITE, COS_ENCH_WRITE_STOCK, COS_ENCH_WRITE_PATCH),
        ),
        "costume_enchant_max",
    )


def inspect_costume_enchant_max(data: bytes | bytearray) -> bool:
    """Independently verify Feature 03.15 (``--costume-enchant-max``)."""
    return _inspect_pair(
        data,
        (
            (COS_ENCH_COST_SITE, COS_ENCH_COST_PATCH),
            (COS_ENCH_WRITE_SITE, COS_ENCH_WRITE_PATCH),
        ),
    )


def apply_costume_upgrade_max(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 03.16 (``--costume-upgrade-max``) onto ``patched``."""
    return _apply_pair(
        reference,
        patched,
        (
            (COS_UPG_COST_SITE, COS_UPG_COST_STOCK, COS_UPG_COST_PATCH),
            (COS_UPG_WRITE_SITE, COS_UPG_WRITE_STOCK, COS_UPG_WRITE_PATCH),
        ),
        "costume_upgrade_max",
    )


def inspect_costume_upgrade_max(data: bytes | bytearray) -> bool:
    """Independently verify Feature 03.16 (``--costume-upgrade-max``)."""
    return _inspect_pair(
        data,
        (
            (COS_UPG_COST_SITE, COS_UPG_COST_PATCH),
            (COS_UPG_WRITE_SITE, COS_UPG_WRITE_PATCH),
        ),
    )
