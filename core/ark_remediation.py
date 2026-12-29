"""First-continent (Ark) Hard/Hell campaign completion (Feature 16.01).

The stock client already contains most of the old Ark Hard/Hell design:
monster rows for 116 Hard and 85 Hell stages, per-difficulty map bundles,
mission rows and a few Hard/Hell-only assets.  The campaign metadata that
exposes those stages (dungeondata, routes, rewards and first clears) was never
shipped for Ark, and the embedded server has no reward rows for any Ark
Hard/Hell dungeon.

This feature fills the missing metadata.  Existing stock difficulty map
bundles are preserved; only the 7 Hard and 38 Hell map bundles that never
shipped are generated from the Normal map, using the stock Geumhwa bundle
layout and the Normal ``GameEventBattle``/``MonsterList`` content with the
difficulty monster ids substituted.

Rewards follow the Sia/Phamise package and are derived at runtime from the
already-transformed Normal server row, so ``campaign_xp``, ``campaign_gold``,
``no_equip_drops`` and ``gene_priority`` keep applying to the new stages.
"""
from __future__ import annotations

import copy
import hashlib
import struct
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from core import sia_remediation as sia

FEATURE_ID_ARK = "16.01"

# Regions of the first continent that contain regular combat stages.  Region
# 0x100 is the Mustache Island tutorial and 0x112 is the Scenario-only region.
ARK_REGION_STAGE_COUNTS: dict[int, int] = {
    **dict.fromkeys(range(0x101, 0x10A), 12),
    0x110: 12,
    0x111: 3,
}
ARK_REGIONS: tuple[int, ...] = tuple(ARK_REGION_STAGE_COUNTS)
ARK_GAMEDATA_TEMPLATE_REGION = 0x120
ARK_GAMEDATA_TEMPLATE_STAGE = 1

ARK_SERVER_CAVE_VADDR = 0xB3ED94  # unused PointerType::printLeft demangler body
ARK_SERVER_CAVE_SIZE = 816
ARK_SERVER_CAVE_STOCK_SHA256 = (
    "e85b3a5f442ac5dbe8a5f6445e989f65b0c662f543d28afff6758e5f1205e1e3"
)
# Single-request RW scratch in the loader-mapped tail of page 0xBE6000;
# only 948 bytes remain before the 4 KB page boundary 0xBE7000 (no lock: the
# embedded server is single-threaded).  See docs/CODE_CAVES.md.
ARK_SERVER_SCRATCH_VADDR = 0xBE6BC0
ARK_SERVER_SCRATCH_SIZE = 140

ARK_REWARD_HOOK_SITE = 0x8CEE88
ARK_REWARD_HOOK_STOCK = bytes.fromhex("1a000014")  # b 0x8CEEF0
ARK_INSTALLED_HOOK_SITE = 0x8CD6C4
ARK_INSTALLED_HOOK_STOCK = bytes.fromhex("e003082a")  # mov w0, w8
ARK_FIRST_REWARD_HOOK_SITE = 0x981A44
ARK_FIRST_REWARD_HOOK_STOCK = bytes.fromhex("f4031f2a")  # mov w20, wzr
ARK_HOOK_COUNT = 3


