"""Single source of truth for gameplay fixes that are permanent in every build.

These features used to be split between built-in fixes (applied
unconditionally and reported with a ``cli="always on"`` catalog entry) and
optional toggles that happened to default to on.  They are bug fixes,
behaviour corrections or compatibility fixes that must not be user-selectable.

The manifest is intentionally independent of the GUI and CLI: a future base
APK rebuild can import the same list to bake these corrections into the base
server/client instead of re-applying them through the public patcher.

Do not add balance changes, reward multipliers, cheat/QoL options, content
additions or development switches here.  ``guild_raid_protection_persist`` is
deliberately still optional because it changes Absolute Protection from a
one-hit shield into a multi-hit buff; the Unknown Paradise 6105/6103 lock fix
inside ``event_gene_unlimited`` must be split out before it can become
permanent.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PermanentFeature:
    """A mandatory gameplay fix and its stable catalog/report metadata."""

    number: str
    key: str
    category: str
    name: str


# Existing always-on fixes (08.xx) plus fixes converted from optional flags.
PERMANENT_FEATURES: tuple[PermanentFeature, ...] = (
    PermanentFeature(
        "03.03",
        "equipment_lock_fix",
        "bugfix",
        "Preserve Locked Equipment Options",
    ),
    PermanentFeature(
        "03.28",
        "set_ticket_whitelist",
        "compatibility",
        "Set Ticket Whitelist Compatibility",
    ),
    PermanentFeature(
        "03.33",
        "alchemy_extract_reset",
        "bugfix",
        "Alchemy Extraction Selection Reset",
    ),
    PermanentFeature(
        "07.01",
        "battle_arena_fix",
        "bugfix",
        "Battle Arena Team Save Fix",
    ),
    PermanentFeature(
        "07.02",
        "battle_arena_save_fix",
        "bugfix",
        "Battle Arena Save Button (client hook)",
    ),
    PermanentFeature(
        "07.05",
        "guild_raid_score_fix",
        "bugfix",
        "Guild Raid 64-bit Scores (>2.5B)",
    ),
    PermanentFeature(
        "07.10",
        "guild_raid_skill_turn_gate",
        "behavior",
        "Guild Raid Lord-Skill Auto-Cast Once per Turn",
    ),
    PermanentFeature(
        "07.14",
        "guild_raid_mercenary_gems",
        "bugfix",
        "Guild Raid Mercenary Gem Bridge (synthetic -> original equip_idx)",
    ),
    PermanentFeature(
        "08.03",
        "no_win_box",
        "bugfix",
        "Hide Phantom Win Boxes",
    ),
    PermanentFeature(
        "08.06",
        "hero_exp_cap",
        "bugfix",
        "Hero EXP Cap & Limit Break Floor",
    ),
    PermanentFeature(
        "08.07",
        "convert_hex_guard",
        "bugfix",
        "Non-Hex Inventory Sync Guard (KB-001)",
    ),
    PermanentFeature(
        "08.08",
        "dungeon_recom_info",
        "bugfix",
        "Mercenary Auto-Select Recommendations (DUNGEON_RECOM_INFO)",
    ),
    PermanentFeature(
        "08.09",
        "riddle_merc_cancel_fix",
        "bugfix",
        "VIP Mystery Dungeon Mercenary Cancel Fix",
    ),
    PermanentFeature(
        "08.10",
        "dungeon_retreat_fix",
        "bugfix",
        "Dungeon Retreat/Defeat Result Fix",
    ),
    PermanentFeature(
        "08.11",
        "expedition_resend_fix",
        "bugfix",
        "Expedition Re-Send Mercenary Fix",
    ),
    PermanentFeature(
        "08.12",
        "daily_reset_battle_fix",
        "bugfix",
        "Daily/Weekly Reset Mid-Battle Fix",
    ),
    PermanentFeature(
        "08.13",
        "event_shop_always_open",
        "bugfix",
        "Event Shop Always Open",
    ),
    PermanentFeature(
        "08.14",
        "friend_delete_limit",
        "limit",
        "Unlimited Daily Friend Deletions",
    ),
)

PERMANENT_FEATURE_KEYS: frozenset[str] = frozenset(
    feature.key for feature in PERMANENT_FEATURES
)
PERMANENT_FEATURES_BY_KEY: dict[str, PermanentFeature] = {
    feature.key: feature for feature in PERMANENT_FEATURES
}

# Option fields that older APKs recorded in their build identity but that are
# now unconditional.  The inspector drops these keys while reading an old
# build identity so pre-refactor artifacts can still be inspected.
LEGACY_OPTION_KEYS: frozenset[str] = frozenset(
    {
        "equipment_lock_fix",
        "set_ticket_whitelist",
        "battle_arena_fix",
        "battle_arena_save_fix",
        "guild_raid_score_fix",
        "guild_raid_skill_turn_gate",
        "guild_raid_mercenary_gems",
    }
)
