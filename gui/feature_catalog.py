"""Stable identifiers and presentation groups for the GUI feature catalog.

IDs are permanent references shared with docs/FEATURE_CATALOG.md. Do not
renumber or reuse an ID, including when an option moves or is removed.
Allocate a new item number for new options.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Feature:
    number: str
    field: str
    variable: str | None
    cli: str
    name: str


@dataclass(frozen=True)
class FeatureGroup:
    number: str
    title: str
    features: tuple[Feature, ...]


FEATURE_GROUPS = (
    FeatureGroup("01", "Campaign, expeditions and modes", (
        Feature("01.01", "campaign_gold", "var_gold", "--campaign-gold", "Campaign gold and drops x10"),
        Feature("01.02", "campaign_xp", "var_xp", "--campaign-xp", "Campaign experience x10"),
        Feature("01.03", "no_equip_drops", "var_no_equip_drops", "--no-equip-drops", "Remove equipment drops"),
        Feature("01.04", "gene_priority", "var_gene", "--gene-priority", "Hero gene drop priority"),
        Feature("01.05", "expedition_bonus", "var_expedition", "--expeditions", "Expedition rewards x10"),
        Feature("01.06", "mode_drops_x10", "var_mode_drops_x10", "--mode-drops-x10", "Six game mode drops x10"),
        Feature("01.07", "event_coin_x10", "var_event_coin_x10", "--event-coin-x10", "Campaign event coins x10"),
        Feature("01.08", "devil_boost_x10", "var_devil_boost_x10", "--devil-boost-x10", "Devil's Soul EXP boost x10"),
        Feature("01.09", "coocoo_exp_x2", "var_coocoo_exp_x2", "--coocoo-exp-x2", "Coocoo EXP bonus x2"),
        Feature("01.10", "coocoo_level_x2", "var_coocoo_level_x2", "--coocoo-level-x2", "Coocoo drop level x2"),
        Feature("01.11", "story_skip_button", "var_story_skip_button", "--story-skip-button", "Story dialogue Skip button"),
    )),
    FeatureGroup("02", "Summons and shops", (
        Feature("02.01", "summon_rates", "var_summon", "--summon-rates", "Summon profile 70/20/10"),
        Feature("02.02", "summon_rates_50_30_20", "var_summon_50_30_20", "--summon-50-30-20", "Summon profile 50/30/20"),
        Feature("02.03", "event_discount", "var_event_discount", "--event-discount", "Event shop 90% discount"),
        Feature("02.04", "event_gene_unlimited", "var_event_gene_unlimited", "--event-gene-unlimited", "Hero gene packs (98x Event / 10x Honor+Ancient, limit 232/day) & Unknown Paradise 6105 unlimited lock fix"),
        Feature("02.05", "event_limits_daily", "var_event_limits_daily", "--event-limits-daily", "Daily event shop limits"),
        Feature("02.06", "campaign_shop_discount", "var_campaign_shop_discount", "--campaign-shop-discount", "Campaign shop 90% discount"),
        Feature("02.07", "mythical_stone_shop", "var_mythical_stone_shop", "--mythical-stone-shop", "Mythical Stone in Event Shop"),
        Feature("02.08", "costume_packages_all", "var_costume_packages_all", "--costume-packages-all", "Complete Costume Packages"),
        Feature("02.09", "hero_shop_offers", "var_hero_shop_offers", "--hero-shop-offers", "Evan and Alex Shop Offers"),
        Feature("02.10", "surprise_transcendence_package", "var_surprise_transcendence_package", "--surprise-transcendence-package", "Surprise Transcendence Package 2"),
        Feature("02.11", "event_perfect_gene_1000", "var_event_perfect_gene_1000", "--event-perfect-gene-1000", "Event Shop Perfect Gene (10x100/day = 1,000/day)"),
        Feature("02.12", "gemstone_shop", "var_gemstone_shop", "--gemstone-shop", "Event Shop Gemstones (Red/Green/Blue, 5 coins, 100/day each) and Limited Edition order 21–30"),
        Feature("02.13", "premium_shop_rebalance", "var_premium_shop_rebalance", "--premium-shop-rebalance", "Premium Shop thematic package organization (112/111/215/185) & Lv.6 Gem packs x10 (30 per 200 crystals)"),
        Feature("02.14", "costume_shop_discount", "var_costume_shop_discount", "--costume-shop-discount", "Costume Shop 90% discount (all hero and Lord costumes)"),
    )),
    FeatureGroup("03", "Equipment, soulgear and costumes", (
        Feature("03.01", "recycle_six_star", "var_recycle_six_star", "--recycle-six-star", "Recycling grants 6-star equipment"),
        Feature("03.02", "option_max_attributes", "var_option_max_attributes", "--option-max-attributes", "Max quality on every option roll"),
        Feature("03.03", "equipment_lock_fix", None, "always on", "Preserve locked equipment options"),
        Feature("03.04", "equipment_single_mod_stone", "var_equipment_single_mod_stone", "--equipment-single-mod-stone", "One Modification Stone"),
        Feature("03.05", "equipment_percent_options", "var_equipment_percent_options", "--equipment-percent-options", "Percentage-only equipment options"),
        Feature("03.06", "equipment_upgrade_10_guarantee", "var_equipment_upgrade_10_guarantee", "--equipment-upgrade-10-guarantee", "Guaranteed +9 to +10 upgrade"),
        Feature("03.07", "upgrade_no_fail_above_20", "var_upgrade_no_fail_above_20", "--upgrade-no-fail", "Guaranteed +21 to +26 upgrades"),
        Feature("03.08", "single_black_hammer", "var_single_black_hammer", "--single-black-hammer", "One Black Hammer per attempt"),
        Feature("03.09", "soulgear_enchant_always", "var_soulgear_enchant_always", "--soulgear-enchant-always", "Guaranteed soulgear enchant"),
        Feature("03.10", "sacred_lands_restore", "var_sacred_lands_restore", "--sacred-lands-restore", "Restore Sacred Lands set"),
        Feature("03.11", "equipment_tier_upgrades", "var_equipment_tier_upgrades", "--equipment-tier-upgrades", "One hammer per equipment tier"),
        Feature("03.12", "equipment_guaranteed_10", "var_equipment_guaranteed_10", "--equipment-guaranteed-10", "Equipment Guaranteed Enhancement reaches +10"),
        Feature("03.13", "soulgear_enhance_max", "var_soulgear_enhance_max", "--soulgear-enhance-max", "Soul Gear Enhance one-click max (+10, total cost)"),
        Feature("03.14", "soulgear_upgrade_max", "var_soulgear_upgrade_max", "--soulgear-upgrade-max", "Soul Gear Upgrade one-click max (Lv 5, step-1 price)"),
        Feature("03.15", "costume_enchant_max", "var_costume_enchant_max", "--costume-enchant-max", "Costume Enchant one-click max (+10, step-1 price)"),
        Feature("03.16", "costume_upgrade_max", "var_costume_upgrade_max", "--costume-upgrade-max", "Costume Upgrade one-click max (Lv 5, step-1 price)"),
        Feature("03.17", "guild_raid_set_buffs", "var_guild_raid_set_buffs", "--guild-raid-set-buffs", "Guild Raid set buffs (Hail to the Lord! & Peace of Mind)"),
        Feature("03.18", "equipment_flat_rebalance", "var_equipment_flat_rebalance", "--equipment-flat-rebalance", "Equipment set flat-attribute rebalance (issue #21 multipliers × star factor, rounded up to base 50; MP and MP regen: base 10)"),
        Feature("03.19", "equipment_mastery_counter_rebalance", "var_equipment_mastery_counter_rebalance", "--equipment-mastery-counter-rebalance", "Equipment set Mastery and Counter-attack flat rebalance (issue #23 multiplier ×2, rounded up to base 50)"),
        Feature("03.20", "set_ticket_completion", "var_set_ticket_completion", "--set-ticket-completion", "Set selection ticket completion: 27 icon-bearing sets (7 ★4 + 18 ★5 + 2 ★6) inserted in slot order"),
        Feature("03.21", "equipment_book_all_sets", "var_equipment_book_all_sets", "--equipment-book-all-sets", "Equipment Book: show icon-bearing hidden sets (issue #19)"),
        Feature("03.22", "hero_exclusive_set_tickets", "var_hero_exclusive_set_tickets", "--hero-exclusive-set-tickets", "Hero-exclusive set ticket completion (6 sets left, issue #26, opt-in)"),
        Feature("03.23", "summon_pool_completion", "var_summon_pool_completion", "--summon-pool-completion", "Server summon pool completion: 24 non-hero 4★/5★ sets (issue #24)"),
        Feature("03.24", "tod_hell_six_star_sets", "var_tod_hell_six_star_sets", "--tod-hell-six-star-sets", "Tower-of-Dawn 6★ rotation pairs (5505/5506/5507), opt-in, outside --all"),
        Feature("03.27", "equipment_maze_drops", "var_equipment_maze_drops", "--equipment-maze-drops", "Equipment Maze 1-10: equipment only, full star-tier pool"),
        Feature("03.28", "set_ticket_whitelist", None, "always on", "Set tickets redeem every set their client list shows"),
        Feature("03.29", "alchemy_points_half", "var_alchemy_points_half", "--alchemy-points-half", "Alchemy recycle points halved (kBase/kBonus)"),
        Feature("03.30", "fast_inventory_expansion", "var_fast_inventory_expansion", "--fast-inventory-expansion", "Fast inventory expansion (+100 slots per purchase for 100 crystals)"),
        Feature("03.31", "transcend_4_5_star_26", "var_transcend_4_5_star_26", "--transcend-4-5-star-26", "Allow 4★ and 5★ equipment to transcend from +15 to +26 (60%/75% stock scaling, issue #18)"),
        Feature("03.32", "multi_extraction_expanded", "var_multi_extraction_expanded", "--multi-extraction-expanded", "Multi Extraction: add 4★/5★ grade rows and Unique/Legendary quality rows, raise batch cap from 25 to 99"),
        Feature("03.33", "alchemy_extract_reset", None, "always on", "Alchemy extraction selection reset (Cancel + Multi Extraction rejection)"),
    )),
    FeatureGroup("04", "Runes", (
        Feature("04.01", "rune_box_random_type", "var_rune_box_random_type", "--rune-box-random-type", "Rune box random type"),
        Feature("04.02", "rune_box_random_roll", "var_rune_box_random_roll", "--rune-box-random-roll", "Rune box random slot and type"),
        Feature("04.03", "rune_quality_factor", "var_rune_quality_x10", "--rune-quality-factor", "Rune attribute mastery bias and percentage-only rolls"),
        Feature("04.04", "rune_option_quality", "var_rune_option_quality", "--rune-option-quality", "Rune maximum mastery row"),
        Feature("04.05", "rune_upgrade_discount", "var_rune_upgrade_discount", "--rune-upgrade", "Rune upgrades +12..+15 always succeed and cost a tenth"),
        Feature("04.06", "rune_reveal", "var_rune_reveal", "--rune-reveal", "4★ rune attribute reveal (Pink +12 at grant, +% Boss Damage guaranteed once in slots 1–3; 1★–3★ stock)"),
        Feature("04.07", "rune_max_upgrade", "var_rune_max_upgrade", "--rune-max-upgrade", "Rune max-level gold upgrade (one-click jump to 5★ +15)"),
        Feature("04.08", "rune_guaranteed_15", "var_rune_guaranteed_15", "--rune-guaranteed-15", "Rune guaranteed upgrade reaches +15 instead of +12"),
    )),
    FeatureGroup("05", "Gems", (
        Feature("05.01", "gem_mining_x10", "var_gem_mining_x10", "--gem-mining-x10", "Gem mining x10"),
        Feature("05.02", "gem_mining_types", "var_gem_mining_types", "--gem-mining-types", "Gem mining type filter"),
        Feature("05.03", "gem_level6", "var_gem_level6", "--gem-level6", "Level 6 gems"),
        Feature("05.04", "gem_upgrade_gold_half", "var_gem_upgrade_gold_half", "--gem-upgrade-gold-half", "Gem upgrade gold cost halved"),
        Feature("05.05", "single_gem_fang", "var_single_gem_fang", "--single-gem-fang", "One Dragon Fang opens all 3 gem slots"),
        Feature("05.06", "gem_upgrade_controls", "var_gem_upgrade_controls", "--gem-upgrade-buttons", "Gem upgrade +/- hold repeat and minus zero-to-max (issue #20)"),
    )),
    FeatureGroup("06", "Resources and upgrade costs", (
        Feature("06.01", "energy_flask_x10", "var_energy_flask_x10", "--energy-flask-x10", "Energy Flask x10 stamina"),
        Feature("06.02", "gold_cylinder_x10", "var_gold_cylinder_x10", "--gold-cylinder-x10", "Gold Cylinder x10 gold"),
        Feature("06.03", "mana_cylinder_x10", "var_mana_cylinder_x10", "--mana-cylinder-x10", "Mana Stone Compactor x10 mana"),
        Feature("06.04", "stamina_cost_half", "var_stamina_cost_half", "--stamina-cost-half", "Dungeon stamina cost halved"),
        Feature("06.05", "stamina_potion_1000", "var_stamina_potion_1000", "--stamina-potion-1000", "Stamina potion restores 1000"),
        Feature("06.06", "limit_break_cost_tenth", "var_limit_break_cost_tenth", "--limit-break-cost-tenth", "Hero limit break 90% discount"),
        Feature("06.07", "ship_parts_90_off", "var_ship_parts_90_off", "--ship-parts-90-off", "Battleship parts 90% discount"),
        Feature("06.08", "crystal_skill_90_off", "var_crystal_skill_90_off", "--crystal-skill-90-off", "Core crystal skills 90% discount"),
        Feature("06.09", "limit_break_cost_fixed", "var_limit_break_cost_fixed", "--limit-break-cost-fixed", "Flat hero limit break cost (1M gold + 100 Balance Jade)"),
        Feature("06.10", "worldboss_full_ship_repair", "var_worldboss_full_ship_repair", "--worldboss-full-ship-repair", "Unknown Paradise Full Ship Repair"),
        Feature("06.11", "energy_flask_5h", "var_energy_flask_5h", "--energy-flask-5h", "Energy Flask 5-hour claim windows (12:00-17:00 & 18:00-23:00)"),
        Feature("06.12", "max_stamina_999k", "var_max_stamina_999k", "--max-stamina-999k", "Max Stamina cap raised from 30,000 to 1,048,576 (>999,999)"),
    )),
    FeatureGroup("07", "Battle Arena and Guild Raid", (
        Feature("07.01", "battle_arena_fix", None, "always on", "Battle Arena team save fix"),
        Feature("07.02", "battle_arena_save_fix", None, "always on", "Battle Arena Save button fix"),
        Feature("07.03", "guild_raid_mercenary", "var_guild_raid_mercenary", "--guild-raid-mercenary", "Guild Raid own mercenary"),
        Feature("07.04", "guild_raid_reward_x10", "var_guild_raid_reward_x10", "--guild-raid-reward-x10", "Guild Raid rewards x10"),
        Feature("07.05", "guild_raid_score_fix", None, "always on", "Guild Raid 64-bit scores"),
        Feature(
            "07.06",
            "guild_raid_fire_support",
            "var_guild_raid_fire_support",
            "--guild-raid-fire-support",
            "Guild Raid Fire Support 100% HP and minion-aware auto-cast",
        ),
        Feature(
            "07.07",
            "guild_raid_skills_max",
            "var_guild_raid_skills_max",
            "--guild-raid-skills-max",
            "Guild Raid skills maxed (1M Shelling, 100% DR/HP/MP, 20 dispels)",
        ),
        Feature(
            "07.08",
            "guild_raid_boss_no_counter",
            "var_guild_raid_boss_no_counter",
            "--guild-raid-boss-no-counter",
            "Guild Raid boss 0% counterattack rate",
        ),
        Feature(
            "07.09",
            "guild_raid_protection_persist",
            "var_guild_raid_protection_persist",
            "--guild-raid-protection-persist",
            "Guild Raid Absolute Protection persists for all hits",
        ),
        Feature(
            "07.10",
            "guild_raid_skill_turn_gate",
            None,
            "always on",
            "Guild Raid lord skills auto-cast at most once per turn (Fire Support untouched)",
        ),
        Feature(
            "07.11",
            "guild_raid_boss_no_debuff_resist",
            "var_guild_raid_boss_no_debuff_resist",
            "--guild-raid-boss-no-debuff-resist",
            "Guild Raid boss 0% DR (damage reduction / defence), opt-in; not debuff resistance",
        ),
        Feature(
            "07.12",
            "guild_raid_boss_no_immunities",
            "var_guild_raid_boss_no_immunities",
            "--guild-raid-boss-no-immunities",
            "Guild Raid boss remove Decrease Defense, HP% DMG, and Weakening immunities",
        ),
        Feature(
            "07.13",
            "guild_raid_boss_no_resist",
            "var_guild_raid_boss_no_resist",
            "--guild-raid-boss-no-resist",
            "Guild Raid boss 0% debuff resistance (effect 127), so non-immune debuffs always land",
        ),
        Feature(
            "07.14",
            "guild_raid_mercenary_gems",
            None,
            "always on",
            "Guild Raid mercenary gem bridge (remaps synthetic negative equip_idx so gems apply)",
        ),
    )),
    FeatureGroup("08", "Language, network and build", (
        Feature("08.01", "english_localization", "var_english", "--english", "English localization"),
        Feature("08.02", "align_16k", "var_align_16k", "--no-16k", "16 KB alignment"),
        Feature("08.03", "no_win_box", None, "always on", "Hide phantom Coocoo boxes"),
        Feature("08.04", "lan_redirect", None, "--lan", "LAN server redirect"),
        Feature("08.05", "allow_unknown", None, "--force", "Allow non-reference APK"),
        Feature("08.06", "hero_exp_cap", None, "always on", "Hero EXP cap and Limit Break floor"),
        Feature("08.07", "convert_hex_guard", None, "always on", "Non-hex inventory sync guard (KB-001)"),
        Feature("08.08", "dungeon_recom_info", None, "always on", "Safe `DUNGEON_RECOM_INFO` response"),
        Feature("08.09", "riddle_merc_cancel_fix", None, "always on", "VIP Mystery Dungeon mercenary cancel ticket fix"),
        Feature("08.10", "dungeon_retreat_fix", None, "always on", "Dungeon retreat/defeat result fix (no false -101)"),
        Feature("08.11", "expedition_resend_fix", None, "always on", "Expedition re-send mercenary-in-use fix (no false -133)"),
        Feature("08.12", "daily_reset_battle_fix", None, "always on", "Guild Raid / Unknown Paradise / Arena mid-battle daily/weekly reset fix (no false -101)"),
        Feature("08.13", "event_shop_always_open", None, "always on", "Event Shop always open (unbounded period; daily purchase limits unchanged)"),
        Feature("08.14", "friend_delete_limit", None, "always on", "Unlimited daily friend deletions (client cap raised from 5 to 500)"),
    )),
    FeatureGroup("12", "Original hero modifications", (
        Feature("12.01", "alex_awakening", "var_alex_awakening", "--alex-awakening", "Alex Awakening: Destiny Lance"),
        Feature("12.02", "alex_rebalance", "var_alex_rebalance", "--alex-rebalance", "Alex Skill, Passive & Awake Rebalance (Skill 1 = Skill 2 geometry; Skill 2 reduces Defense)"),
        Feature("12.03", "alex_heros_mark", "var_alex_heros_mark", "--alex-heros-mark", "Alex's Hero's Mark — The Unbroken Lance"),
        Feature("12.04", "sione_awakening", "var_sione_awakening", "--sione-awakening", "Sione Awakening: Your worst nightmare"),
        Feature("12.05", "sione_rebalance", "var_sione_rebalance", "--sione-rebalance", "Sione Passive (30k Atk stack) & Poison Terrain Rebalance"),
        Feature("12.06", "sione_heros_mark", "var_sione_heros_mark", "--sione-heros-mark", "Sione's Hero's Mark — Black Bride's Book"),
        Feature("12.07", "mp_gem_bonus", "var_mp_gem_bonus", "--mp-gem-bonus", "MP Gem Bonus (Max MP from MP gems)"),
        Feature("12.08", "awake_animation_clips", "var_awake_animation_clips", "--awake-animation-clips", "Alex, Sione & Kitty Simplified Awake Animations"),
        Feature("12.09", "kitty_awakening", "var_kitty_awakening", "--kitty-awakening", "Kitty Awakening: Overdrive Cannonball"),
        Feature("12.10", "kitty_rebalance", "var_kitty_rebalance", "--kitty-rebalance", "Kitty Skills 1-3, Passive & Lava Terrain Rebalance"),
        Feature("12.11", "kitty_heros_mark", "var_kitty_heros_mark", "--kitty-heros-mark", "Kitty's Hero's Mark — Molten Core"),
        Feature("12.12", "endorsi_reflect_duration", "var_endorsi_reflect_duration", "--endorsi-reflect-duration", "Endorsi Skill 2 Reflect Duration (2 turns)"),
        Feature("12.13", "lucas_awakening", "var_lucas_awakening", "--lucas-awakening", "Lucas Awakening: Waaagaaarrrrr"),
        Feature("12.14", "lucas_rebalance", "var_lucas_rebalance", "--lucas-rebalance", "Lucas Skills 1-3 & Passive Rebalance"),
        Feature("12.15", "lucas_heros_mark", "var_lucas_heros_mark", "--lucas-heros-mark", "Lucas's Hero's Mark — Kraaagrr?"),
    )),
    FeatureGroup("13", "Heroes and traits", (
        Feature("13.01", "trait_max_quality", "var_trait_max_quality", "--trait-max-quality", "Traits: Max quality on every roll"),
        Feature("13.02", "trait_allow_duplicates", "var_trait_allow_duplicates", "--trait-allow-duplicates", "Allow duplicate hero traits across slots"),
        Feature("13.03", "limit_break_step_10", "var_limit_break_step_10", "--limit-break-step-10", "Limit Break opens +10 levels per step (to Lv 120)"),
        Feature("13.04", "trait_multi_unique", "var_trait_multi_unique", "--trait-multi-unique", "Traits: Multi-roll batch never repeats attributes"),
        Feature("13.05", "trait_immunity_weight_x2", "var_trait_immunity_weight_x2", "--trait-immunity-weight-x2", "Traits: Double immunity weights (Slots 3-5)"),
        Feature("13.06", "basic_skill_max", "var_basic_skill_max", "--basic-skill-max", "Basic skills 1-4 one-click max upgrade toward Lv. 10"),
        Feature("13.07", "hp_percent_buff_caps", "var_hp_percent_buff_caps", "--hp-percent-buff-caps", "HP-percent buff cap multipliers: Attack ×25, Defense ×2 (375,000 / 250,000 / 10,000 / 12,000; boss variants keep the stock caps)"),
        Feature("13.08", "hero_flat_rebalance", "var_hero_flat_rebalance", "--hero-flat-rebalance", "Hero flat-attribute rebalance (53 heroes)"),
    )),
    FeatureGroup("14", "Auto-battle AI", (
        Feature("14.01", "merlin_auto_support", "var_merlin_auto_support", "--merlin-auto-support", "Merlin Slot-1 Auto Mode: Awake, then Magic infusion (strongest Awakening first), before bonus or item cells"),
    )),
    FeatureGroup("15", "Sia campaign", (
        Feature("15.01", "sia_difficulty_consistency", "var_sia_difficulty_consistency", "--sia-difficulty-consistency", "Sia Hard/Hell rewards, CP/levels and Geumhwa fixes"),
        Feature("15.02", "phamise_hard_hell", "var_phamise_hard_hell", "--phamise-hard-hell", "Phamise (Island 9) Hard/Hell"),
    )),
    FeatureGroup("16", "Ark campaign", (
        Feature("16.01", "ark_hard_hell", "var_ark_hard_hell", "--ark-hard-hell", "Ark (First Continent) Hard/Hell"),
    )),
    FeatureGroup("17", "Tower rankings", (
        Feature("17.01", "tower_ranking_delay", "var_tower_ranking_delay", "--tower-ranking-delay", "Tower of Heaven and Tower of Dawn bot rankings open empty and stay empty until the last day of the period"),
        Feature("17.02", "tower_weekly_reset", "var_tower_weekly_reset", "--tower-weekly-reset", "Tower of Heaven clears reset every Monday 00:00 UTC"),
    )),
)


DEV_GROUPS = (
    FeatureGroup("09", "Development: telemetry and controls", (
        Feature("09.01", "dev.enabled", "var_dev_enabled", "--dev", "Enable development build"),
        Feature("09.02", "dev.log_dispatch", "var_dev_log", "--dev-log", "Dispatch request logging"),
        Feature("09.03", "dev.hit_counters", "var_dev_counters", "--dev-counters", "Execution counters"),
        Feature("09.04", "dev.handler_timing", "var_dev_timing", "--dev-timing", "Handler timing"),
        Feature("09.05", "dev.log_body_limit", "var_dev_log_limit", "--dev-log-limit", "Log body size limit"),
        Feature("09.06", "dev.log_commands", "var_dev_log_commands", "--dev-log-commands", "Command filter (offline only)"),
    )),
    FeatureGroup("10", "Development: tools", (
        Feature("10.02", "dev.keep_version", "var_dev_keep_version", "--dev-keep-version", "Keep manifest version"),
        Feature("10.03", "dev.build_marker", "var_dev_marker", "--dev-marker", "Build marker"),
        Feature("10.04", "dev.log_responses", "var_dev_log_response", "--dev-log-response", "Response body logging"),
        Feature("10.05", "dev.dev_endpoint", "var_dev_endpoint", "--dev-endpoint", "DEV_DUMP endpoint"),
    )),
)


def feature_by_field(field: str) -> Feature:
    """Return the unique feature with this patch option field."""
    return next(feature for group in (*FEATURE_GROUPS, *DEV_GROUPS)
                for feature in group.features if feature.field == field)