def _ark_stage_id(region: int, stage: int) -> int:
    """Return the BCD-style dungeon id for an Ark combat stage.

    FWT encodes the two decimal stage digits in the two nibbles above the
    difficulty nibble: stage 1 is ``0x10``, stage 9 is ``0x90`` and stages
    10-12 are ``0x100``-``0x120``.  Ark has more than nine combat stages per
    region, so the usual ``stage * 0x10`` shortcut would point at unused ids
    from stage 10 onward.
    """
    count = ARK_REGION_STAGE_COUNTS.get(region)
    if count is None or not 1 <= stage <= count:
        raise ValueError(f"invalid Ark stage {region:#x}/{stage}")
    return (region << 12) | ((stage // 10) << 8) | ((stage % 10) << 4)


ARK_COMBAT_STAGE_IDS: tuple[int, ...] = tuple(
    _ark_stage_id(region, stage)
    for region in ARK_REGIONS
    for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1)
)


def _ark_stage_number(dg_id: int) -> int:
    data = dg_id & 0xFFFF0
    stage = (data >> 4) & 0xFF
    if 0x01 <= stage <= 0x09:
        return stage
    if 0x10 <= stage <= 0x12:
        return 10 + (stage - 0x10)
    raise ValueError(f"invalid Ark stage id {dg_id:#x}")


def _ark_energy_stage(region: int, stage: int) -> bool:
    # The 8-stage Sia islands use stages 4 and 8 as their milestone fights.
    # Ark regions have 12 combat stages (4/8/12); Moon Island has three and its
    # final stage is the milestone.
    return stage == 3 if region == 0x111 else stage in (4, 8, 12)


def _ark_gamedata_path(region: int, stage: int, suffix: str) -> str:
    region_code = f"{region:03x}"
    return (
        f"files/Resources/gamedata/region-{region_code}/"
        f"dungeon-{region_code}-{stage:02d}_{suffix}.unity3d"
    )


def _ark_stage_base_id(region: int, stage: int) -> int:
    return _ark_stage_id(region, stage)


# ---------------------------------------------------------------------------
# Embedded-server runtime fallback
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ArkServerCode:
    """Assembled server fallback bodies and their entry addresses."""

    reward_addr: int
    reward: bytes
    installed_addr: int
    installed: bytes
    first_reward_addr: int
    first_reward: bytes

    @property
    def combined(self) -> bytes:
        return self.reward + self.installed + self.first_reward


def _mov_w(register: str, value: int) -> str:
    value &= 0xFFFFFFFF
    low = value & 0xFFFF
    high = (value >> 16) & 0xFFFF
    if high:
        return f"movz {register}, #{low}\nmovk {register}, #{high}, lsl #16"
    return f"movz {register}, #{low}"


def _ark_validation(prefix: str, fallback: str) -> str:
    """Validate an Ark Hard/Hell dungeon id; branch to ``{prefix}_arc`` on hit."""
    return f"""
    and w10, w0, #0xf
    sub w11, w10, #1
    cmp w11, #1
    b.hi {fallback}
    lsr w12, w0, #12
    sub w13, w12, #0x101
    cmp w13, #8
    b.ls {prefix}_region_ok
    sub w13, w12, #0x110
    cmp w13, #1
    b.hi {fallback}
{prefix}_region_ok:
    lsr w14, w0, #4
    and w14, w14, #0xff
    cmp w12, #0x111
    b.eq {prefix}_moon
    sub w15, w14, #1
    cmp w15, #8
    b.ls {prefix}_arc
    sub w15, w14, #0x10
    cmp w15, #2
    b.ls {prefix}_arc
    b {fallback}
{prefix}_moon:
    sub w15, w14, #1
    cmp w15, #2
    b.ls {prefix}_arc
    b {fallback}
{prefix}_arc:
"""


def _phamise_targets() -> tuple[int, int, int]:
    code = sia._phamise_lookup_code()
    return code.reward_addr, code.installed_addr, code.first_reward_addr


def _build_ark_reward_dispatch(
    base: int, *, chain_phamise: bool, xp_multiplier: int
) -> bytes:
    prefix = "ark_reward"
    fallback = "ark_reward_fallback"
    reward_3000 = _mov_w("w10", 3000 * xp_multiplier)
    reward_10 = _mov_w("w11", 10 * xp_multiplier)
    reward_5000 = _mov_w("w10", 5000 * xp_multiplier)
    reward_20 = _mov_w("w11", 20 * xp_multiplier)
    phamise_reward, _phamise_installed, _phamise_first = _phamise_targets()
    no_arc_target = (
        f"b 0x{phamise_reward:x}" if chain_phamise else "b 0x8ceef0"
    )
    source = (
        _ark_validation(prefix, fallback)
        + """
    bic w16, w0, #0xf
    """
        + sia._adrp_add("x10", sia.SERVER_STAGE_TABLE_OFFSET)
        + f"""
    mov w11, #{sia.SERVER_STAGE_ROW_COUNT}
{prefix}_find:
    ldr w12, [x10]
    cmp w12, w16
    b.eq {prefix}_found
    add x10, x10, #{sia.SERVER_STAGE_ROW_SIZE}
    subs w11, w11, #1
    b.ne {prefix}_find
    b {fallback}
{prefix}_found:
    """
        + sia._adrp_add("x11", ARK_SERVER_SCRATCH_VADDR)
        + f"""
    mov x12, x10
    mov x13, x11
    mov w14, #35
{prefix}_copy:
    ldr w15, [x12], #4
    str w15, [x13], #4
    subs w14, w14, #1
    b.ne {prefix}_copy
    """
        + sia._adrp_add("x13", ARK_SERVER_SCRATCH_VADDR)
        + f"""
    str w0, [x13]
    and w17, w0, #0xf
    cmp w17, #1
    b.ne {prefix}_hell_bonus
    {reward_3000}
    {reward_10}
    b {prefix}_bonus
{prefix}_hell_bonus:
    {reward_5000}
    {reward_20}
{prefix}_bonus:
    ldr w12, [x13, #4]
    add w12, w12, w10
    str w12, [x13, #4]
    ldr w12, [x13, #0xc]
    add w12, w12, w11
    str w12, [x13, #0xc]
    ldr w12, [x13, #0x20]
    lsl w12, w12, #1
    str w12, [x13, #0x20]
    ldr w12, [x13, #0x24]
    lsl w12, w12, #1
    str w12, [x13, #0x24]
    lsr w12, w0, #12
    lsr w14, w0, #4
    and w14, w14, #0xff
    cmp w14, #4
    b.eq {prefix}_energy
    cmp w14, #8
    b.eq {prefix}_energy
    cmp w14, #0x12
    b.eq {prefix}_energy
    cmp w12, #0x111
    b.ne {prefix}_item
    cmp w14, #3
    b.ne {prefix}_item
{prefix}_energy:
    ldr w12, [x13, #0x80]
    lsl w12, w12, #1
    str w12, [x13, #0x80]
{prefix}_item:
    ldr w12, [x13, #0x68]
    cmp w12, #0
    b.le {prefix}_finish
    ldr w15, [x13, #0x70]
    cmp w15, #0
    b.le {prefix}_finish
    cmp w17, #1
    b.ne {prefix}_item_hell
    sub w12, w12, #{sia.ITEM_CHANCE_REDUCTION[1]}
    b {prefix}_item_set
{prefix}_item_hell:
    sub w12, w12, #{sia.ITEM_CHANCE_REDUCTION[2]}
{prefix}_item_set:
    str w12, [x13, #0x68]
    mov w15, #{sia.BALANCE_JADE_TABLE}
    str w15, [x13, #0x70]
{prefix}_finish:
    add x10, x13, #0x10
    b 0x8cee8c
{fallback}:
    {no_arc_target}
"""
    )
    return sia._asm(source, base)


def _build_ark_installed_dispatch(base: int, *, chain_phamise: bool) -> bytes:
    prefix = "ark_installed"
    fallback = "ark_installed_fallback"
    _phamise_reward, phamise_installed, _phamise_first = _phamise_targets()
    fallback_code = (
        f"b 0x{phamise_installed:x}" if chain_phamise else "mov w0, w8\n    ret"
    )
    source = (
        _ark_validation(prefix, fallback)
        + f"""
    mov w0, #1
    ret
{fallback}:
    {fallback_code}
"""
    )
    return sia._asm(source, base)


def _build_ark_first_reward_dispatch(
    base: int, *, chain_phamise: bool
) -> bytes:
    prefix = "ark_first"
    fallback = "ark_first_fallback"
    _phamise_reward, _phamise_installed, phamise_first = _phamise_targets()
    fallback_code = (
        f"b 0x{phamise_first:x}" if chain_phamise else "mov w20, wzr\n    b 0x981a48"
    )
    source = (
        _ark_validation(prefix, fallback)
        + f"""
    str x0, [x19]
    mov w10, #1
    str w10, [x19, #8]
    movn w10, #0
    str w10, [x19, #0xc]
    mov w10, #{sia.FIRST_CLEAR_CRYSTALS}
    str w10, [x19, #0x10]
    mov w10, #255
    str w10, [x19, #0x14]
    mov w20, #1
    b 0x981a48
{fallback}:
    {fallback_code}
"""
    )
    return sia._asm(source, base)


@lru_cache(maxsize=8)
def _ark_server_code(
    chain_phamise: bool, xp_multiplier: int
) -> ArkServerCode:
    if xp_multiplier not in (1, 10):
        raise ValueError(f"unsupported Ark EXP multiplier: {xp_multiplier}")
    reward = _build_ark_reward_dispatch(
        ARK_SERVER_CAVE_VADDR,
        chain_phamise=chain_phamise,
        xp_multiplier=xp_multiplier,
    )
    installed_addr = ARK_SERVER_CAVE_VADDR + len(reward)
    installed = _build_ark_installed_dispatch(
        installed_addr, chain_phamise=chain_phamise
    )
    first_addr = installed_addr + len(installed)
    first_reward = _build_ark_first_reward_dispatch(
        first_addr, chain_phamise=chain_phamise
    )
    if len(reward) + len(installed) + len(first_reward) > ARK_SERVER_CAVE_SIZE:
        raise ValueError("Ark server fallback code exceeds its reserved cave")
    return ArkServerCode(
        ARK_SERVER_CAVE_VADDR,
        reward,
        installed_addr,
        installed,
        first_addr,
        first_reward,
    )


def _ark_site_branches(code: ArkServerCode) -> tuple[tuple[int, bytes], ...]:
    return (
        (
            ARK_REWARD_HOOK_SITE,
            sia._arm64_branch(ARK_REWARD_HOOK_SITE, code.reward_addr),
        ),
        (
            ARK_INSTALLED_HOOK_SITE,
            sia._arm64_branch(ARK_INSTALLED_HOOK_SITE, code.installed_addr),
        ),
        (
            ARK_FIRST_REWARD_HOOK_SITE,
            sia._arm64_branch(ARK_FIRST_REWARD_HOOK_SITE, code.first_reward_addr),
        ),
    )


def _phamise_site_branches() -> tuple[tuple[int, bytes], ...]:
    reward, installed, first_reward = _phamise_targets()
    return (
        (
            ARK_REWARD_HOOK_SITE,
            sia._arm64_branch(ARK_REWARD_HOOK_SITE, reward),
        ),
        (
            ARK_INSTALLED_HOOK_SITE,
            sia._arm64_branch(ARK_INSTALLED_HOOK_SITE, installed),
        ),
        (
            ARK_FIRST_REWARD_HOOK_SITE,
            sia._arm64_branch(ARK_FIRST_REWARD_HOOK_SITE, first_reward),
        ),
    )


def _stock_site_bytes() -> tuple[tuple[int, bytes], ...]:
    return (
        (ARK_REWARD_HOOK_SITE, ARK_REWARD_HOOK_STOCK),
        (ARK_INSTALLED_HOOK_SITE, ARK_INSTALLED_HOOK_STOCK),
        (ARK_FIRST_REWARD_HOOK_SITE, ARK_FIRST_REWARD_HOOK_STOCK),
    )


def _ark_cave_matches(so_bytes: bytes | bytearray, code: ArkServerCode) -> bool:
    offset = sia._segment_offset(ARK_SERVER_CAVE_VADDR)
    return (
        bytes(so_bytes[offset : offset + len(code.combined)]) == code.combined
    )


def _sites_match(so_bytes: bytes | bytearray, branches: tuple[tuple[int, bytes], ...]) -> bool:
    return all(
        bytes(so_bytes[sia._segment_offset(site) : sia._segment_offset(site) + 4])
        == expected
        for site, expected in branches
    )


def _sites_are(
    so_bytes: bytes | bytearray, allowed: tuple[tuple[int, bytes], ...]
) -> bool:
    return all(
        bytes(so_bytes[sia._segment_offset(site) : sia._segment_offset(site) + 4])
        in {expected for candidate, expected in allowed if candidate == site}
        for site, _expected in allowed
    )


def apply_ark_hard_hell(
    so_buf: bytearray, *, xp_multiplier: int, phamise_hard_hell: bool
) -> int:
    """Install the three Ark runtime fallbacks on top of stock or Phamise hooks."""
    if xp_multiplier not in (1, 10):
        raise ValueError(f"unsupported Ark EXP multiplier: {xp_multiplier}")
    code = _ark_server_code(bool(phamise_hard_hell), xp_multiplier)
    ark_branches = _ark_site_branches(code)
    stock_branches = _stock_site_bytes()
    phamise_branches = _phamise_site_branches()
    cave_offset = sia._segment_offset(ARK_SERVER_CAVE_VADDR)
    current_cave = bytes(
        so_buf[cave_offset : cave_offset + ARK_SERVER_CAVE_SIZE]
    )

    # Accept the expected predecessor for each site (stock when Phamise is off,
    # the Phamise dispatch when it is on) or an already-installed Ark branch.
    predecessor = phamise_branches if phamise_hard_hell else stock_branches
    for (site, expected), (_ark_site, ark_expected) in zip(
        predecessor, ark_branches, strict=True
    ):
        current = bytes(so_buf[sia._segment_offset(site) : sia._segment_offset(site) + 4])
        if current not in (expected, ark_expected):
            raise ValueError(
                f"Unexpected instruction at 0x{site:x} (ark_hard_hell): "
                f"{current.hex()}"
            )

    if (
        current_cave[: len(code.combined)] != code.combined
        and hashlib.sha256(current_cave).hexdigest()
        != ARK_SERVER_CAVE_STOCK_SHA256
    ):
        # The range starts as a real demangler function; verify its stock hash
        # before writing.  On a second pass the bytes equal code.combined.
        raise ValueError(
            "unexpected original bytes in Ark server cave "
            f"at 0x{ARK_SERVER_CAVE_VADDR:x}"
        )

    changed = 0
    for site, expected in ark_branches:
        offset = sia._segment_offset(site)
        if bytes(so_buf[offset : offset + 4]) == expected:
            continue
        so_buf[offset : offset + 4] = expected
        changed += 1
    if current_cave[: len(code.combined)] != code.combined:
        so_buf[
            cave_offset : cave_offset + len(code.combined)
        ] = code.combined
    return changed


def inspect_ark_hard_hell_server(so_bytes: bytes | bytearray) -> bool:
    """Accept any valid Ark dispatcher (stock or Phamise-chanied, xp 1/10)."""
    try:
        for chain in (False, True):
            for xp_multiplier in (1, 10):
                code = _ark_server_code(chain, xp_multiplier)
                if not _ark_cave_matches(so_bytes, code):
                    continue
                if not _sites_match(so_bytes, _ark_site_branches(code)):
                    continue
                if chain and not inspect_phamise_lookup_for_ark(so_bytes):
                    continue
                return True
        return False
    except (ValueError, IndexError, struct.error):
        return False


def inspect_phamise_lookup_for_ark(so_bytes: bytes | bytearray) -> bool:
    """Check the Phamise cave bytes needed by a chained Ark dispatcher."""
    try:
        phamise_code = sia._phamise_lookup_code()
        offset = sia._segment_offset(sia.PHAMISE_LOOKUP_CAVE_VADDR)
        # The stock Phamise cave/data rows are elsewhere and are validated by
        # the Phamise inspector; here only the shared dispatch target matters.
        return (
            bytes(so_bytes[offset : offset + len(phamise_code.combined)])
            == phamise_code.combined
        )
    except (ValueError, IndexError, struct.error):
        return False


def ark_dispatches_to_phamise(so_bytes: bytes | bytearray) -> bool:
    """Return True when all three Ark hooks are chained to the Phamise hooks."""
    try:
        for xp_multiplier in (1, 10):
            code = _ark_server_code(True, xp_multiplier)
            if (
                _ark_cave_matches(so_bytes, code)
                and _sites_match(so_bytes, _ark_site_branches(code))
                and inspect_phamise_lookup_for_ark(so_bytes)
            ):
                return True
        return False
    except (ValueError, IndexError, struct.error):
        return False


# ---------------------------------------------------------------------------
# Client tables and missing difficulty-map bundles
# ---------------------------------------------------------------------------

# Stock Ark map coverage is complete except for these 45 stage/difficulty
# combinations: seven Hard bundles in Verna and 38 Hell bundles across the
# first four regions.  The remaining 201 stock difficulty bundles are kept.
ARK_GENERATED_STAGE_DIFFICULTIES: tuple[tuple[int, int, int], ...] = (
    tuple((0x101, stage, 1) for stage in range(1, 8))
    + tuple((0x101, stage, 2) for stage in range(1, 12))
    + tuple(
        (region, stage, 2)
        for region in (0x102, 0x103, 0x104)
        for stage in (1, 2, 3, 5, 6, 7, 9, 10, 11)
    )
)
ARK_GENERATED_BUNDLE_IDS: tuple[int, ...] = tuple(
    _ark_stage_id(region, stage) | difficulty
    for region, stage, difficulty in ARK_GENERATED_STAGE_DIFFICULTIES
)


def _ark_expected_dungeon_row(
    normal: dict[str, Any], target_id: int, difficulty: int
) -> dict[str, Any]:
    expected = copy.deepcopy(normal)
    expected["_dgId"] = target_id
    expected["_miNo"] = difficulty
    expected["_strategy"] = difficulty
    expected["_combatpower"] = sia.scaled_combat_power(
        int(normal["_combatpower"]), difficulty
    )
    return expected


def apply_ark_dungeon_rows(rows: list[dict[str, Any]]) -> int:
    """Add the 246 Ark Hard/Hell dungeon rows to one localized table."""
    by_id = sia._by_dg_id(rows)
    changed = 0
    for region in ARK_REGIONS:
        for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
            base = _ark_stage_id(region, stage)
            normal = sia._require_row(by_id, base, "Ark Normal dungeon")
            for difficulty in (1, 2):
                target = base | difficulty
                expected = _ark_expected_dungeon_row(
                    normal, target, difficulty
                )
                existing = by_id.get(target)
                if existing is None:
                    rows.append(expected)
                    by_id[target] = expected
                    changed += 1
                elif existing != expected:
                    raise ValueError(
                        f"existing Ark dungeon row 0x{target:x} does not match"
                    )
    return changed


def _ark_effective_rate(raw_value: Any) -> float:
    """Return the effective HP/AP multiplier; negative is the default 1.0."""
    value = float(raw_value)
    return 1.0 if value < 0 else value


def _ark_monster_fallback(
    normal_rows: list[dict[str, Any]],
) -> tuple[int, float, float]:
    fallback_level = max(int(row["_level"]) for row in normal_rows)
    hp_rates = [_ark_effective_rate(row["_hpRate"]) for row in normal_rows]
    ap_rates = [_ark_effective_rate(row["_apRate"]) for row in normal_rows]
    return (
        fallback_level,
        max(hp_rates),
        max(ap_rates),
    )


def _ark_monster_target_stats(
    row: dict[str, Any],
    normal_by_ordinal: dict[int, dict[str, Any]],
    fallback: tuple[int, float, float],
    difficulty: int,
) -> tuple[int, float, float]:
    fallback_level, fallback_hp, fallback_ap = fallback
    donor = normal_by_ordinal.get(sia._monster_ordinal(row))
    if donor is not None:
        level = int(donor["_level"]) + sia.LEVEL_DELTA[difficulty]
        hp_raw = _ark_effective_rate(donor["_hpRate"])
        ap_raw = _ark_effective_rate(donor["_apRate"])
    else:
        level = fallback_level + sia.LEVEL_DELTA[difficulty]
        hp_raw = fallback_hp
        ap_raw = fallback_ap
    target_hp = sia._f32(hp_raw * sia.PHAMISE_HP_SCALE)
    target_ap = sia._f32(ap_raw * sia.PHAMISE_AP_SCALE)
    return level, target_hp, target_ap


def apply_ark_monster_rows(rows: list[dict[str, Any]]) -> int:
    """Scale existing Ark difficulty monsters and fill the 45 missing sets."""
    by_dg = sia._monsters_by_dg(rows)
    changed = 0
    for region in ARK_REGIONS:
        for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
            base = _ark_stage_id(region, stage)
            normal_rows = sia._require_monster_set(by_dg, base)
            normal_by_ordinal = {
                sia._monster_ordinal(row): row for row in normal_rows
            }
            fallback = _ark_monster_fallback(normal_rows)
            for difficulty in (1, 2):
                target = base | difficulty
                existing = by_dg.get(target) or []
                if existing:
                    ordinals = [sia._monster_ordinal(row) for row in existing]
                    if len(ordinals) != len(set(ordinals)):
                        raise ValueError(
                            f"duplicate Ark monster ordinals at 0x{target:x}"
                        )
                    for row in existing:
                        level, hp, ap = _ark_monster_target_stats(
                            row, normal_by_ordinal, fallback, difficulty
                        )
                        row_changed = False
                        if int(row["_level"]) != level:
                            row["_level"] = level
                            row_changed = True
                        if float(row["_hpRate"]) != hp:
                            row["_hpRate"] = hp
                            row_changed = True
                        if float(row["_apRate"]) != ap:
                            row["_apRate"] = ap
                            row_changed = True
                        if row_changed:
                            changed += 1
                    continue
                generated: list[dict[str, Any]] = []
                for normal in sorted(
                    normal_rows, key=sia._monster_ordinal
                ):
                    ordinal = sia._monster_ordinal(normal)
                    row = copy.deepcopy(normal)
                    row["_monsterId"] = (target << 8) | ordinal
                    level, hp, ap = _ark_monster_target_stats(
                        row, normal_by_ordinal, fallback, difficulty
                    )
                    row["_level"] = level
                    row["_hpRate"] = hp
                    row["_apRate"] = ap
                    generated.append(row)
                rows.extend(generated)
                by_dg[target] = generated
                changed += len(generated)
    return changed


def _package_ark_reward_fields(
    row: dict[str, Any],
    normal: dict[str, Any],
    difficulty: int,
    stage: int,
    region: int,
    *,
    xp_multiplier: int = 1,
) -> None:
    creature_bonus = (
        sia.HARD_CREATURE_EXP_BONUS
        if difficulty == 1
        else sia.HELL_CREATURE_EXP_BONUS
    )
    player_bonus = (
        sia.HARD_PLAYER_EXP_BONUS
        if difficulty == 1
        else sia.HELL_PLAYER_EXP_BONUS
    )
    row["_mainRewardCreaturerexp"] = (
        int(normal["_mainRewardCreaturerexp"])
        + creature_bonus * xp_multiplier
    )
    row["_mainRewardPlayerexp"] = (
        int(normal["_mainRewardPlayerexp"]) + player_bonus * xp_multiplier
    )
    row["_rewardManastoneMin"] = int(normal["_rewardManastoneMin"]) * 2
    row["_rewardManastoneMax"] = int(normal["_rewardManastoneMax"]) * 2
    if _ark_energy_stage(region, stage):
        normal_energy = int(normal["_rewardEnergy"])
        if normal_energy <= 0:
            raise ValueError(
                f"Ark Normal stage 0x{_ark_stage_id(region, stage):x} "
                "is missing its milestone energy reward"
            )
        row["_rewardEnergy"] = normal_energy * 2


def _package_ark_item_fields(
    row: dict[str, Any], normal: dict[str, Any], difficulty: int
) -> None:
    if (
        int(normal["_rewardItemChance"]) > 0
        and int(normal["_rewardItemTable"]) > 0
    ):
        row["_rewardItemChance"] = int(normal["_rewardItemChance"]) - (
            sia.ITEM_CHANCE_REDUCTION[difficulty]
        )
        row["_rewardItemTable"] = sia.BALANCE_JADE_TABLE


def _ark_expected_reward_row(
    normal: dict[str, Any],
    target_id: int,
    difficulty: int,
    stage: int,
    region: int,
    *,
    xp_multiplier: int = 1,
) -> dict[str, Any]:
    expected = copy.deepcopy(normal)
    expected["_dgId"] = target_id
    _package_ark_reward_fields(
        expected,
        normal,
        difficulty,
        stage,
        region,
        xp_multiplier=xp_multiplier,
    )
    _package_ark_item_fields(expected, normal, difficulty)
    return expected


def apply_ark_reward_rows(rows: list[dict[str, Any]]) -> int:
    """Add the 246 Ark Hard/Hell reward rows with the Sia package."""
    by_id = sia._by_dg_id(rows)
    changed = 0
    for region in ARK_REGIONS:
        for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
            base = _ark_stage_id(region, stage)
            normal = sia._require_row(by_id, base, "Ark Normal reward")
            for difficulty in (1, 2):
                target = base | difficulty
                expected = _ark_expected_reward_row(
                    normal, target, difficulty, stage, region
                )
                existing = by_id.get(target)
                if existing is None:
                    rows.append(expected)
                    by_id[target] = expected
                    changed += 1
                elif existing != expected:
                    raise ValueError(
                        f"existing Ark reward row 0x{target:x} does not match"
                    )
    return changed


def _ark_expected_first_reward_row(target_id: int) -> dict[str, Any]:
    return {
        "_dgId": target_id,
        "_resourceType": 1,
        "_id": -1,
        "_resourceCount": sia.FIRST_CLEAR_CRYSTALS,
        "_specialeffect": 255,
    }


def apply_ark_first_reward_rows(rows: list[dict[str, Any]]) -> int:
    """Add 50-crystal first clears for every Ark Hard/Hell combat stage."""
    by_dg: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_dg[int(row["_dgId"])].append(row)
    changed = 0
    for region in ARK_REGIONS:
        for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
            base = _ark_stage_id(region, stage)
            for difficulty in (1, 2):
                target = base | difficulty
                expected = _ark_expected_first_reward_row(target)
                existing = by_dg.get(target) or []
                if not existing:
                    rows.append(expected)
                    by_dg[target] = [expected]
                    changed += 1
                elif len(existing) != 1 or existing[0] != expected:
                    raise ValueError(
                        f"existing Ark first-clear row 0x{target:x} does not match"
                    )
    return changed


def _ark_main_route_block(
    rows: list[dict[str, Any]], region: int
) -> tuple[int, int]:
    """Return the first contiguous route block owned by ``region``.

    Region 0x108 has an extra Normal story route (0x108160) stored after the
    Moon Island block; it is part of the post-game route graph, not the
    region's main Normal chain, and must stay where it is.
    """
    indices = [
        index for index, row in enumerate(rows) if int(row["_regionId"]) == region
    ]
    if not indices:
        raise ValueError(f"Ark route rows missing for region 0x{region:x}")
    start = indices[0]
    end = start
    while end < len(rows) and int(rows[end]["_regionId"]) == region:
        end += 1
    return start, end


def _ark_route_rows_for_region(
    rows: list[dict[str, Any]], region: int
) -> list[dict[str, Any]]:
    start, end = _ark_main_route_block(rows, region)
    region_rows = rows[start:end]
    normal_by_id: dict[int, dict[str, Any]] = {}
    for row in region_rows:
        dg_id = int(row["_dgId"])
        if (dg_id & 0xF) == 0:
            if dg_id in normal_by_id:
                raise ValueError(f"duplicate Ark Normal route 0x{dg_id:x}")
            normal_by_id[dg_id] = row

    stage_routes: list[tuple[int, int, dict[str, Any]]] = []
    for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
        base = _ark_stage_id(region, stage)
        normal_route = normal_by_id.get(base)
        if normal_route is None:
            raise ValueError(
                f"missing Ark Normal route for 0x{base:x}"
            )
        stage_routes.append((stage, base, normal_route))
    normal_rows = [row for row in region_rows if (int(row["_dgId"]) & 0xF) == 0]
    if not normal_rows:
        raise ValueError(f"Ark region 0x{region:x} has no Normal routes")
    last_normal_id = int(normal_rows[-1]["_dgId"])

    expected: list[dict[str, Any]] = []
    for difficulty in (1, 2):
        for index, (_stage, base, normal_route) in enumerate(stage_routes):
            dg_id = base | difficulty
            if index == 0:
                predg_id = (
                    last_normal_id
                    if difficulty == 1
                    else stage_routes[-1][1] | 1
                )
            else:
                predg_id = stage_routes[index - 1][1] | difficulty
            if index == len(stage_routes) - 1:
                nextdg_id = (
                    stage_routes[0][1] | 2
                    if difficulty == 1
                    else -1
                )
            else:
                nextdg_id = stage_routes[index + 1][1] | difficulty
            expected.append(
                {
                    "_regionId": region,
                    "_routeId": int(normal_route["_routeId"]),
                    "_dgId": dg_id,
                    "_predgId": predg_id,
                    "_nextdgId": nextdg_id,
                    "_dgX": normal_route["_dgX"],
                    "_dgY": normal_route["_dgY"],
                }
            )
    return expected


def _ark_route_rows_equal(
    actual: dict[str, Any], expected: dict[str, Any]
) -> bool:
    return all(actual.get(field) == expected.get(field) for field in expected)


def apply_ark_route_rows(rows: list[dict[str, Any]]) -> int:
    """Insert Hard/Hell route chains after each Ark Normal block."""
    for region in ARK_REGIONS:
        _ark_main_route_block(rows, region)

    regions_with_difficulty = []
    for region in ARK_REGIONS:
        start, end = _ark_main_route_block(rows, region)
        region_rows = rows[start:end]
        difficulty_rows = [
            row for row in region_rows if (int(row["_dgId"]) & 0xF) != 0
        ]
        if difficulty_rows:
            regions_with_difficulty.append(region)
    if regions_with_difficulty:
        if len(regions_with_difficulty) != len(ARK_REGIONS):
            raise ValueError("incomplete Ark Hard/Hell route set")
        for region in ARK_REGIONS:
            start, end = _ark_main_route_block(rows, region)
            region_rows = rows[start:end]
            normal_rows = [
                row for row in region_rows if (int(row["_dgId"]) & 0xF) == 0
            ]
            expected = _ark_route_rows_for_region(rows, region)
            actual_difficulty = [
                row for row in region_rows if (int(row["_dgId"]) & 0xF) != 0
            ]
            if len(actual_difficulty) != len(expected):
                raise ValueError(
                    f"incomplete Ark Hard/Hell routes for region 0x{region:x}"
                )
            expected_by_id = {int(row["_dgId"]): row for row in expected}
            for actual in actual_difficulty:
                target = int(actual["_dgId"])
                match = expected_by_id.get(target)
                if match is None or not _ark_route_rows_equal(actual, match):
                    raise ValueError(
                        f"existing Ark route 0x{target:x} does not match"
                    )
            if len(region_rows) != len(normal_rows) + len(expected) or any(
                not _ark_route_rows_equal(actual, wanted)
                for actual, wanted in zip(
                    region_rows[len(normal_rows):], expected, strict=True
                )
            ):
                raise ValueError(
                    f"Ark Hard/Hell routes for region 0x{region:x} are out of order"
                )
        return 0

    insertions: list[tuple[int, list[dict[str, Any]]]] = []
    for region in ARK_REGIONS:
        _start, end = _ark_main_route_block(rows, region)
        expected = _ark_route_rows_for_region(rows, region)
        insertions.append((end, expected))
    for insert_at, expected in sorted(
        insertions, key=lambda item: item[0], reverse=True
    ):
        rows[insert_at:insert_at] = expected
    return sum(len(expected) for _insert_at, expected in insertions)


def apply_ark_mission_rows(rows: list[dict[str, Any]]) -> int:
    """Add missing Ark difficulty missions and normalize 255-turn placeholders."""
    by_id: dict[int, dict[str, Any]] = {}
    for row in rows:
        mission_id = int(row["_missionId"])
        if mission_id in by_id:
            raise ValueError(f"duplicate mission row id 0x{mission_id:x}")
        by_id[mission_id] = row
    changed = 0
    for region in ARK_REGIONS:
        for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
            base = _ark_stage_id(region, stage)
            normal = by_id.get(base)
            if normal is None:
                raise ValueError(f"missing Ark Normal mission 0x{base:x}")
            for difficulty in (1, 2):
                target = base | difficulty
                existing = by_id.get(target)
                if existing is None:
                    expected = copy.deepcopy(normal)
                    expected["_missionId"] = target
                    rows.append(expected)
                    by_id[target] = expected
                    changed += 1
                elif int(existing["_turnlimit"]) == 255:
                    normal_limit = int(normal["_turnlimit"])
                    if normal_limit == 255:
                        raise ValueError(
                            f"Ark Normal mission 0x{base:x} has no turn limit"
                        )
                    existing["_turnlimit"] = normal_limit
                    changed += 1
    return changed


def _build_ark_difficulty_bundle(
    main_bundle: bytes,
    template_bundle: bytes,
    *,
    region: int,
    stage: int,
    difficulty: int,
    suffix: str,
) -> bytes:
    """Create a Hard/Hell bundle from a Normal map and the Geumhwa template."""
    import UnityPy

    base_dg_id = _ark_stage_id(region, stage)
    target_dg_id = base_dg_id | difficulty
    region_code = f"{region:03x}"
    dungeon_name = f"Dungeon-{region_code}-{stage:02d}"
    monsters_name = f"MonsterList-{region_code}-{stage:02d}"
    main_assets, _ = sia._unity_text_assets(main_bundle)
    required = {"GameEventBattle", dungeon_name, monsters_name}
    if not required <= set(main_assets):
        raise ValueError(
            f"Ark stage 0x{base_dg_id:x} main bundle lacks "
            f"{sorted(required - set(main_assets))}"
        )
    battle = sia._transform_phamise_event_ids(
        main_assets["GameEventBattle"], base_dg_id, target_dg_id
    )
    monsters = sia._transform_phamise_monster_list(
        main_assets[monsters_name], base_dg_id, target_dg_id
    )
    dungeon = main_assets[dungeon_name]
    env = UnityPy.load(template_bundle)
    text_asset_count = 0
    asset_bundle_count = 0
    for obj in env.objects:
        if obj.type.name == "TextAsset":
            tree = obj.read_typetree()
            name = str(tree["m_Name"])
            if name == "GameEventBattle":
                raw, new_name = battle, name
            elif name.startswith("MonsterList-"):
                raw, new_name = monsters, monsters_name
            elif name.startswith("Dungeon-"):
                raw, new_name = dungeon, dungeon_name
            else:
                raise ValueError(
                    f"unexpected TextAsset {name!r} in Ark difficulty template"
                )
            tree["m_Name"] = new_name
            tree["m_Script"] = raw.decode("utf-8", "surrogateescape")
            obj.save_typetree(tree)
            text_asset_count += 1
        elif obj.type.name == "AssetBundle":
            tree = obj.read_typetree()
            updated: list[tuple[str, Any]] = []
            template_code = f"{ARK_GAMEDATA_TEMPLATE_REGION:03x}"
            template_stage = f"{ARK_GAMEDATA_TEMPLATE_STAGE:02d}"
            for key, value in tree.get("m_Container") or []:
                new_key = (
                    str(key)
                    .replace(
                        f"region-{template_code}",
                        f"region-{region_code}",
                    )
                    .replace(
                        f"dungeon-{template_code}-{template_stage}",
                        f"dungeon-{region_code}-{stage:02d}",
                    )
                    .replace(
                        f"monsterlist-{template_code}-{template_stage}",
                        f"monsterlist-{region_code}-{stage:02d}",
                    )
                )
                if (
                    f"region-{region_code}" not in new_key
                    or f"dungeon-{region_code}-{stage:02d}" not in new_key
                    or f"/{suffix}/" not in new_key
                ):
                    raise ValueError(
                        f"unexpected Ark difficulty template container {key!r}"
                    )
                updated.append((new_key, value))
            tree["m_Container"] = updated
            obj.save_typetree(tree)
            asset_bundle_count += 1
    if text_asset_count != 3 or asset_bundle_count != 1:
        raise ValueError(
            f"unexpected Ark difficulty template layout: "
            f"{text_asset_count} TextAssets, {asset_bundle_count} AssetBundles"
        )
    encoded = bytes(getattr(env.file, "save")(packer="original"))  # noqa: B009
    verified_assets, _ = sia._unity_text_assets(encoded)
    if set(verified_assets) != required:
        raise ValueError("generated Ark difficulty bundle has wrong assets")
    if (
        verified_assets["GameEventBattle"] != battle
        or verified_assets[monsters_name] != monsters
        or verified_assets[dungeon_name] != dungeon
    ):
        raise ValueError("generated Ark difficulty bundle did not round-trip")
    return encoded


def _validate_ark_generated_bundle(
    raw_bundle: bytes,
    main_bundle: bytes,
    *,
    region: int,
    stage: int,
    difficulty: int,
    suffix: str,
) -> bool:
    base_dg_id = _ark_stage_id(region, stage)
    target_dg_id = base_dg_id | difficulty
    region_code = f"{region:03x}"
    dungeon_name = f"Dungeon-{region_code}-{stage:02d}"
    monsters_name = f"MonsterList-{region_code}-{stage:02d}"
    main_assets, _ = sia._unity_text_assets(main_bundle)
    required = {"GameEventBattle", dungeon_name, monsters_name}
    if not required <= set(main_assets):
        return False
    assets, containers = sia._unity_text_assets(raw_bundle)
    if set(assets) != required:
        return False
    battle = sia._transform_phamise_event_ids(
        main_assets["GameEventBattle"], base_dg_id, target_dg_id
    )
    monsters = sia._transform_phamise_monster_list(
        main_assets[monsters_name], base_dg_id, target_dg_id
    )
    if (
        assets["GameEventBattle"] != battle
        or assets[monsters_name] != monsters
        or assets[dungeon_name] != main_assets[dungeon_name]
    ):
        return False
    return len(containers) == 3 and all(
        f"region-{region_code}" in key
        and f"dungeon-{region_code}-{stage:02d}" in key.lower()
        and f"/{suffix}/" in key
        for key in containers
    )


def prepare_ark_hard_hell_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
    archive_additions: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Patch Ark tables and append the 45 missing Hard/Hell map bundles."""
    if archive_additions is None:
        raise ValueError(
            "Ark Hard/Hell bundle generation requires archive_additions"
        )
    replacements: dict[str, bytes] = {}

    def mutate(
        path: str, mutator: Any
    ) -> None:
        source = archive.read(path)
        if existing_replacements and path in existing_replacements:
            source = existing_replacements[path]
        patched = sia._mutate_bundle_data(path, source, mutator)
        if patched is not None:
            replacements[path] = patched

    locale_paths = sorted(
        name
        for name in archive.namelist()
        if sia.DUNGEON_DATA_PATTERN.match(name)
    )
    if "files/Resources/datatable/dungeondata.unity3d" not in locale_paths:
        raise ValueError("dungeondata.unity3d missing from the resource archive")
    for path in locale_paths:
        mutate(path, apply_ark_dungeon_rows)
    mutate(sia.MONSTER_DATA_PATH, apply_ark_monster_rows)
    mutate(sia.DUNGEON_REWARD_PATH, apply_ark_reward_rows)
    mutate(sia.FIRST_REWARD_PATH, apply_ark_first_reward_rows)
    mutate(sia.ROUTE_DATA_PATH, apply_ark_route_rows)
    mutate(sia.MISSION_DATA_PATH, apply_ark_mission_rows)

    archive_names = set(archive.namelist())
    main_cache: dict[tuple[int, int], bytes] = {}
    template_cache: dict[str, bytes] = {}
    for region in ARK_REGIONS:
        for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
            main_path = _ark_gamedata_path(region, stage, "main")
            if main_path not in archive_names:
                raise ValueError(f"missing Ark gamedata bundle {main_path}")
            for difficulty, suffix in ((1, "sub00"), (2, "sub01")):
                target_path = _ark_gamedata_path(region, stage, suffix)
                if target_path in archive_names:
                    continue
                if not (
                    existing_replacements and target_path in existing_replacements
                ):
                    key = (region, stage)
                    main_bundle = main_cache.get(key)
                    if main_bundle is None:
                        main_bundle = archive.read(main_path)
                        main_cache[key] = main_bundle
                    template = template_cache.get(suffix)
                    if template is None:
                        template_path = _ark_gamedata_path(
                            ARK_GAMEDATA_TEMPLATE_REGION,
                            ARK_GAMEDATA_TEMPLATE_STAGE,
                            suffix,
                        )
                        if template_path not in archive_names:
                            raise ValueError(
                                f"missing Ark gamedata template {template_path}"
                            )
                        template = archive.read(template_path)
                        template_cache[suffix] = template
                    generated = _build_ark_difficulty_bundle(
                        main_bundle,
                        template,
                        region=region,
                        stage=stage,
                        difficulty=difficulty,
                        suffix=suffix,
                    )
                    archive_additions[target_path] = generated
                else:
                    main_bundle = archive.read(main_path)
                    template = archive.read(
                        _ark_gamedata_path(
                            ARK_GAMEDATA_TEMPLATE_REGION,
                            ARK_GAMEDATA_TEMPLATE_STAGE,
                            suffix,
                        )
                    )
                    generated = _build_ark_difficulty_bundle(
                        main_bundle,
                        template,
                        region=region,
                        stage=stage,
                        difficulty=difficulty,
                        suffix=suffix,
                    )
                    if existing_replacements[target_path] != generated:
                        raise ValueError(
                            f"existing Ark gamedata bundle {target_path} does not match"
                        )
    return replacements


def inspect_ark_hard_hell_assets(archive: zipfile.ZipFile) -> tuple[bool, str]:
    """Independent client check for Feature 16.01."""
    try:
        locale_paths = sorted(
            name
            for name in archive.namelist()
            if sia.DUNGEON_DATA_PATTERN.match(name)
        )
        if not locale_paths:
            return False, "no dungeondata bundles found"
        for path in locale_paths:
            rows = sia._require_client_rows(archive, path)
            by_id = sia._by_dg_id(rows)
            for region in ARK_REGIONS:
                for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
                    base = _ark_stage_id(region, stage)
                    normal = sia._require_row(
                        by_id, base, f"Ark Normal dungeon {path}"
                    )
                    for difficulty in (1, 2):
                        target = base | difficulty
                        expected = _ark_expected_dungeon_row(
                            normal, target, difficulty
                        )
                        if by_id.get(target) != expected:
                            return False, (
                                f"{path}: Ark dungeon row 0x{target:x} does not match"
                            )

        monsters = sia._require_client_rows(archive, sia.MONSTER_DATA_PATH)
        by_dg = sia._monsters_by_dg(monsters)
        for region in ARK_REGIONS:
            for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
                base = _ark_stage_id(region, stage)
                normal_rows = sia._require_monster_set(by_dg, base)
                normal_by_ordinal = {
                    sia._monster_ordinal(row): row for row in normal_rows
                }
                fallback = _ark_monster_fallback(normal_rows)
                for difficulty in (1, 2):
                    target = base | difficulty
                    target_rows = by_dg.get(target) or []
                    if not target_rows:
                        return False, (
                            f"Ark monster rows missing for 0x{target:x}"
                        )
                    for row in target_rows:
                        level, hp, ap = _ark_monster_target_stats(
                            row, normal_by_ordinal, fallback, difficulty
                        )
                        if (
                            int(row["_level"]) != level
                            or float(row["_hpRate"]) != hp
                            or float(row["_apRate"]) != ap
                        ):
                            return False, (
                                f"Ark monster stats wrong for 0x{target:x}"
                            )

        rewards = sia._require_client_rows(
            archive, sia.DUNGEON_REWARD_PATH
        )
        reward_by_id = sia._by_dg_id(rewards)
        first_rows = sia._require_client_rows(
            archive, sia.FIRST_REWARD_PATH
        )
        first_by_dg: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in first_rows:
            first_by_dg[int(row["_dgId"])].append(row)
        for region in ARK_REGIONS:
            for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
                base = _ark_stage_id(region, stage)
                normal_reward = sia._require_row(
                    reward_by_id, base, "Ark Normal reward"
                )
                for difficulty in (1, 2):
                    target = base | difficulty
                    expected_reward = _ark_expected_reward_row(
                        normal_reward, target, difficulty, stage, region
                    )
                    if reward_by_id.get(target) != expected_reward:
                        return False, (
                            f"Ark reward row 0x{target:x} does not match"
                        )
                    expected_first = _ark_expected_first_reward_row(target)
                    if first_by_dg.get(target) != [expected_first]:
                        return False, (
                            f"Ark first-clear row 0x{target:x} does not match"
                        )

        mission_rows = sia._require_client_rows(
            archive, sia.MISSION_DATA_PATH
        )
        mission_by_id = {
            int(row["_missionId"]): row for row in mission_rows
        }
        for region in ARK_REGIONS:
            for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
                base = _ark_stage_id(region, stage)
                normal_mission = mission_by_id.get(base)
                if normal_mission is None:
                    return False, f"Ark Normal mission missing at 0x{base:x}"
                for difficulty in (1, 2):
                    target = base | difficulty
                    mission = mission_by_id.get(target)
                    if mission is None:
                        return False, (
                            f"Ark mission missing at 0x{target:x}"
                        )
                    if int(mission["_turnlimit"]) == 255:
                        return False, (
                            f"Ark mission 0x{target:x} still has the 255 placeholder"
                        )
                    for field in (
                        "_missionType",
                        "_missionTarget",
                        "_targetNo",
                        "_missionLevel",
                        "_submissionNo",
                        "_reviveOff",
                    ):
                        if mission[field] != normal_mission[field]:
                            return False, (
                                f"Ark mission 0x{target:x} differs at {field}"
                            )

        routes = sia._require_client_rows(archive, sia.ROUTE_DATA_PATH)
        for region in ARK_REGIONS:
            expected_routes = _ark_route_rows_for_region(routes, region)
            start, end = _ark_main_route_block(routes, region)
            region_rows = routes[start:end]
            normal_rows = [
                row for row in region_rows if (int(row["_dgId"]) & 0xF) == 0
            ]
            if len(region_rows) != len(normal_rows) + len(expected_routes):
                return False, f"Ark route count wrong for region 0x{region:x}"
            if any(
                not _ark_route_rows_equal(actual, wanted)
                for actual, wanted in zip(
                    region_rows[len(normal_rows):], expected_routes, strict=True
                )
            ):
                return False, (
                    f"Ark routes for region 0x{region:x} do not match"
                )

        archive_names = set(archive.namelist())
        for region in ARK_REGIONS:
            for stage in range(1, ARK_REGION_STAGE_COUNTS[region] + 1):
                main_path = _ark_gamedata_path(region, stage, "main")
                if main_path not in archive_names:
                    return False, f"missing Ark main bundle {main_path}"
                main_bundle = archive.read(main_path)
                for difficulty, suffix in ((1, "sub00"), (2, "sub01")):
                    target_path = _ark_gamedata_path(region, stage, suffix)
                    if target_path not in archive_names:
                        return False, (
                            f"missing Ark difficulty bundle {target_path}"
                        )
                    target_id = _ark_stage_id(region, stage) | difficulty
                    if target_id not in ARK_GENERATED_BUNDLE_IDS:
                        continue
                    if not _validate_ark_generated_bundle(
                        archive.read(target_path),
                        main_bundle,
                        region=region,
                        stage=stage,
                        difficulty=difficulty,
                        suffix=suffix,
                    ):
                        return False, (
                            f"generated Ark difficulty bundle {target_path} "
                            "does not match the Normal map"
                        )

        return (
            True,
            "Ark Hard/Hell 11 regions, 123 stages, 246 difficulty rows, "
            "246 routes, 246 rewards, 246 first clears, 45 reused-map "
            "bundles and merged stock difficulty monsters verified",
        )
    except (ValueError, IndexError, KeyError, TypeError) as exc:
        return False, str(exc)
