# Grouped Feature Catalog

This is the canonical index of GUI feature numbers for FWT Reborn Patch 2.5.81. The same IDs appear in the graphical interface. For code locations, byte sequences and validation history, see [PATCH_SPEC.md](PATCH_SPEC.md).

IDs are stable references, not positions: never renumber or reuse an ID. If a feature moves to another group, keep its existing ID; its prefix identifies the group in which it was first assigned. Add new items with a new number in the relevant group and update `gui/feature_catalog.py` and this catalog together. The parity tests verify the mapping.

`--all` enables the gameplay and localization options in groups 01–08, 12–16, uses the 50/30/20 summon profile and rune factor 10, and keeps 16 KB alignment. LAN is selected separately. The 70/20/10 profile can replace the default by combining `--all --summon-rates`. For hero limit breaks, `--all` selects the flat cost (`06.09`) unless `--limit-break-cost-tenth` (`06.06`) is passed.

## 01 — Campaign, expeditions and modes

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 01.01 | Campaign gold and drops x10 | `--campaign-gold` | `campaign_gold` | `var_gold` | Yes |
| 01.02 | Campaign experience x10 | `--campaign-xp` | `campaign_xp` | `var_xp` | Yes |
| 01.03 | Remove equipment drops (Equipment Maze 1-10 keep theirs) | `--no-equip-drops` | `no_equip_drops` | `var_no_equip_drops` | Yes |
| 01.04 | Hero gene drop priority | `--gene-priority` | `gene_priority` | `var_gene` | Yes |
| 01.05 | Expedition rewards x10 | `--expeditions` | `expedition_bonus` | `var_expedition` | Yes |
| 01.06 | Six game mode drops x10 | `--mode-drops-x10` | `mode_drops_x10` | `var_mode_drops_x10` | Yes |
| 01.07 | Campaign event coins x10 | `--event-coin-x10` | `event_coin_x10` | `var_event_coin_x10` | Yes |
| 01.08 | Devil's Soul EXP boost x10 | `--devil-boost-x10` | `devil_boost_x10` | `var_devil_boost_x10` | Yes |
| 01.09 | Coocoo EXP bonus x2 | `--coocoo-exp-x2` | `coocoo_exp_x2` | `var_coocoo_exp_x2` | Yes |
| 01.10 | Coocoo drop level x2 | `--coocoo-level-x2` | `coocoo_level_x2` | `var_coocoo_level_x2` | Yes |
| 01.11 | Story dialogue Skip button (reuses native `ScenarioSkipButton` in Story / `SubScenario` dialogues) | `--story-skip-button` | `story_skip_button` | `var_story_skip_button` | Yes |

## 02 — Summons and shops

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 02.01 | Summon profile 70/20/10 | `--summon-rates` | `summon_rates` | `var_summon` | Alternative |
| 02.02 | Summon profile 50/30/20 | `--summon-50-30-20` | `summon_rates_50_30_20` | `var_summon_50_30_20` | Yes |
| 02.03 | Event shop 90% discount (Special Product tab ÷100 from stock, i.e. 1/10 of earlier 90%-off prices) | `--event-discount` | `event_discount` | `var_event_discount` | Yes |
| 02.04 | Hero gene packs (98x Event / 10x Honor+Ancient, limit 232/day) & Unknown Paradise 6105 unlimited lock fix | `--event-gene-unlimited` | `event_gene_unlimited` | `var_event_gene_unlimited` | Yes |
| 02.05 | Daily event shop limits | `--event-limits-daily` | `event_limits_daily` | `var_event_limits_daily` | Yes |
| 02.06 | Campaign shop 90% discount (including valid category-6 coin prices) | `--campaign-shop-discount` | `campaign_shop_discount` | `var_campaign_shop_discount` | Yes |
| 02.07 | Mythical Stone in Event Shop | `--mythical-stone-shop` | `mythical_stone_shop` | `var_mythical_stone_shop` | Yes ([KB-001](KNOWN_BUGS.md), resolved in 2.5.55) |
| 02.08 | Complete Costume Packages: one copy of each eligible owned costume (skipping costumes with `upgrade_costume >= 5`); each package up to 10 times daily | `--costume-packages-all` | `costume_packages_all` | `var_costume_packages_all` | Yes |
| 02.09 | Evan and Alex Shop Offers: unlimited genes (5 event coins / 1 medal); Honor Shop 100 Diamonds | `--hero-shop-offers` | `hero_shop_offers` | `var_hero_shop_offers` | Yes |
| 02.10 | Surprise Transcendence Package 2 (10 Ultimate and 10 Universal tickets for 500 diamonds) | `--surprise-transcendence-package` | `surprise_transcendence_package` | `var_surprise_transcendence_package` | Yes |
| 02.11 | Event Shop Perfect Gene (10x100/day = 1,000/day) | `--event-perfect-gene-1000` | `event_perfect_gene_1000` | `var_event_perfect_gene_1000` | Yes |
| 02.12 | Event Shop Gemstones (Red/Green/Blue, 5 coins, 100/day each) and Limited Edition order 21–30 | `--gemstone-shop` | `gemstone_shop` | `var_gemstone_shop` | Yes |
| 02.13 | Premium Shop thematic package organization (112/111/215/185) & Lv.6 Gem packs x10 (30 per 200 crystals) | `--premium-shop-rebalance` | `premium_shop_rebalance` | `var_premium_shop_rebalance` | Yes |
| 02.14 | Costume Shop 90% discount (all hero and Lord costumes) | `--costume-shop-discount` | `costume_shop_discount` | `var_costume_shop_discount` | Yes |

## 03 — Equipment, soulgear and costumes

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 03.01 | Recycling grants 6-star equipment | `--recycle-six-star` | `recycle_six_star` | `var_recycle_six_star` | Yes |
| 03.02 | Max quality on every option roll (pink, including when combined with 03.05) | `--option-max-attributes` | `option_max_attributes` | `var_option_max_attributes` | Yes |
| 03.03 | Preserve locked equipment options | Always on | Built-in fix | None | Always |
| 03.04 | One Modification Stone | `--equipment-single-mod-stone` | `equipment_single_mod_stone` | `var_equipment_single_mod_stone` | Yes |
| 03.05 | Percentage-only equipment options (excludes direct and scaled flat values) | `--equipment-percent-options` | `equipment_percent_options` | `var_equipment_percent_options` | Yes |
| 03.06 | Guaranteed +9 to +10 upgrade | `--equipment-upgrade-10-guarantee` | `equipment_upgrade_10_guarantee` | `var_equipment_upgrade_10_guarantee` | Yes |
| 03.07 | Guaranteed +21 to +26 upgrades | `--upgrade-no-fail` | `upgrade_no_fail_above_20` | `var_upgrade_no_fail_above_20` | Yes |
| 03.08 | One Black Hammer per attempt | `--single-black-hammer` | `single_black_hammer` | `var_single_black_hammer` | Yes |
| 03.09 | Guaranteed soulgear enchant | `--soulgear-enchant-always` | `soulgear_enchant_always` | `var_soulgear_enchant_always` | Yes |
| 03.10 | Restore Sacred Lands set (grade fix + ★6 ticket lists 10003/10006) | `--sacred-lands-restore` | `sacred_lands_restore` | `var_sacred_lands_restore` | Yes |
| 03.11 | One hammer per equipment tier | `--equipment-tier-upgrades` | `equipment_tier_upgrades` | `var_equipment_tier_upgrades` | Yes |
| 03.12 | Equipment Guaranteed Enhancement reaches +10 | `--equipment-guaranteed-10` | `equipment_guaranteed_10` | `var_equipment_guaranteed_10` | Yes |
| 03.13 | Soul Gear Enhance one-click max (+10, total cost) | `--soulgear-enhance-max` | `soulgear_enhance_max` | `var_soulgear_enhance_max` | Yes |
| 03.14 | Soul Gear Upgrade one-click max (Lv 5, step-1 price) | `--soulgear-upgrade-max` | `soulgear_upgrade_max` | `var_soulgear_upgrade_max` | Yes |
| 03.15 | Costume Enchant one-click max (+10, step-1 price) | `--costume-enchant-max` | `costume_enchant_max` | `var_costume_enchant_max` | Yes |
| 03.16 | Costume Upgrade one-click max (Lv 5, step-1 price) | `--costume-upgrade-max` | `costume_upgrade_max` | `var_costume_upgrade_max` | Yes |
| 03.17 | Guild Raid set buffs (Hail to the Lord! & Peace of Mind) | `--guild-raid-set-buffs` | `guild_raid_set_buffs` | `var_guild_raid_set_buffs` | Yes |
| 03.18 | Equipment set flat-attribute rebalance (issue #21 multipliers × star factor, rounded up to base 50; MP and MP regen: base 10) | `--equipment-flat-rebalance` | `equipment_flat_rebalance` | `var_equipment_flat_rebalance` | Yes |
| 03.19 | Equipment set Mastery and Counter-attack flat rebalance (issue #23 multiplier ×2, rounded up to base 50) | `--equipment-mastery-counter-rebalance` | `equipment_mastery_counter_rebalance` | `var_equipment_mastery_counter_rebalance` | Yes |
| 03.20 | Set selection ticket completion: 27 icon-bearing sets (7 ★4 + 18 ★5 + 2 ★6) inserted in slot order | `--set-ticket-completion` | `set_ticket_completion` | `var_set_ticket_completion` | Yes |
| 03.21 | Equipment Book: show icon-bearing hidden sets (issue #19) | `--equipment-book-all-sets` | `equipment_book_all_sets` | `var_equipment_book_all_sets` | Yes |
| 03.22 | Hero-exclusive set ticket completion (6 sets left, issue #26, opt-in) | `--hero-exclusive-set-tickets` | `hero_exclusive_set_tickets` | `var_hero_exclusive_set_tickets` | No (opt-in; not in `--all`) |
| 03.23 | Server summon pool completion: 24 non-hero 4★/5★ sets (issue #24) | `--summon-pool-completion` | `summon_pool_completion` | `var_summon_pool_completion` | Yes |
| 03.24 | Tower-of-Dawn 6★ rotation pairs (5505/5506/5507), opt-in, outside --all | `--tod-hell-six-star-sets` | `tod_hell_six_star_sets` | `var_tod_hell_six_star_sets` | No (opt-in; not in `--all`) |
| 03.27 | Equipment Maze 1-10: equipment only, full star-tier pool | `--equipment-maze-drops` | `equipment_maze_drops` | `var_equipment_maze_drops` | Yes |
| 03.28 | Set tickets redeem every set their client list shows | Always on | Built-in fix | None | Always |
| 03.29 | Alchemy recycle points halved (kBase/kBonus) | `--alchemy-points-half` | `alchemy_points_half` | `var_alchemy_points_half` | Yes |
| 03.30 | Fast inventory expansion (+100 slots per purchase for 100 crystals): Equipment 1,000 / Monster 600 / Rune 200 / Friend 500 | `--fast-inventory-expansion` | `fast_inventory_expansion` | `var_fast_inventory_expansion` | Yes |
| 03.31 | Allow 4★ and 5★ equipment to transcend from +15 to +26 (60%/75% stock scaling, issue #18) | `--transcend-4-5-star-26` | `transcend_4_5_star_26` | `var_transcend_4_5_star_26` | Yes |
| 03.32 | Multi Extraction: add 4★/5★ grade rows and Unique/Legendary quality rows, raise batch cap from 25 to 99 | `--multi-extraction-expanded` | `multi_extraction_expanded` | `var_multi_extraction_expanded` | Yes |
| 03.33 | Alchemy extraction selection reset (Cancel + Multi Extraction rejection) | Always on | Built-in fix | None | Always |

> **Retired ID `03.25`:** reserved for an abandoned attempt to repoint three unused shop rows for
> Camilla's duplicated crystal pack (which could not be freed safely). Never shipped; do not reuse
> the ID. Its relevant hero-exclusive sets were folded into `03.20`/`03.22`.

## 04 — Runes

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 04.01 | Rune box random type | `--rune-box-random-type` | `rune_box_random_type` | `var_rune_box_random_type` | Yes |
| 04.02 | Rune box random slot and type | `--rune-box-random-roll` | `rune_box_random_roll` | `var_rune_box_random_roll` | Yes |
| 04.03 | Rune attribute mastery bias and percentage-only rolls | `--rune-quality-factor N` | `rune_quality_factor` | `var_rune_quality_x10` | Yes, N=10 |
| 04.04 | Rune maximum mastery row and top-quality rolls | `--rune-option-quality` | `rune_option_quality` | `var_rune_option_quality` | Yes |
| 04.05 | Rune upgrades +12..+15 always succeed and cost a tenth | `--rune-upgrade` | `rune_upgrade_discount` | `var_rune_upgrade_discount` | Yes |
| 04.06 | 4★ rune attribute reveal (Pink +12 at grant, +% Boss Damage guaranteed once in slots 1–3; 1★–3★ stock) | `--rune-reveal` | `rune_reveal` | `var_rune_reveal` | Yes |
| 04.07 | Rune max-level gold upgrade (one-click jump to 5★ +15) | `--rune-max-upgrade` | `rune_max_upgrade` | `var_rune_max_upgrade` | Yes |
| 04.08 | Rune guaranteed upgrade reaches +15 instead of +12 | `--rune-guaranteed-15` | `rune_guaranteed_15` | `var_rune_guaranteed_15` | No (opt-in) |

## 05 — Gems

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 05.01 | Gem mining x10 | `--gem-mining-x10` | `gem_mining_x10` | `var_gem_mining_x10` | Yes |
| 05.02 | Gem mining type filter | `--gem-mining-types` | `gem_mining_types` | `var_gem_mining_types` | Yes |
| 05.03 | Level 6 gems | `--gem-level6` | `gem_level6` | `var_gem_level6` | Yes |
| 05.04 | Gem upgrade gold cost halved | `--gem-upgrade-gold-half` | `gem_upgrade_gold_half` | `var_gem_upgrade_gold_half` | Yes |
| 05.05 | One Dragon Fang opens all 3 gem slots | `--single-gem-fang` | `single_gem_fang` | `var_single_gem_fang` | Yes |
| 05.06 | Gem upgrade +/- hold repeat and minus zero-to-max (issue #20) | `--gem-upgrade-buttons` | `gem_upgrade_controls` | `var_gem_upgrade_controls` | Yes |

## 06 — Resources and upgrade costs

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 06.01 | Energy Flask x10 stamina | `--energy-flask-x10` | `energy_flask_x10` | `var_energy_flask_x10` | Yes |
| 06.02 | Gold Cylinder x10 gold | `--gold-cylinder-x10` | `gold_cylinder_x10` | `var_gold_cylinder_x10` | Yes |
| 06.03 | Mana Stone Compactor x10 mana | `--mana-cylinder-x10` | `mana_cylinder_x10` | `var_mana_cylinder_x10` | Yes |
| 06.04 | Dungeon stamina cost halved | `--stamina-cost-half` | `stamina_cost_half` | `var_stamina_cost_half` | Yes |
| 06.05 | Stamina potion restores 1000 | `--stamina-potion-1000` | `stamina_potion_1000` | `var_stamina_potion_1000` | Yes |
| 06.06 | Hero limit break 90% discount | `--limit-break-cost-tenth` | `limit_break_cost_tenth` | `var_limit_break_cost_tenth` | No (superseded by 06.09) |
| 06.07 | Battleship parts 90% discount | `--ship-parts-90-off` | `ship_parts_90_off` | `var_ship_parts_90_off` | Yes |
| 06.08 | Core crystal skills 90% discount | `--crystal-skill-90-off` | `crystal_skill_90_off` | `var_crystal_skill_90_off` | Yes |
| 06.09 | Flat hero limit break cost (1M gold + 100 Balance Jade) | `--limit-break-cost-fixed` | `limit_break_cost_fixed` | `var_limit_break_cost_fixed` | Yes |
| 06.10 | Unknown Paradise Full Ship Repair | `--worldboss-full-ship-repair` | `worldboss_full_ship_repair` | `var_worldboss_full_ship_repair` | Yes |
| 06.11 | Energy Flask 5-hour claim windows (12:00-17:00 & 18:00-23:00) | `--energy-flask-5h` | `energy_flask_5h` | `var_energy_flask_5h` | Yes |
| 06.12 | Max Stamina cap raised from 30,000 to 1,048,576 (>999,999) | `--max-stamina-999k` | `max_stamina_999k` | `var_max_stamina_999k` | Yes |

## 07 — Battle Arena and Guild Raid

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 07.01 | Battle Arena team save fix | Always on | Built-in fix | None | Always |
| 07.02 | Battle Arena Save button fix | Always on | Built-in fix | None | Always |
| 07.03 | Guild Raid own mercenary | `--guild-raid-mercenary` | `guild_raid_mercenary` | `var_guild_raid_mercenary` | Yes |
| 07.04 | Guild Raid rewards x10 | `--guild-raid-reward-x10` | `guild_raid_reward_x10` | `var_guild_raid_reward_x10` | Yes |
| 07.05 | Guild Raid 64-bit scores | Always on | Built-in fix | None | Always |
| 07.06 | Guild Raid Fire Support 100% HP and minion-aware auto-cast | `--guild-raid-fire-support` | `guild_raid_fire_support` | `var_guild_raid_fire_support` | Yes |
| 07.07 | Guild Raid skills maxed (1M Shelling, 100% DR/HP/MP, 20 dispels) | `--guild-raid-skills-max` | `guild_raid_skills_max` | `var_guild_raid_skills_max` | Yes |
| 07.08 | Guild Raid boss 0% counterattack rate | `--guild-raid-boss-no-counter` | `guild_raid_boss_no_counter` | `var_guild_raid_boss_no_counter` | Yes |
| 07.09 | Guild Raid Absolute Protection persists for all hits | `--guild-raid-protection-persist` | `guild_raid_protection_persist` | `var_guild_raid_protection_persist` | Yes |
| 07.10 | Guild Raid lord skills auto-cast at most once per turn (Fire Support untouched) | Always on | Built-in fix | None | Always |
| 07.11 | Guild Raid boss 0% DR (damage reduction / defence), opt-in; not debuff resistance | `--guild-raid-boss-no-debuff-resist` | `guild_raid_boss_no_debuff_resist` | `var_guild_raid_boss_no_debuff_resist` | Opt-in |
| 07.12 | Guild Raid boss remove Decrease Defense, HP% DMG, and Weakening immunities | `--guild-raid-boss-no-immunities` | `guild_raid_boss_no_immunities` | `var_guild_raid_boss_no_immunities` | Yes |
| 07.13 | Guild Raid boss 0% debuff resistance (effect 127), so non-immune debuffs always land | `--guild-raid-boss-no-resist` | `guild_raid_boss_no_resist` | `var_guild_raid_boss_no_resist` | Yes |
| 07.14 | Guild Raid mercenary gem bridge (remaps synthetic negative equip_idx so gems apply) | Always on | Built-in fix | None | Always |

07.03 uses the configured weekday hero; if absent or invalid, it keeps the
selected guild mercenary. A hero without a costume remains valid. 07.14 is a
permanent fix (always on, no toggle) so socketed gems apply on cloned Guild Raid
mercenaries.

## 08 — Language, network and build

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 08.01 | English localization (UI, Summon, Shop, mini-shops, server strings & client tables) | `--english` | `english_localization` | `var_english` | Yes |
| 08.02 | 16 KB alignment | `--no-16k` disables | `align_16k` | `var_align_16k` | Default on |
| 08.03 | Hide phantom Coocoo boxes and disable bonus boxes in hero-gene Subjugation | Always on | Built-in fix | None | Always |
| 08.04 | LAN server redirect | `--lan` | `lan_redirect` | `net_mode_var` | No |
| 08.05 | Allow non-reference APK | `--force` | `allow_unknown` | `var_force` | No |
| 08.06 | Hero EXP cap and Limit Break floor | Always on | Built-in fix | None | Always |
| 08.07 | Non-hex inventory sync guard (KB-001) | Always on | Built-in fix | None | Always |
| 08.08 | Safe `DUNGEON_RECOM_INFO` response (empty `recom_list`, no state snapshot) | Always on | Built-in fix | None | Always |
| 08.09 | VIP Mystery Dungeon mercenary cancel ticket fix | Always on | Built-in fix | None | Always |
| 08.10 | Dungeon retreat/defeat result fix (no false -101) | Always on | Built-in fix | None | Always |
| 08.11 | Expedition re-send mercenary-in-use fix (no false -133) | Always on | Built-in fix | None | Always |
| 08.12 | Guild Raid / Unknown Paradise / Arena mid-battle daily/weekly reset fix (no false -101) | Always on | Built-in fix | None | Always |
| 08.13 | Event Shop always open (unbounded period; daily purchase limits unchanged) | Always on | Built-in fix | None | Always |
| 08.14 | Unlimited daily friend deletions (client cap raised from 5 to 500) | Always on | Built-in fix | None | Always |

## 12 — Original hero modifications

See the [Awakening guide](HERO_AWAKENING_GUIDE.md), [Skill rebalance guide](SKILL_REBALANCE_GUIDE.md), and [Hero's Mark guide](HEROS_MARK_GUIDE.md) for details.

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 12.01 | Alex Awakening: Destiny Lance | `--alex-awakening` | `alex_awakening` | `var_alex_awakening` | Yes |
| 12.02 | Alex Skill, Passive & Awake Rebalance (Skill 1 = Skill 2 geometry; Skill 2 reduces Defense) | `--alex-rebalance` | `alex_rebalance` | `var_alex_rebalance` | Yes |
| 12.03 | Alex's Hero's Mark — The Unbroken Lance | `--alex-heros-mark` | `alex_heros_mark` | `var_alex_heros_mark` | Yes |
| 12.04 | Sione Awakening: Your worst nightmare | `--sione-awakening` | `sione_awakening` | `var_sione_awakening` | Yes |
| 12.05 | Sione Passive (30k Atk stack) & Poison Terrain Rebalance | `--sione-rebalance` | `sione_rebalance` | `var_sione_rebalance` | Yes |
| 12.06 | Sione's Hero's Mark — Black Bride's Book | `--sione-heros-mark` | `sione_heros_mark` | `var_sione_heros_mark` | Yes |
| 12.07 | MP Gem Bonus (Max MP from MP gems) | `--mp-gem-bonus` | `mp_gem_bonus` | `var_mp_gem_bonus` | No (opt-in) |
| 12.08 | Alex, Sione & Kitty Simplified Awake Animations (`Paladin_Skill3` <- `Dominic_Skill3`, `Scione_Skill3` <- `Dojin_Skill3`, `AndroidGirl_Skill3` <- `AndroidGirl_Skill2`) | `--awake-animation-clips` | `awake_animation_clips` | `var_awake_animation_clips` | Yes |
| 12.09 | Kitty Awakening: Overdrive Cannonball (`0x110065 -> 0x110066`, Rock/Red stones, 6★ `_hpf=347`/`_apf=107.4`, MoMo Awake kit with Passive Reset) | `--kitty-awakening` | `kitty_awakening` | `var_kitty_awakening` | Yes |
| 12.10 | Kitty Skills 1-3, Passive & Lava Terrain Rebalance (S1 135-200% Sione range / Amora 3×3 AoE; S2 160-200% resolved face-away → 5-tile push → Stun → damage; S3 200-250% + 60-100% DoT + 20-40% Weaken; Passive +0.5-5% Atk/enemy, +1-10% Atk on Lava terrain, 2-20% MAX HP every turn; Glacier + Lava) | `--kitty-rebalance` | `kitty_rebalance` | `var_kitty_rebalance` | Yes |
| 12.11 | Kitty's Hero's Mark — Molten Core (`0x11006110`, MoMo donor, +5%-20% Awake damage, `>= 2` Lava heroes party +10% ATK & +10% Final Skill Power; Lv10 runtime hook turns all Kitty skills' tiles into Lava, and for Skills 2-3 also the tile she stands on) | `--kitty-heros-mark` | `kitty_heros_mark` | `var_kitty_heros_mark` | Yes |
| 12.12 | Endorsi Skill 2 Reflect Duration (2 turns) (`_turnEnd = 1`, 37.5% Damage Reflection and 80% Charming last 2 turns; skills `1052739` / `3149891` in all 8 `skilldata` bundles) | `--endorsi-reflect-duration` | `endorsi_reflect_duration` | `var_endorsi_reflect_duration` | Yes |
| 12.13 | Lucas Awakening: Waaagaaarrrrr (`0x130715 -> 0x130716`, Paper/Blue stones, 6★ `_hpf=347`/`_apf=78.4`, Woryeong Awake kit, cut-in FX; Lv1→Lv10 scaling: 330%→450% damage, 55%→100% Final Skill Power, 22%→40% damage taken) | `--lucas-awakening` | `lucas_awakening` | `var_lucas_awakening` | Yes |
| 12.14 | Lucas Skills 1-3 & Passive Rebalance (S1 160% max + Infection + 2,000 flat defense ignore; S2 180% max + enemy-only DoT + enemy/ally Infection + party max-HP Attack buff with 3+ Infected; S3 205% max + Woryeong Skill 2 range/AoE + all-enemy Defense down + 5,000 flat defense ignore with 4+ Infected; Passive 2-tile ally/enemy Infection, 1.3%→4% Attack per Infected up to 40%, HP cap 40%, 25% enemy Defense down within 1 tile while 3+ Infected exist (3+-Infected precondition-150 passive links to StartTurn helpers 1050391/1050392; 1-tile Square_Self, SkillEffectType 132, precondition 97; runtime `finalEffectValueRatio` hook fixes active S2-buff/zombie precondition-150 values); Soul Gear wing bonuses are per-Infected HP/Attack (`@2-2@3-2`), threshold 5 Infected and Lv10 helper carries the 5-Infected zombie) | `--lucas-rebalance` | `lucas_rebalance` | `var_lucas_rebalance` | Yes |
| 12.15 | Lucas's Hero's Mark — Kraaagrr? (`0x13071110`, mark row, Skill 2 +1.5%-15% damage and +0.5%-5% additive max-HP Attack percentage points via exact `@4-2@2-2` tokens, >=2 Balance party +10% Final Skill Power and party-wide 4,000 enemy Defense ignore via native `IgnoreDefenceRateBuff`; stock Jenny Cowgirl / Wild West Girl sheriff-hat mark icon `UI_Icon_Markofhero_WesternGirl_01`) | `--lucas-heros-mark` | `lucas_heros_mark` | `var_lucas_heros_mark` | Yes |

## 13 — Heroes and traits

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 13.01 | Traits: Max quality on every roll (always pink / grade 5) | `--trait-max-quality` | `trait_max_quality` | `var_trait_max_quality` | Yes |
| 13.02 | Allow duplicate hero traits across slots | `--trait-allow-duplicates` | `trait_allow_duplicates` | `var_trait_allow_duplicates` | Yes |
| 13.03 | Limit Break opens +10 levels per step (to Lv 120) | `--limit-break-step-10` | `limit_break_step_10` | `var_limit_break_step_10` | Yes |
| 13.04 | Traits: Multi-roll batch never repeats attributes in one rolled list | `--trait-multi-unique` | `trait_multi_unique` | `var_trait_multi_unique` | Yes |
| 13.05 | Traits: Double immunity weights (Slots 3-5) (20,000 vs 10,000 normal) | `--trait-immunity-weight-x2` | `trait_immunity_weight_x2` | `var_trait_immunity_weight_x2` | Yes |
| 13.06 | Basic skills 1-4 one-click max upgrade toward Lv. 10 (one gene type per request; Awake stays +1) | `--basic-skill-max` | `basic_skill_max` | `var_basic_skill_max` | Yes |
| 13.07 | HP-percent buff cap multipliers: Attack ×25, Defense ×2 (375,000 / 250,000 / 10,000 / 12,000; boss variants keep the stock caps) | `--hp-percent-buff-caps` | `hp_percent_buff_caps` | `var_hp_percent_buff_caps` | Yes |
| 13.08 | Hero flat-attribute rebalance (53 heroes) — issue #22 | `--hero-flat-rebalance` | `hero_flat_rebalance` | `var_hero_flat_rebalance` | Yes |

## 14 — Auto-battle AI

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 14.01 | Merlin Slot-1 Auto Mode: Awake, then Magic infusion (strongest Awakening first), before bonus or item cells | `--merlin-auto-support` | `merlin_auto_support` | `var_merlin_auto_support` | Yes |

*Note: Historical sub-IDs `14.02` (prioritize skills before bonus/item cells) and `14.03` (strongest-Awakening damage tie-break) are bundled into `14.01` (`--merlin-auto-support`) and reserved against reuse.*

## 15 — Sia campaign

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 15.01 | Sia Hard/Hell rewards, CP/levels and Geumhwa fixes — Hard/Hell EXP (+3000/+10 Hard, +5000/+20 Hell), mana x2, stage 4/8 energy x2 and 50 first-clear crystals on all eight completed islands; recommended CP is 1.25× Normal on Hard and 1.5× Normal on Hell (rounded half-up), and monster levels follow Normal+250 (Hard) / Normal+500 (Hell); Geumhwa first clears corrected, its Hell stage 2 extra creature removed and its empty Hell stage 3 rebuilt from Hard | `--sia-difficulty-consistency` | `sia_difficulty_consistency` | `var_sia_difficulty_consistency` | Yes |
| 15.02 | Phamise (Island 9) Hard/Hell - keep the solo Hella stage 9-1 at stock strength (level 10, same HP/AP rates in Normal, Hard and Hell) and add Hard/Hell using the Geumhwa curve (level +250 per step, HP x1.8, AP x1.2 on stages 9-2..9-8; recommended CP 1.25× Normal on Hard and 1.5× Normal on Hell), 16 stage rows, 132 monster rows, 16 client `gamedata` map bundles (`_sub00`/`_sub01`), 16 map routes, 16 mission rows (Normal mission level normalized), 16 reward rows, Balance Jade table 114 on item-bearing stages, 16 first-clear rows of 50 crystals and 16 sweep-table rows so the Subjugation Ticket works on Hard/Hell | `--phamise-hard-hell` | `phamise_hard_hell` | `var_phamise_hard_hell` | Yes |

## 16 - Ark campaign

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 16.01 | Ark (First Continent) Hard/Hell - 11 combat regions and 123 stages gain Hard/Hell: 246 dungeon rows, 246 map routes, difficulty mission rows, 246 rewards with the Sia package (EXP, mana x2, milestone energy x2, Balance Jade table 114 on item-bearing stages) and 246 first clears of 50 crystals; existing stock Hard/Hell maps keep their layouts, the 45 missing bundles reuse the Normal map with Hard/Hell monster ids, and existing/new monsters receive the Sia level +250/+500 and HP/AP rate curve (Normal -1 rates treated as default 1.0); recommended CP is 1.25× Normal on Hard and 1.5× Normal on Hell | `--ark-hard-hell` | `ark_hard_hell` | `var_ark_hard_hell` | Yes |

## 17 - Tower rankings

| ID | Feature | CLI | PatchOptions field | GUI variable | `--all` |
|---|---|---|---|---|---|
| 17.01 | Tower of Heaven and Tower of Dawn bot rankings open empty and stay empty until the last day of the period: the three `top_ranking_opponents()` calls used by the Tower of Heaven page, Tower of Dawn (Infinity) page and Infinity local rank return no bot rows until Sunday UTC for Tower of Heaven (last day before the Monday weekly reset) and the last UTC day of the month for Tower of Dawn (matching `normalize_infinity_yymm`); player Infinity entries remain available and the stock `REQ_LORDS_RANK` / combat-power rankings stay unchanged; the date stubs call the real `time`/`gmtime_r` PLT slots and never corrupt caller memory | `--tower-ranking-delay` | `tower_ranking_delay` | `var_tower_ranking_delay` | Yes |
| 17.02 | Tower of Heaven clears reset every Monday 00:00 UTC (Sunday 21:00 in the game's UTC-3 reset timezone): new clear rows are stamped with the UTC week number and both clear-list filters ignore rows from earlier weeks, so an existing save whose 30 floors were all marked cleared becomes enterable again and progress rolls over weekly | `--tower-weekly-reset` | `tower_weekly_reset` | `var_tower_weekly_reset` | Yes |

## Development options

Groups 09–11 are for development builds and are not enabled by `--all`. The dev master switch is required for instrumentation. See [DEV_BUILD.md](DEV_BUILD.md) for details and limitations.

### 09 — Development: telemetry and controls

| ID | Feature | CLI | DevOptions field | GUI variable | Status |
|---|---|---|---|---|---|
| 09.01 | Enable development build | `--dev` | `dev.enabled` | `var_dev_enabled` | Available |
| 09.02 | Dispatch request logging | `--dev-log` | `dev.log_dispatch` | `var_dev_log` | Available |
| 09.03 | Execution counters | `--dev-counters` | `dev.hit_counters` | `var_dev_counters` | Available |
| 09.04 | Handler timing | `--dev-timing` | `dev.handler_timing` | `var_dev_timing` | Available |
| 09.05 | Log body size limit | `--dev-log-limit BYTES` | `dev.log_body_limit` | `var_dev_log_limit` | Available |
| 09.06 | Command filter (offline only) | `--dev-log-commands CSV` | `dev.log_commands` | `var_dev_log_commands` | Offline filtering only |

### 10 — Development: tools

| ID | Feature | CLI | DevOptions field | GUI variable | Status |
|---|---|---|---|---|---|
| 10.02 | Keep manifest version | `--dev-keep-version` | `dev.keep_version` | `var_dev_keep_version` | Available |
| 10.03 | Build marker | `--dev-marker` | `dev.build_marker` | `var_dev_marker` | Available |
| 10.04 | Response body logging | `--dev-log-response` | `dev.log_responses` | `var_dev_log_response` | Available |
| 10.05 | DEV_DUMP endpoint | `--dev-endpoint` | `dev.dev_endpoint` | `var_dev_endpoint` | Available |

*Note: Historical IDs `10.01` (`--dev-debuggable`, blocked by AppSealing at runtime), `11.01` (`--dev-snapshots`, unimplemented placeholder), `11.02` (`--lab-traps`, unimplemented placeholder) and `03.26` (★3 set selection ticket, withdrawn in 2.5.75 once the Equipment Maze `03.27` became the ★1-★5 equipment source: the ticket lost its shop offer and the ★3 list `10014` was not redeemable) are retired and reserved against reuse.*

## Selection notes

- **02.01 / 02.02:** summon profiles are mutually exclusive. The GUI automatically clears the other profile.
- **04.03:** the GUI switch selects factor 10; the CLI accepts a nonnegative factor. The bonus is `min(10000, 450 × N)`, not a guarantee of the highest attribute. The switch also drops both fixed-value attribute types (`_valueType` 1 and 4, 780 rows) from both the server and the client rune-option tables.
- **04.05:** guarantees +12..+15 rune upgrades and cuts their gold cost to one tenth (`--rune-upgrade`, `rune_upgrade_discount`, enabled by `--all`).
- **06.04:** only the server debit is halved; the client can still display or require the full stamina cost.
- **08.02:** alignment is enabled by default and `--no-16k` disables it; release distribution requires 16 KB alignment.
- **08.03:** the Coocoo box correction is unconditional and has no selectable flag.
- **08.04:** offline mode is the default; LAN requires an explicit IP and optional port.
- **08.05:** the advanced non-reference input override is in the APK selection card and is off by default.
- **08.08:** unconditional, with no selectable flag; answers `DUNGEON_RECOM_INFO` with an empty, shape-correct `recom_list` and never loads a `StateSnapshot`. The earlier friend-roster response double-freed a state-owned buffer and crashed the recommended-hero screen (2.5.70 fix).
- Development instrumentation is separate from release features; groups 09–11 and [DEV_BUILD.md](DEV_BUILD.md) distinguish implemented and pending options.
- Removed gameplay features are historical only; they are not selectable and have no current IDs. Pending development controls remain labeled above.
