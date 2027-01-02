# Changelog

All notable changes to **FWT Reborn Patch** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [2.5.81] - 2027-01-01

### Added
- **Gem Upgrade +/- button controls (`05.06`, `--gem-upgrade-buttons`, included in `--all`, issue #20)**: clicking minus on the gem upgrade screen while the count is 0 now jumps straight to `maxCount` (the maximum affordable/available upgrade count), and holding either + or - repeats automatically instead of requiring repeated taps. The client hooks use `UpgradeGems.OnEnable` (RVA `0x1849D64`) to cache the button GameObjects, `UIEventListener.OnPress` (`0x215E348`) to arm/release the repeat mode, `UICamera.Update` (`0x1CBC974`) to tick it (18-frame initial delay, then every 3 frames for 30 repeats, then every frame), and `UpgradeGems.OnMinusClicked` (`0x184AD5C`) for the zero-to-maximum wrap; the stock state guard at `0x184AD58` is NOPed while `UpdateCountDisplay` stays untouched so the Upgrade button remains correctly gated by the real count. A post-Covault installer hooked from the free `patch_words` call at `0xAB0148` uses caves `0xB38800..0xB38AFC` and `0xB3C9A0..0xB3CCB0` plus 64 B of RW scratch at `0xBE6CC0..0xBE6D00` (`LOAD[4].p_memsz` extended to `0xBE6D00`), with fail-closed stock-word checks for every client site.

### Fixed
- **Subjugation Ticket on Phamise (Island 9) Hard/Hell (`15.02`)**: using the Subjugation Ticket on any of the 16 new Hard/Hell stages in island 9 returned `ERROR -101` (shown by the client as "Not enough Crystals."), while Normal island-9 stages and all other continents Hard/Hell stages worked. Root cause: the stock `DUNGEON_SWEEP` handler (`0x802170`) looks up `dg_code` in `kFwtDungeonSweepRows` and takes the `-101` error branch when no row matches; the stock table only has the eight Normal Phamise rows (Normal stamina costs 15/18/20/24/24/26/26/34), and the 16 new Hard/Hell ids (`0x121011..0x121082`) were absent. Fix: the Phamise lookup cave at `0xB2D984` now appends a 384-byte sweep fallback at `0xB2DAC8` (code + 16 rows mirroring the Normal stamina cost, region 289, ticket count 1 and terminator 255), hooks the miss branch at `0x80219C` (fourth lookup hook), validates the stock sweep table before patching and leaves the stock 1,067-row table intact; composition with Ark and idempotence are preserved. Covered by updated Sia/Ark tests and a Unicorn sweep-fallback test.
- **Battle-start crash with Lucas Rebalance (`12.14`, issue #35; also reproduced entering Guild Raid)**: the 2.5.80 boot-time `StatusEffect.finalEffectValueRatio` hook (`0x1984D20`, `core/lucas_rebalance_native.py`) installed a malformed 4-word absolute stub. The installer loaded the 8-byte `[ldr x16,#8; br x16]` template with `ldp x10,x11` (16 bytes) and then stored the payload address at `sp+0x70`, while `patch_words` copies the 16-byte buffer at `sp+0x60`. The third and fourth stub words therefore held the payload's first two instructions instead of the payload address, and the first call to `finalEffectValueRatio` during `GameStage::StartGame` → `Camp::LateStartGame` → `SkillContainer::ApplyPassiveSkill` → `StatusEffect::UpdateInvocation` → `StatContainer::RefreshMaxHpBySkill` → `StatusEffect::finalEffectValue` branched through `br x16` to those instruction bytes as an address, producing the identical `SIGSEGV` (`fault addr 0xdead1007`) for both stage entry and Guild Raid. The payload correctly reads `StatusEffect.statusEffectData` at `+0x38` (matching the client's `get_statusEffectData` getter) and `SkillEffectTable._skillEffectId` at `+0x10`; the installer now stores the payload address at `sp+0x68`. Verified on the MuMu emulator: the stub in memory resolves to `[ldr x16,#8; br x16; payload]`, and resuming the unfinished stage enters the battle normally (Turn 1/30) with the hook active.
- **Lucas's Hero's Mark icon (`12.15`)**: the mark now reuses Jenny Cowgirl's stock "Wild West Girl" mark icon `UI_Icon_Markofhero_WesternGirl_01` (the sheriff-hat bundle `ui_icon_markofhero_westerngirl_01.unity3d`); no custom icon bundle is added to `fwt_resources_v1.zip`. The 2.5.79/2.5.80 custom `UI_Icon_Markofhero_Lucas_01` bundle cloned Woryeong's skill icon and kept its internal `CAB-764e4817ca0790c46a5a32069015384d` identity, so Unity refused it with `The AssetBundle 'Memory' can't be loaded because another AssetBundle with the same files is already loaded` whenever the source bundle was already loaded, leaving the mark slot blank. The clone path and its icon-asset inspector were removed; the mark row and its inspector now point at the stock Jenny icon.

## [2.5.80] - 2026-12-31

### Fixed
- **Alchemy extraction selection reset (`03.33`, always on, built-in fix)**: pressing Cancel/close during equipment extraction cleared the inventory grid checkboxes but left the extraction popup's selected list and the Alchemy Expect gauge's `materialEquipList` intact, because the gauge's own `OnDisassemblySelectCancel` helper was never called. Selecting another item then re-evaluated the old batch's points and could immediately trip the "Alchemy gauge is full. Cannot extract anymore. Only up to 5 Alchemy rewards can be claimed at a time." notice for every item of that equipment slot until the extraction screen was reopened. The `03.32` Multi Extraction expansion (4★/5★ grade filters and cap 99) made this easy to trigger with a large pre-Cancel selection. A new always-on installer, chained from the ConvertHex guard cave at `0xB2B104` (`mov w3,w20` → `b 0xB31D20`), uses `patch_words` (`0xAB575C`) to install two client hooks in the free dead-code tail `0xB31D20..0xB31F4C`: (1) `EquipmentMenuGUI.OnDisassemblySelectCancel` (RVA `0x1CE7A90`, prologue replayed) now calls `EquipmentDisassemblyGUI.ClearUpdate` for the popup list and `EquipmentAlchemyExpectGUI.OnDisassemblySelectCancel` (`0x1FF8B40`) for the gauge list before resuming at `0x1CE7AA0`; (2) `BlockSelect`'s `AddSelectEquipment` call (RVA `0x1CE95D4`) now respects rejection — a rejected item is not marked selected, stops the scan and returns after refreshing the accepted items instead of looping to 99 and auto-extracting while the notice is open. Cave stock bytes and the 296-byte Lucas Rebalance prefix are SHA-256 validated; the fix is idempotent and covered by `tests/test_alchemy_extract_reset.py` (reference-ELF apply/inspect/corruption guard plus Unicorn installer and payload simulations).
- **Lucas audit fixes included (2.5.79 rebuild #10)**: active Skill 2 max-HP Attack buff and the Lv10 Soul Gear wing Zombie now resolve their real values through the boot-time `StatusEffect.finalEffectValueRatio` hook (`0x1984D20`; installer `0xAB32F0`, cave `0xB31BF8..0xB31D20`), and the S1/S2/wing/Hero's Mark descriptions and aura helper behaviors from the rebuild #10 audit are carried into 2.5.80; see the 2.5.79 entries below for the full audit detail.

## [2.5.79] - 2026-12-29

### Added
- **Lucas Awakening: Waaagaaarrrrr (`12.13`, `--lucas-awakening`, included in `--all`, issue #13)**: enables Lucas's 5★→6★ evolution (Paper-type Blue Awakening Stones `2228277` ×160, 6★ `_hpf=347`/`_apf=78.4`) and adds the Awakening skill `0x100716`. The new skill uses the Woryeong Awake geometry `(3,9)/(3,9)` and Ver2 cut-in FX: up to 450% attack to every enemy, infection on every enemy and ally, +100% Final Skill Power while 4+ Infected units exist, and +40% damage taken for 3 turns; Lv1 values start at 330% / 55% / 22% and scale through `_effectValueFactor` to those maxima at Lv10. Server rebirth/backwalk/ID/cost stubs live in cave `0xB2E630..0xB2E880` with scratch `0xBE6C50..0xBE6CB0`, chaining cleanly after Alex/Sione/Kitty Awakening.
- **Lucas Skills 1-3 & Passive Rebalance (`12.14`, `--lucas-rebalance`, included in `--all`, issue #13)**: Skill 1 scales to 160% damage at Lv10, infects the target and ignores 2,000 Defense with 2+ Infected (Confusion retained; Jin Skill 1 range); Skill 2 scales to 180% damage at Lv10, infects allies, and grants a Party max-HP Attack buff (+5% at max skill level) while 3+ Infected exist; Skill 3 scales to 205% damage at Lv10, uses Woryeong Skill 2 range/AoE `(4,13)/(4,19)`, infects enemies and allies, and ignores 5,000 Defense with 4+ Infected; Passive infects enemies and allies within 2 tiles, converts the Defense buff into +1.3%→4% Attack per Infected (cap 40%), raises the HP-per-Infected cap to 40%, and a linked 1-tile helper applies −25% enemy Defense while 3+ Infected exist; Soul Gear wing descriptions/threshold now require 5 Infected and show 4% Attack per Infected. All 8 localized `skilldata`/`skilleffecttable`/`skilloverlaptable` bundles are updated (24 tables).
- **Lucas's Hero's Mark — Kraaagrr? (`12.15`, `--lucas-heros-mark`, included in `--all`, issue #13)**: adds mark `soulgearId 0x13071110` (group `20566`, set `30066`) with +380 Attack / +2% CR, Skill 2 overlap boosts (+1.5%→+15% damage and +0.5%→+5% max-HP Attack buff at Lv1–10), and a set effect granting +10% Final Skill Power to all allies and −4,000 Defense to all enemies when the party has 2+ Balance heroes. Server kIds validation stubs use cave `0xB2E880..0xB2E920`, chained after Kitty/Sione/Alex. The mark icon is Woryeong's Awakening skill icon (`SkillIcon_Woryeong_00`), repacked into a renamed `UI_Icon_Markofhero_Lucas_01` mark bundle including the NGUI sprite name; the Awakening skill uses the same icon.

### Fixed
- **Lucas audit fixes (2.5.79 rebuild #10)**:
  - **Active Skill 2 buff and Lv10 wing zombie now apply their real values**: the client stores active statuses in Buff/Debuff containers, where `_conditionCount` is never updated by `SetStigmaCount`, so precondition-150 status values resolved to zero. A new boot-time client hook installed from the local server (`core/lucas_rebalance_native.py`) patches `StatusEffect.finalEffectValueRatio` (client RVA `0x1984D20`) to return `1.0` only for the Skill 2 buff (`37163009`/HP-cap clone `37163013`) and the zombie clone (`0x1007110E`); every other status replays the stock prologue. The installer reuses the free post-Covault word `0xAB32F0` (stock `bl fclose`, chained after multi-extraction) and cave `0xB31BF8..0xB31F4C` in the dead demangler function `parseSubobjectExpr` (295 B used, 852 B reserved). Cast-time gating still uses the real Infected count; both aura helpers `1050391`/`1050392` now use `_turnEnd=0` (one-turn statuses), and the wing helper carries only the aura and the 5-Infected zombie.
  - **Tooltips now match the data**: Skill 2 states that both enemies and allies are infected and renders its Lv1→Lv10 DoT value dynamically via `{2}`/`@1-3` (40%→51.7%) for 2 turns; Skill 1 states that Confusion requires an already Infected target; the Soul Gear wing description uses exact per-Infected HP/Attack percent tokens (`@2-2@3-2`) and says "Infected units" instead of enemies; Hero's Mark overlap descriptions use exact `@4-2@2-2` tokens (1.5%→15% damage and +0.5%→5% added max-HP Attack percentage points) instead of rounded literals.
  - **Verification**: `inspect_native_so` and the resource reconciliation now require both the 24 Lucas Rebalance datatables and the runtime ratio hook for feature 12.14; the new unit/integration tests cover the assembled cave, exact effect IDs, a Unicorn simulation of match and non-match paths, reference-ELF apply/idempotence, and inspector parity.
- **Lucas passive Defense aura requires 3+ Infected again (2.5.79 rebuild #9)**: the passive's 4th slot now carries a passive-applied link with `_precondition=150`, `_preconValue=3.0` and marker `36769794`, so `SetStigmaCount` updates its condition count and the new StartTurn aura helper `1050391` only casts while 3 or more units are Infected. The helper uses a 1-tile `Square_Self` geometry `(1,10)/(1,10)` and carries the Yuri-style `SkillEffectType 132` −25% Defense aura (`_precondition=97`, value ratio 1.0); the gate cannot live on the aura itself because precondition-150 effects are scaled by `conditionCount / preconValue`. Helper `1050389` returns to Infection only, and the passive restores the 3+ Infected wording for the 1-tile aura while keeping the HP/Attack tokens and 2-tile Infection. At Soul Gear wing Lv10, overlap group `4406` replaces passive slot 4 with link `0x1007110D` to helper `1050392` (`_turnEnd=2`), which carries the same 1-tile aura plus the 5-Infected zombie clone `0x1007110E`; the helper re-applies the shared infection marker after the zombie so the zombie's condition count stays current. Wing HP/Attack extras remain on the passive slots unchanged. All 8 localized `skilldata`/`skilleffecttable`/`skilloverlaptable` bundles updated.
- **Lucas passive Defense aura now applies (2.5.79 rebuild #8)**: rebuild #7 carried the aura in the passive's 4th slot with a 2-tile `Square_Self` geometry `(2,10)` and Opponent target, so the passive engine (which only tags targets inside its effect range when the passive is applied) never created the Defense-down status effect on enemies outside 2 tiles at tag-in — and later-approaching enemies never received it. The passive is restored to its stock Caster target and Ara `(2,10)/(2,10)` geometry for its buffs and infection link, and the aura now lives in the existing StartTurn helper `1050389` slot 2: as an active skill, the helper evaluates the Yuri-style `_precondition=97` (`_preconValue=1.0`) on every cast over its 2-tile area, so `SkillEffectType 132` −25% Defense applies only to enemies within 1 tile and `UpdatePassiveEffectInvocations` toggles it by distance after movement. The aura stays unconditional (as rebuild #7) and the passive tooltip no longer claims a 3+ Infected requirement. All 8 localized `skilldata`/`skilleffecttable` bundles updated.
- **Lucas post-release test fixes (rebuild #7)**:
  - Passive retargeted to Opponent (`_skillTarget=1`) and its 4th slot now carries the Yuri-style passive Defense aura (`SkillEffectType 132`, enemy target, precondition 97 with `_preconValue=1.0`, −25% Defense). It is unconditional (no 3+ Infected requirement) and applies to enemies within 1 tile at the start of Lucas's turn. HP/Attack effects now explicitly target Caster; the infection helper link is cloned for Caster targeting so infection behavior is unchanged. Helper `1050389` no longer carries the Defense-down effect. Tooltip restored to 1 tile.
- **Lucas post-release test fixes (rebuild #6)**:
  - Passive restored to the stock three-effect layout (slot 1 helper link, slot 2 HP, slot 3 Attack); the slot-4 Attack effect caused the bogus 1000% Attack display and inactive buff. The 25% Defense-down effect now lives in the existing helper `1050389` slot 2 (2-tile helper area, 3+ Infected precondition) so it executes on the proven infection-helper path. Tooltip tokens restored to `@A-0-1@2-3@3-3`; the passive now states the helper's 2-tile Defense-down area.
  - Hero's Mark set effect now carries the standard buff icon `B_SkillIcon_36` and `ETC_Buff_01` FX so the active 4,000 Defense-ignore buff is visible in the buff bar.
- **Lucas post-release test fixes (rebuild #5)**:
  - Skill 2 DoT (`17174625`) is now pinned to Enemy targets, so infected allies only receive the Ally buff and Infection marker and never suffer damage over time.
  - Skill 3 Defense-down (`20189256`) no longer requires the target to be Infected; every enemy in the Skill 3 area now receives the Defense reduction, with the tooltip updated accordingly.
  - Passive Defense-down helper link moved from slot 4 to slot 2 (slots 1/2 = links, slots 3/4 = HP/Attack) so the 1-tile helper `1050391` executes reliably; tooltip value tokens updated to `@A-0-1@3-3@4-3`.
  - Hero's Mark set Defense reduction now uses the native set-effect party `IgnoreDefenceRateBuff` (`SkillEffectType 36`, 0.40 = 4,000 Defense ignore) under condition 125, which applies to all party attacks and stacks with the Skill 3 and Passive Defense reductions; the old enemy-target `SkillEffectType 33` row did not execute from a set-skill passive.
- **Lucas issue #13 build-79 follow-up fixes**:
  - Skill 1 description was blank because its tooltip had an orphan `{1}` placeholder without a mapping token; it now maps `{0}` damage and `{1}` turns with `@4-3@0-1`, and all four Lucas tooltips show the corrected 2,000/5,000 flat Defense ignore values.
  - Skill 3 range/AoE now copies Woryeong Skill 2 `(4,13)/(4,19)` instead of Woryeong Skill 3 `(2,10)/(2,10)`; Damage and Attack values scale from Lv1 floors to the requested max at Lv10.
  - Passive Attack per Infected uses the 1.3%→4% skill-level curve (cap 40%); enemy Defense down is now a percentage (`_effectValueType=2`, −25%) applied only within 1 tile via helper `0x100717` (still gated by 3+ Infected). Passive and helper range/AoE match Ara passive 2 tiles.
  - Awakening skill effects no longer apply their Lv10 maxima at Lv1: damage 330%→450%, Final Skill Power 55%→100%, damage taken 22%→40% across Lv1–10.
  - Hero's Mark icon sprite name was still `SkillIcon_Woryeong_00`; it is now renamed to `UI_Icon_Markofhero_Lucas_01` so the mark icon renders. The set effect now uses `EffectConditionType 125` (2+ Balance party) instead of `19` (Scissors), which had blocked it, and adds the stacking −4,000 enemy Defense effect (`0x10071121`). Skill 2 overlap rows remain on slots 2/4.
  - Soul Gear wing `skilloverlaptable` descriptions were still showing the stock 3-Infected/Defense wording; they now show 5 Infected and Attack per Infected alongside the rebalanced passive description.
- **Lucas 6★ was misclassified as an enemy by the hero flat rebalance (`13.08`)**: `core/hero_flat_rebalance.py` had `1246998` (`0x130716`, Lucas 6★) in its `ENEMIES` set, so the passive `_skill3` was redirected from `1050385` to the enemy copy `0x180711`. That copy had no `skillleveltable` row, which made the Enhance Skill screen show the passive at Lv. 9 and left the first passive page displaying stale/wrong skill data. `1246998` is now treated as a playable creature, keeping `_skill3 = 1050385` alongside its `skillleveltable` row and Lucas Rebalance effects; the hero-flat fingerprints and the 67-shared-creature count were updated.
- **Lucas passive and Skill 2 did not infect allies**: the rebalance now reuses the single stock Lucas infection marker `36769794` (`0x2311002`, `_effectTarget=0`) so precondition 150 counts every Infected unit; Skill 2, Skill 3, the Awakening skill and the linked passive helper `1050389` all use it, and Skill 2 plus the helper use `_skillTarget=6` to include allies. No second marker ID is created; Skill 1 keeps its enemy single-target targeting.
- **Tower of Heaven stage doors could not be entered when all 30 floors were already marked cleared (`17.02`, `--tower-weekly-reset`)**: the offline server filtered `tower_heaven_clear_dungeons` only by the fixed event number `260701`, so old saves kept every floor as Cleared and `TowerOfDawnElement` ignored clicks on floor 1 (no `REQ_START_TOWER_HEAVEN` was sent). New clear rows now receive a `week_no` stamp and both clear-list responses ignore rows from earlier UTC weeks; old rows without a stamp are hidden immediately, restoring floor 1 without deleting the save and resetting clears every Monday 00:00 UTC (Sunday 21:00 in the game's UTC-3 reset timezone, matching Guild Raid / World Boss / Battle of Honor). Helper cave `0xB29B74..0xB29CEC` (376 B) hooks `0x939770`, `0x935EE8` and `0x833FB8` (`time@plt 0xB46170`).
- **Tower of Heaven / Tower of Dawn bots at reset (`17.01`, `--tower-ranking-delay`)**: the 1,000 static bot rows are hidden until the last day of each period (Tower of Heaven Sundays UTC, Tower of Dawn last UTC day of the month); the three `top_ranking_opponents()` call sites used by the tower rankings (`0x9384B8`, `0x94F5EC`, `0x9508B8`) are gated in cave `0xB2E920..0xB2E9E0` while `REQ_LORDS_RANK` (`0x950948`) and combat-power (`0x951280`) rankings stay stock.
- **Tower of Heaven dungeon entry was locked after the first 17.01 rebuild**: the date stubs had resolved the two PLT entries one slot off, calling `fwt_six_star_rotation_pairs()` and `__cxa_guard_release` instead of `time` and `gmtime_r`; the first writes a 0x3A0-byte object through the caller's `x8` sret pointer and the second treats a stack slot as a C++ guard variable, corrupting the server state during the ranking request. The stubs now call the real `time@plt` (`0xB46170`, GOT `0xbdd670`) and `gmtime_r@plt` (`0xB46080`, GOT `0xbdd5f8`), and the mistaken `0x950948` hook inside `top_level_ranking_rows_json` was removed; Tower of Heaven's floor list and entry are stock again while the ranking stays empty until Sunday UTC.
- **Hard/Hell recommended CP retuned to realistic values (`15.01`, `15.02`, `16.01`)**: Sia, Phamise and Ark Hard/Hell stages now show 1.25× Normal on Hard and 1.5× Normal on Hell (rounded half-up) instead of 2.5×/3.0×, keeping endgame recommended CP under the ~500k range of endgame parties while matching the modest HP ×1.8 / AP ×1.2 / +250/+500 level scaling.
- **Equipment Maze drops no longer overwrite shop/alchemy weight tables (`03.27`, `--equipment-maze-drops`, included in `--all`)**: the 03.27 pool chose its 5,610 rows from every `equipreward` weight table that no `dungeonreward` stage referenced (12,201 rows), which also erased tables used by shop gacha offers, Tower of Dawn reward mails and the equipment disassembler. On device, claiming Tower of Dawn mails (item_type 19, shop codes 41103..41503 -> weights 33/35/37/39/41) returned the minimal READ_MAIL success packet without granting or removing the mail because `pick_valid_battle_equip_reward` found no rows in weight 33. `referenced_weight_tables()` now also protects every embedded shop row's `gacha_weight_no`/`gacha_weight_10`, the two runtime-synthesised shop weights (7, 12) and the alchemy groups 102-111, leaving 7,038 free rows for the unchanged 5,610-row maze pool. Reference output remains 5,620 changes and idempotent; a regression test asserts every protected table is byte-identical after `apply_equipment_maze_drops()`, including all 114 rows of weight 33.

## [2.5.78] - 2026-12-28

### Added
- **Sia difficulty consistency (`15.01`, `--sia-difficulty-consistency`, included in `--all`)**: normalizes the eight completed Sia islands (275-281 and 288 Geumhwa) as one Hard/Hell package: +3000/+5000 creature EXP, +10/+20 player EXP, mana x2, stage 4/8 energy x2 and 50 first-clear crystals. Recommended CP now scales from each island's Normal CP: Hard 2.5× and Hell 3.0× Normal (rounded half-up; earlier 2.5.78 builds kept the Normal value), while monster levels follow the Geumhwa curve (Hard Normal+250, Hell Normal+500). Geumhwa's Hard/Hell first clears are corrected from 5 to 50 crystals, its Hell stage 2 extra creature (ordinal 17) is removed, and its seven missing Hell stage 3 creatures are rebuilt from the normalized Hard rows. Server and client tables are updated together; new rows are generated after the existing `--all` transformations so equipment removal, redistributed weights and EXP/energy multipliers are inherited.
- **Phamise (Island 9) Hard/Hell (`15.02`, `--phamise-hard-hell`, included in `--all`)**: adds 16 Hard/Hell stages, 132 monster rows, 16 client map bundles, 16 map routes, 16 mission rows, 16 reward rows and 16 first-clear rows. Stage 9-1 is the scripted story battle where Hella fights alone without equipment, so its Normal level-10 monsters and HP/AP rates are kept stock at Normal, Hard and Hell; Hard/Hell stages 9-2 through 9-8 use the Geumhwa difficulty curve (level +250 per step, HP x1.8, AP x1.2, 50 first-clear crystals), and item-bearing stages use Balance Jade table 114. The server keeps its stock 942-row reward and 916-row first-clear arrays; three verified lookup hooks fall back to 16 extra rows in audited dead demangler ranges. Chaos for Sia is deliberately out of scope.
- **Fast inventory expansion (`03.30`, `--fast-inventory-expansion`, included in `--all`)**: the public patch now applies the private 03.30 behavior directly to the stock `libfwt_local_server.so` as a toggle. Six validated in-place instruction blocks raise the existing purchase paths to +100 slots for 100 crystals up to the stock caps (Equipment 1,000, Monster 600, Rune 200, Friend 500) without a code cave: the generic Equipment/Monster next-capacity helper switches from 5-slot to 100-slot arithmetic, Rune charges 100 crystals and jumps to its 200 cap, and Friend charges 100 crystals and adds 100 slots per purchase up to 500. The Friend stage check is relaxed so the client's sequential purchase codes continue past the first 100-slot purchase; the stock helper's jump to the repeatable 160010 would otherwise block the remaining 350 slots. Build-inspector and instruction-level checks pass; device validation remains pending.
- **Multi Extraction expansion (`03.32`, `--multi-extraction-expanded`, included in `--all`)**: the Multi Extraction popup (일괄 추출) gains 4★/5★ grade rows (1★–5★) and all five quality rows (Normal, Rare, Epic, Unique, Legendary) in place of the stock three grades and three qualities, and the batch cap rises from 25 to 99 items while locked equipment remains excluded. Three coordinated stages: (1) the installer cave `0xB2A75C..0xB2A7CC` (the *Gap A* slice between the two `equipment_tier_upgrades` caves, SHA-256 validated) hooks the common-exit boot word `0xAB32EC` (`mov x0, x21`) and rewrites the two `EquipmentMenuGUI::BlockSelect` cap comparisons in `libil2cpp.so` (client RVAs `0x1CE95F8` `cmp w28, #0x19` → `#0x63` and `0x1CE9648` `cmp w23, #0x18` → `#0x62`) through `patch_words` (`0xAB575C`), replaying the boot word and rejoining at `0xAB32F0` (`bl fclose`); (2) the cap sentence (stringtable row 98388) changes from "25" to "99" in both `stringtable.unity3d` (KR) and `stringtableenglish.unity3d` (EN), independently of `english_localization`; row 98389 is repurposed to `Unique`/`유니크` for the Unique row; (3) prefab surgery in `datapack.unity3d` clones the Grade3 row into Grade4/Grade5 and the Epic row into Unique/Legendary (new star sprites, quality-tag colours `#FF8C42`/`#FF87E2`, inline labels including English `Select All`), compresses the row pitch from 79.55 to 47.0 with checkbox scale 0.8 → 0.7, and extends the serialized grade/quality PPtr arrays from 4 to 6 entries with the new entries inserted before CheckAll so Select All sits at the last array index; unchecking an individual row also unchecks Select All (documented as KB-002). The surgery is idempotent, fails closed and is required by the inspector; stringtables alone report Partial. `EXPECTED_PATCH_COUNTS["multi_extraction_expanded"] = 2`. The issue branch records device verification (2026-12-28); this integrated build is inspector-validated and awaits its own device pass.
- **Ark (first continent) Hard/Hell (`16.01`, `--ark-hard-hell`, included in `--all`)**: adds Normal/Hard/Hell to 11 combat regions (123 stages): 246 dungeon rows, 246 route rows, difficulty mission rows, 246 rewards, 246 first-clear rows and the 45 missing per-difficulty map bundles. Existing stock Hard/Hell maps keep their layouts; the 45 missing bundles reuse the Normal map with Hard/Hell monster ids and the stock Geumhwa bundle layout. Existing Hard/Hell monsters keep their composition and receive the Sia curve (Hard +250 / Hell +500 levels, HP x1.8, AP x1.2); Normal `-1` rates are treated as the implicit 1.0 default before scaling, so the 32 fully default and 20 mixed Normal stages also receive the explicit HP/AP multipliers instead of keeping the sentinel. The 45 missing sets are generated from Normal. Rewards follow the Sia/Phamise package (Hard +3000 creature EXP/+10 player EXP, Hell +5000/+20, mana x2, milestone energy x2, Balance Jade table 114 with item chance -11/-7, 50-crystal first clear). The embedded server keeps its fixed 942/916-row arrays; three runtime fallbacks accept the Ark ids and synthesize the reward/first-clear rows from the transformed Normal row, so `campaign_xp`, `campaign_gold`, `no_equip_drops` and `gene_priority` continue to apply. The route chains preserve the stock post-game `0x108160` route and all 201 existing difficulty bundles.

### Fixed
- **Phamise Hard/Hell difficulty selector missing on island 9 (`15.02`, corrected 2.5.78 rebuild)**: the stock `routedata` had only the eight Normal routes for region 289, although every complete Sia island also carries Hard (`_dgId` low nibble 1) and Hell (2) routes. Patch 15.02 now inserts the 16 missing routes (`0x121011`-`0x121082`) after the Normal block, matching the stock Hard-to-Hell link chain. The client's `WorldDungeonListMenuGUI` derives `maxDungeonLevelType` from the routes and hides its difficulty control when that maximum is 0; the new rows make the Normal/Hard/Hell selector appear and the 24 routes resolve to eight stages per difficulty.
- **Phamise mission-table gaps (`15.02`, corrected 2.5.78 rebuild)**: added the 16 Hard/Hell `missiondata` rows (cloned from each Normal row, with only `_missionId` changed, exactly like the complete Sia islands) and normalized Normal stage 9-1's leftover `_missionLevel` from 5 to -1. The `_turnlimit` (34 turns) and all `_main01` reference, reward and rank logic are unchanged.
- **Phamise Hard/Hell client map bundles missing (`15.02`, corrected 2.5.78 rebuild)**: stock region 121 shipped only the Normal `_main` gamedata bundles. The client loads per-difficulty `_sub00` (Hard) and `_sub01` (Hell) bundles for stage events and monster lists, so Hard/Hell stopped at 0% load with no Unity error. Patch 15.02 now generates all 16 client bundles from each Normal bundle and the complete Geumhwa layout: each carries the stage `Dungeon` asset and per-difficulty `GameEventBattle` and `MonsterList` (monster ids rewritten from the Normal to the difficulty dungeon id), plus the Normal `Sub00` asset only when present. They are appended to `assets/fwt_resources_v1.zip` and verified by the inspector.
- **Solo story 9-1 forced Rank B (always-on client fix, corrected 2.5.78 rebuild)**: the client's `ScoreManager` computes `deadMemberCount` as the saved attack-team size minus the hero count present in the battle. Stage 9-1 contains only the guest Hella while the saved team has five slots, so four unused slots counted as dead and every win was capped at B (SS needs at most 10 turns and zero deaths). The always-on post-Covault client installer now rewrites the four-instruction dead-count site at client RVA `0x1AB6690`: for dungeon ids `0x121010`-`0x121012` it sets `deadMemberCount` to zero, and for every other stage it runs the original four instructions unchanged. Turn thresholds, the server grade merge, rewards and all other stages are untouched; a new fast clear now stores and displays SS.

### Changed
- **Hero flat-attribute rebalance (`13.08`, `--hero-flat-rebalance`) is now included in `--all` and enabled by default in the GUI**, while remaining an independent toggle.
- Documentation no longer claims a non-stock Rune inventory cap; Rune keeps its stock 200-slot cap.
- **Permanent bug fixes are now always on**: `equipment_lock_fix` (03.03), `set_ticket_whitelist` (03.28), `battle_arena_fix` (07.01), `battle_arena_save_fix` (07.02), `guild_raid_score_fix` (07.05), `guild_raid_skill_turn_gate` (07.10) and `guild_raid_mercenary_gems` (07.14) are applied unconditionally. They are listed with the existing 08.xx fixes in the new `core/permanent_features.py` manifest and [PERMANENT_FEATURES.md](docs/PERMANENT_FEATURES.md) for a future base-APK rebuild. Their `PatchOptions` fields, CLI flags and GUI checkboxes were removed; `--all` and default builds are unchanged. Old build identities are still readable by the inspector.
- **Sia and Ark Hard/Hell recommended CP now follows difficulty**: `15.01`, `15.02` and `16.01` set `_combatpower` to 2.5× the Normal value on Hard and 3.0× on Hell (rounded half-up); `_recomLevel` stays unchanged. Earlier 2.5.78 builds kept CP equal to Normal, which made the stage list understate the harder tiers. Ark keeps the same Sia CP policy and also treats Normal `-1` HP/AP rates as the default 1.0 before applying ×1.8/×1.2.
- `guild_raid_protection_persist` (07.09) intentionally remains optional because it changes Absolute Protection from one hit to all hits; the Unknown Paradise 6105/6103 lock fix remains inside optional `event_gene_unlimited` until it can be split into its own permanent feature.

### Notes
- **Stage 9-1 rank behavior**: the displayed rank is computed by the client's `ScoreManager` from turns used and dead party members only, never from score, monster level, `_recomGrade` or `_missionLevel`. With stage 9-1's 34-turn mission limit, SS requires at most 10 turns and zero deaths (S up to 14, A up to 17, B from 18 turns on). The previously unexplained B on fast 9-1 wins came from the four unused saved party slots being counted as dead; the targeted client hook above zeroes that penalty only for 9-1. Stored clear records keep the best rank; an old B record cannot block a new SS. See [SIA_REMEDIATION.md](docs/SIA_REMEDIATION.md).

## [2.5.77] - 2026-12-26

### Added
- **4★/5★ equipment transcendence to +26 (`03.31`, `--transcend-4-5-star-26`, issue #18, included in `--all`)**: raises `transcendtable.unity3d` `_transcendMax` from `10` to `16` for `_secretGrade` `1` (4★) and `2` (5★) and clones the 594 6★ `+16..+26` rows in `transcendenchant.unity3d` at the stock `×0.60` / `×0.75` scaling ratios (1,188 added rows, total 3,132), preserving `4★ <= 5★ <= 6★` progression while leaving 3★, Runes, 6★, and `transcendovertable.unity3d` unchanged. Validated on Android emulator in the 2.5.77 release APK alongside the four C++ server fixes below.

### Fixed
- **C++ local-server regressions in `wave11b2b-full`**:
  - Event Shop (`08.13`): keep `normalize_preservation_shop_sell_time()` and `GET_EVENT_COIN_EVENT_TABLE` on the `2000-01-01 00:00:00` .. `2099-12-31 23:59:59` preservation window instead of the rolling 15-day cycle dates (leaving `preservation_event_cycle_window()` and `event_coin_time_idx` untouched).
  - English localization: translate the 6 active Korean `u8"..."` UI literals (7 occurrences, including `Change Rotation`, `Time Left %02d:%02d:%02d`, `Notice`, and `Not enough Crystals.`) in `src/fwt_android_jni.cpp`.
  - Single Dragon Fang (`05.05`): open all 3 gem slots (`1..3`) inside `GemStateAccess::mutate_equipment_hole` and add the client-side `EquipmentGemsGUI.OnDragonFangButtonPressed` word patch at RVA `0x01DCACEC`.
  - Custom awakening cut-ins: switch `assemble_client_cave` and `_make_client_anim_cave` to `use_skill3_anim=True` so `fwt_reborn_detour_ka_anim` returns `0x10` and `fwt_reborn_detour_ka_casting` enters the Awake cut-in/sound state.

## [2.5.76] - 2026-12-26

### Added
- Add hero flat-attribute rebalance (13.08, issue #22) for 53 heroes (`--hero-flat-rebalance`; now included in `--all`). Shared enemy skills remain on their earlier bonuses across all eight locales.

### Changed
- Record the completed private local-server C++ migration verification notes (`wave11b2b-full`), including the Guild Raid self-mercenary (`07.03`), mercenary gems (`07.14`), and fast inventory expansion (`03.30`) fixes (+100-slot expansion for 100 crystals up to stock caps across all expandable inventory categories). No change to production reference checks.

## [2.5.75] - 2026-12-23

### Added
- **Alchemy recycle points halved (`03.29`, `--alchemy-points-half`, included in `--all`)**: recycling fed itself — with `recycle_six_star` (`03.01`) every alchemy reward is a 6★ piece and a recycled ★6 quality-5 item gave 1,463 alchemy points against a 2,362 threshold, so eight recycled 6★ pieces came back as about five. `core/alchemy_points_half.py` floor-halves both `static constexpr` point tables in place — `kBase` (`0x674E48`, 36 int64) and the set-piece `kBonus` (`0x674F68`, 144 int64), 125 of 180 slots — leaving `kMaxPoint` (`0x675558`), `kMaxCount` (`0x675588`) and the reward weights stock, so the same batch yields ~2 rewards. No patch had touched the points before; only the reward tables were rewritten by `03.01`.
- **Set selection tickets redeem every set their client list shows (`03.28`, `--set-ticket-whitelist`, included in `--all`)**: claimed a ★4/★5 ticket on device and a set with no other source in the game failed with an error while a set already owned went through; the ★3 ticket failed for every set. The server helper `fwt_equip_select_entry_enabled` (`0xA3FB60`) is a **compiled whitelist** generated from the stock ticket rows (`fwt_equip_select_rules.generated.hpp`), so every set `03.20`/`03.22` add to a list was refused with `invalid_selection` (and the ★3 list `10014` did not exist there at all). `core/core_patches.py` now installs `mov w0, #1 ; ret` at `0xA3FB60` (`apply_set_ticket_whitelist()`), making the client list authoritative: the grant path still expands the chosen group through `selector_group_equipment_codes` (every `equiptable` group, five qualities) and a selection that does not expand is refused as before, so no item can be invented. One site, idempotent, verified by the inspector (`EXPECTED_PATCH_COUNTS["set_ticket_whitelist"] = 1`).
- **Equipment Maze drops equipment only, from the tier's full pool (`03.27`, `--equipment-maze-drops`, included in `--all`)**: the ten **Equipment Maze** dungeons (1-10, `dungeonreward` rows 786-795, room ids 7409680..7409920, equip weight tables 47-56) are the game's gear source, but the stock stage rows carry `_rewardItemChance` 750 against `_rewardEquipChance` 150 — five reward slots in six handed out an upgrade item. `core/equipment_maze_drops.py` sets the item weight to `-1` and the equipment weight to `1000` on those ten rows (stage table `0x71D900`, 35-int rows) and rewrites the ten `_rewardEquipTable` weight tables to the floor's whole star-tier pool: ★1 90 pieces (45 common + 45 Platinum), ★2 90, ★3 780, ★4 855, ★5 990 — 2,805 pieces in all five qualities, weighted 46,303 / 1,933 / 97 / 13 / 7 like the stock maze tables, with the 85 hero-exclusive set groups (`setitemtable._setPreconditionid` 101, the rule 03.20/03.22 use) left out. The pool costs no new slot: `dungeonreward` references 25 of the 13,011 rows' weight tables (810 rows), so 5,610 of the 12,201 rows no dungeon uses are taken over from the embedded `equipreward` table (`0x639760`, byte-identical to the client datatable) and every other dungeon's rows stay byte-identical. Measured on the reference library: **5,620 changes** (10 stage rows + 5,610 pool rows), second pass **0**, `inspect_native_so` reports the feature active, 0 rows changed outside the maze tables. `MAZE_POOL_CODES` is generated from the client `equiptable`/`setitemtable` by `tools/gen_equipment_maze_pool.py --apk <base.apk>` (`--check` re-verifies it) because the server library carries no equipment table; `no_equip_drops` (`01.03`) keeps its exemption for these ten rows, so both options can be on together.
- **Tower-of-Dawn 6★ rotation pairs (`03.24`, `--tod-hell-six-star-sets`, opt-in, NOT in `--all`)**: the three Tower-of-Dawn-exclusive ★6 sets (`5505` Oblivious Past, `5506` Progressive Present, `5507` Changing Future — `equipselectdata` list `10010` `/새벽의 탑 세트 선택권/`) that `03.23` used to force into the six-star rotation now live in their own opt-in feature, which requires `03.23` (same code cave). `include_rotation` threads through `core/summon_pool_completion.py` (`build_code_fragments`, `_expected_hooks`, `summon_pool_completion_active`, `apply_summon_pool_completion`, `inspect_summon_pool_completion`): the default build installs 2 pool hooks, leaves the 58-pair catalogue untouched and reports `2 hooks`; the inspector accepts both layouts. `EXPECTED_PATCH_COUNTS` splits into `summon_pool_completion` 3 -> 2 plus `tod_hell_six_star_sets` 1.

### Changed
- **The ★3 set selection ticket (`03.26`) was withdrawn**: with `03.27` (Equipment Maze drops ★1-★5 gear) the ★3 tier has a source of its own, so the ticket left `--all` and then the build. The **Friendship Point row `69960` is the stock 200 Soul Stones again** (`shop_kind` 6, `item_category` 17, `item_code` `150001`, `item_count` 200, `price_friendship_point` 1000 -> shown as 100 under the 90% campaign-shop discount), package `100511`'s component row `490004` keeps the ★4 ticket (`item_code` `10004`, `★4 세트 선택권`), and the ★3 list `10014` plus its two description rows are no longer written. The campaign-shop discount inspector is back to its stock 94-row count, the ★3 content-row translation left the English map, and the option, flag, GUI entry, catalog row, `expected_datatables` entries and inspector block are gone. The retired ID `03.26` is reserved against reuse.
- **The always-on Event Shop period fix (`08.13`, `event_shop_always_open`) now covers every copy of the expiring timestamp**: it already rewrote 4,409 `"start_date":"2026-06-01 00:00:00"` rows to `2000-01-01 00:00:00` and 4,356 `"end_date":"2026-12-31 23:59:59"` rows to `2099-12-31 23:59:59` in every build; the remaining **35** `"expire_date":"2026-12-31 23:59:59"` rows (the `mail_count_list` payloads, `m_kind` 0/1/2) and **4** bare copies of the same timestamp (string-merged catalog fragments plus the `WORLDBOSS_RESULT_REPAIR` NUL-list value) stayed on 2026-12-31 and are now swept in the same pass. Measured on the reference `.so`: 8,765 -> **8,804** replacements, zero stale copies, length unchanged, second pass 0. The inspector now reports `35/35 mail expiry dates` and fails on any leftover `2026-12-31 23:59:59`. The 28 hourly `2026-06-30` event rows and the `2050-05-11` achievement window are still left alone.
- **`03.20` scope is now 27 sets / 54 rows (7 ★4 + 18 ★5 + 2 ★6)**: adds the five ★5 sets that only existed inside the Noblesse ticket list `10011` (`1502`, `2503`, `3503`, `4502`, `5502`, none of them sold in any shop) and promotes `4107` Yeka Early Archmage Training, `5141` Nana Silver Glowing and `5142` Camilla Summer Rose from the opt-in `03.22` — they have no shop row anywhere. The duplicate-pack swap that would have sold them through the crystal Set Packages (`100283` Camilla, `100209` Yeka) was audited and dropped: the embedded shop catalog has only two unused 7-digit equipment rows (`65032` 19 bytes, `65033` 13 bytes) and six were needed. `03.22` keeps the remaining 6 sets (`2105`, `3504`, `3505`, `3507`, `3521`, `3522`) and stays opt-in.
- **`03.23` no longer extends the six-star rotation** (catalogue stays at 58 pairs); catalog/doc descriptions updated.

### Fixed
- **Equipment Maze was left without equipment drops**: `no_equip_drops` (`01.03`) zeroed _rewardEquipChance on all 431 stage rows, including the ten **Equipment Maze 1-10** dungeons (region 1809, stage rows 786-795, `_rewardEquipChance` 150, `_rewardItemChance` 750) — the one dungeon whose whole point is dropping gear. Those ten rows are now exempt (`EQUIP_DROP_EXEMPT_STAGES`): the patch rewrites 421 rows instead of 431 and the maze keeps its 150 equipment weight; the `no_equip_drops` inspector now requires the 10 maze rows to keep theirs and every other row to be 0.
- **Sacred Lands (`4028`) was sitting in the ★4 Selection Ticket lists**: its pieces are `_secretegrade` 3 (★6), so the row added by `sacred_lands_restore` (`03.10`) put a 6★ set inside the ★4 ticket window (visible in the screenshot as the third entry under `★4 Set Selection Ticket`). The row now goes to the ★6 lists `10003`/`10006` (BCD-hex code `16424`) and is removed from `10001`/`10004`; tables written by the earlier patch are migrated too. Verified: list `10001` 40 rows without `4028`, `10004` 47 rows without it, `10003` 33 and `10006` 69 rows carrying it, slot blocks still descending.
- **Blank row at the end of the ★4 Selection Ticket lists (`sacred_lands_restore`, `03.10`)**: the Sacred Lands row written into `equipselectlist` lists `10001`/`10004` carried the decimal group id `4028` as `_equipCode`, but those lists store the group as **BCD-hex** (`_decode_select_code(4028)` cannot parse `"fbc"` and returns `-1`). The client therefore drew one unresolvable, blank, scrollable row after the last real set on both ★4 lists — the ★5/★6 lists were fine because only those two lists carry the row. `_restore_sacred_lands_select_rows` now writes `SACRED_LANDS_SELECT_CODE` (`16424` = `0x4028`), migrates a row left by the earlier build in place, and re-normalises the two lists into descending slot blocks; the inspector checks the same code. Verified on the reference archive: list `10001` ends `…5555555544444444433333332222222221111111` and `10004` `…555555555544444444443333333333222222222211111111`, no invalid rows.
- **Blank pages in the 4★/5★ selection-ticket lists**: the stock `equipselectlist` ticket lists are ordered in descending equipment-slot blocks (`_equipGrade` V -> I) and the ticket window pages through those blocks, so rows appended at the end of the table corrupted the block arithmetic and the list rendered empty rows/pages. New rows are now inserted inside the block of their own slot (`_insert_ticket_row`), driven by a group -> slot map read from `equiptable.unity3d` (`load_set_slot_map`); both `prepare` functions and both asset inspectors fail when a standard list leaves the `[5,4,3,2,1]` block order. `03.22` shared the defect and is fixed by the same code path. Regression test: `test_new_rows_land_inside_their_slot_block`.
- `tests/test_gui_feature_parity.py`, `tests/test_cli.py`, `tests/test_gui_option_rules.py`, `tests/test_summon_pool_completion.py`, `tests/test_set_ticket_completion.py`, `tests/test_hero_exclusive_set_tickets.py`: 55 passed, 1 skipped.

### Notes
- **This release shipped through eight re-cuts on 2026-12-24**, all still `2.5.75`; only the last one is published. Between them the ★3 set selection ticket (`03.26`) was **added and then withdrawn** in the same release (an intermediate re-cut offered it in the Friendship Point shop; the Equipment Maze drop feature `03.27` made the ★3 tier a drop, so the 200 Soul Stone row is back and list `10014` no longer exists — old ★3 ticket mails left over from an intermediate re-cut will not render, discard them). The retired id `03.26` is reserved against reuse.  `03.28`, `03.27` and `03.29` were added in the later re-cuts and are in the published build.
- `pyproject.toml` and the README version line were still on 2.5.74 when the 2.5.75 build was cut; both now read 2.5.75 so the version-pinning tests match.
- **CI**: the `pip-audit` step now passes `--ignore-vuln CVE-2026-137940` (GHSA-rr9w-vmjp-9cg9, Pillow `ImageMath` integer division/modulo). The advisory marks **every** Pillow release up to 13.0.0 as affected and PyPI has no fixed version yet, so the audit could not pass; that step is what has been failing the `ubuntu-24.04 / 3.13` matrix on every push since the 2.5.74 release (lint, mypy, compile and all four test jobs were green). Drop the ignore as soon as a patched Pillow ships.
- Correction to an earlier audit note in this release: the shop catalog is **not** going to expire after 2026 — `event_shop_always_open` (`08.13`) has been rewriting the `shop_sell_time` window to `2099-12-31 23:59:59` in every build. Only the `expire_date`/bare copies were still on 2026-12-31, and that is what the entry above fixes.


## [2.5.74] - 2026-12-23

### Added
- **Server summon pool completion (`03.23`, `--summon-pool-completion`, included in `--all`, issue #24)**: the stock normal (144-row) and bonus (84-row) hardcoded equipment-summon pools now append 24 missing non-hero-exclusive, icon-bearing sets — 7 ★4 (`2501`, `2504`, `2505`, `3508`, `4503`, `5503`, `5504`) and 17 ★5 (`1502`, `1503`, `1505`, `1506`, `1507`, `2106`, `2503`, `3118`, `3501`, `3503`, `3801`, `4009`, `4108`, `4502`, `4504`, `5107`, `5502`). `1504` Here Comes the Super Rookie! is sold in the Gemstone Shop and stays out. Two post-constructor hooks (`0x9A6A28`/`0x9A6FFC`) enter a shared append routine in code cave `0xB3C220..0xB3C638`; 24 descriptors and 48 weight ints live in `0xB3D5E0..0xB3D9FC`. Each category's current weight total is preserved (stock or 70/20/10 / 50/30/20 profile) and profile re-runs include the extra rows. Every hero-exclusive set (precondition 101) and the five icon-less cut sets stay out of the pools; the rotation wrapper at `0xB46160` extends the 58-pair catalog to 60 pairs with the 3 remaining non-hero ★6 sets (`5505`, `5506`, `5507`) as `(5505, 5506)` and `(5507, 5505)`, preserving all existing pairs (`5505` occupies one extra slot). Native implementation: `core/summon_pool_completion.py`; inspector/tests: `tests/test_summon_pool_completion.py`.

### Fixed
- **Rune option quality asset gate (`04.04`, issue #25)**: `expected_datatables` no longer lists `runeoption.unity3d` for `rune_option_quality`; that table belongs only to `04.03` (`rune_quality_factor > 0`). `04.04` remains server-only as documented, and `needs_resource_archive_patch(PatchOptions(rune_option_quality=True))` is now pinned to `False` by a unit test. `--all` output is unchanged because it also enables `04.03`.
- **Cut-content sets in the Equipment Book and selection tickets (`03.20`/`03.21`/`03.22`, issue #26)**: sets are exposed only when icon art exists for every item (`files/Resources/illust/item/<_itemImage.lower()>.unity3d`). The icon-less groups `1106`, `2107`, `3119`, `3148` and `4801` are never added to tickets or un-hidden in the book. Under the all-shop rule, `1504` Here Comes the Super Rookie! (Gemstone Shop) leaves the pool and ticket scopes; the three outside-audit 5★ hero-exclusive sets with no shop source (`3504`, `3505`, `3507`) join `03.22`. Final scope: `03.20` has 19 standard icon-bearing sets (7 ★4 + 12 ★5, 38 rows); `03.22` has 9 hero-exclusive sets (1 ★4, 6 ★5, 2 ★6, 18 rows) and stays opt-in; `4106` is ★3 with no ★3 ticket tier, `3148` has no icon, and `4505`/`4506` (Gemstone Shop) and the 71 Premium Shop pack groups keep their shop sources. `03.21` clears `_collection` only on the five icon-bearing hidden sets (`3801`, `4009`, `4108`, `4113`, `5010`) and keeps the other five hidden. Docs: `docs/SET_TICKET_COMPLETION.md`, `docs/EQUIPMENT_BOOK_HIDDEN_SETS.md`, `docs/PATCH_SPEC.md` §§79–82.

## [2.5.73] - 2026-12-21

### Added
- **Equipment set Mastery and Counter-attack flat-attribute rebalance (`03.19`, `--equipment-mastery-counter-rebalance`, included in `--all`)**: the three flat set families left out of `03.18` — Mastery (`_skillEffectType` 90), Counter-attack rate (83) and Counter-attack damage (85) — are rescaled with ×2 × the issue #15 star factor (3★/4★ 0.60, 5★ 0.75, 6★ 1.00, no tier 1.00) and rounded up to the next multiple of 50 in display units. Datatable-only in `core/equipment_mastery_counter_rebalance.py` across the eight localized `skilleffecttable*.unity3d` bundles: 27 flat rows in 19 sets plus the `152047652` Mastery stacking cap (1,000 -> 1,500). Row `152047700` is shared by three 6★ sets at the same tier; the two percentage Counter-attack damage rows (Iron Fist from the East 3pc 40%, Outer Space! 2pc 50%) stay stock, and no clones, skill repoints or tooltip edits are needed. The full inventory is in `docs/FLAT_REBALANCE_MASTERY_COUNTER.md` (issue #23). No native code, server table or DEX change.
- **Set selection ticket completion (`03.20`, `--set-ticket-completion`, included in `--all`)**: adds the 24 standard sets that have no known acquisition source after the issue #19 audit (11 ★4, 13 ★5, 0 ★6) to both matching set-selection ticket lists — event `10001`/`10002` and regular `10004`/`10005` — as BCD-hex set group codes. `equipselectlist.unity3d` gains 48 rows while preserving all existing rows; the DEX critical-hash contract follows the patched file. The 81 hero-exclusive sets from the same audit are not part of this default feature (see feature `03.22`), preserving the stock ticket lists, which contain no precondition-101 sets. The server's hardcoded summon pool and six-star rotation are unchanged (deferred follow-up). Inventory: `docs/SET_TICKET_COMPLETION.md` (issue #19).
- **Equipment Book hidden-set visibility (`03.21`, `--equipment-book-all-sets`, included in `--all`)**: clears the `_collection` flag in `equiphidetable.unity3d` on the 10 sets hidden from the Equipment Book (including Peace of Mind 4113 and Raboff's Great Strategy 5010) so `isHideEquipmentSet` no longer hides them; `_type`, `_loading`, row order and all other rows are preserved. Inventory: `docs/EQUIPMENT_BOOK_HIDDEN_SETS.md` (issue #19).
- **Hero-exclusive set ticket completion (`03.22`, `--hero-exclusive-set-tickets`, opt-in, not included in `--all`)**: restores the 81 hero-exclusive sets from the issue #19 audit (1 ★4, 11 ★5 and all 69 missing ★6 sets; `setitemtable._setPreconditionid == 101`) to both matching event and regular set-selection ticket lists as BCD-hex group codes. `equipselectlist.unity3d` gains 162 rows on top of the 03.20 standard rows when both features are enabled; existing rows are preserved. Four other hero-exclusive groups (3504, 3505, 3507, 4106) are outside the audit because they already have another acquisition source and remain untouched. Inventory: `docs/SET_TICKET_COMPLETION.md` (issue #19).

### Changed
- **Equipment set flat-attribute rebalance rounding (`03.18`, issue #21)**: every patched value and stacking cap is now rounded up after the multiplier × star factor in display units — to the next multiple of 50 for the standard attributes, and to the next multiple of 10 for Flat MP and MP regen so their small values do not jump to the next 50 (examples: Born Assassin 2pc 11,887.50 -> 11,900; Primitive Vital Force 2pc 4,687.50 -> 4,700 and cap 46,875 -> 46,900; Blue Moonlight Season 3pc 5,943.75 -> 5,950; Battle Priest 3pc MP 56.25 -> 60; Witch's Tool 2pc MP regen 14.40 -> 20; Mantra of Awakening 2pc MP 9 -> 10 and cap 90). The 378 rows and 32 caps keep their existing multipliers, star factors, five clones and tooltip literals; the Primitive Vital Force tooltip now reads 46,900, and two 3★ Hit rows (200 / 300 stock) round back to their stock value. Still datatable-only and runtime pending.

## [2.5.72] - 2026-12-19

### Added
- **Equipment set flat-attribute rebalance (`03.18`, `--equipment-flat-rebalance`, included in `--all`)**: every equipment set flat bonus is rescaled with the issue #21 rule — Attack ×25, HP ×28, Defense/Crit rate/Dodge ×2, Hit rate ×1.5, MP and MP regen ×3, Final Skill Power ×50, times the star factor of issue #15 (3★/4★ 0.60, 5★ 0.75, 6★ 1.00, Platinum and Soul Gear 1.00). 378 set effect rows in 266 sets plus the 32 `_maxParameterValue` stacking caps across the eight `skilleffecttable*` bundles; five rows shared by sets of different tiers are cloned (`161026100`-`161026104`) and repointed in the eight `skilldata*` bundles so each tier keeps its own factor, and the two descriptions that hardcode the cap (Primitive Vital Force "up to 1,000/2500", Irresistible Power "up to 3,200") follow the patched caps. Hail to the Lord! 3pc Attack (`154145088`) and Peace of Mind 2pc (`155193478`) keep the `03.17` hand-tuned values, and Echo Assassin 2pc (`156274756`) stays stock: its localized copies disagree. Datatable-only, no native code.
- **HP-percent buff caps (`13.07`, `--hp-percent-buff-caps`, included in `--all`)**: the caps of the HP-percent Attack/Defense effects follow the flat-attribute rule of issue #21 (Attack ×25, Defense ×2) instead of the numbers first proposed on #14. Lucas Skill 2 and Valkyrie Attack 15,000 -> 375,000; Pink Bean, Dojin and set Attack 10,000 -> 250,000; Valkyrie Defense 5,000 -> 10,000; set Defense 6,000 -> 12,000. Datatable-only in `core/hp_percent_caps.py` across the eight localized `skilleffecttable*.unity3d` and `skilldata*.unity3d` bundles: three cloned rows (`37163013`, `37031938`, `37097474`) keep the boss and Revenant Mace variants (`1083155`, `2299025`) on the stock caps and bindings, and the cap literals follow in the ten affected tooltips per locale (German/Spanish placeholders kept, Vietnamese set rows absent). No native code or server change; issue #14 stays open pending device validation.

## [2.5.71] - 2026-12-18

### Added
- **Guild Raid set buffs (`03.17`, `--guild-raid-set-buffs`, included in `--all`)**: accepted scope from issue #15 for the two Dark Fortress-only sets. **Hail to the Lord!** now grants 5% Final Skill Power at 2 pieces and 8,000 Attack plus 10% Guild Raid Clearance Score at 3 pieces. **Peace of Mind** replaces its 2-piece team Defense buff with ignoring 30,000 enemy Defense and keeps the 3-piece +2 maximum Guild Raid turns while adding 40% damage reflection. Implemented in `core/guild_raid_set_buffs.py` as a datatable-only patch across all eight localized `skilleffecttable*.unity3d` and `skilldata*.unity3d` bundles, with a new Dark Fortress-gated reflection row `155193482`, localized Peace tooltips, baseline checks, original-key re-encryption, round-trip verification, GUI/CLI parity and an independent inspector check. No native code or server change; issue #15 remains open and in review pending device validation.

### Fixed
- **Endorsi reflect duration asset gating (`12.12`)**: `needs_resource_archive_patch()` now includes `endorsi_reflect_duration`, so selecting `--endorsi-reflect-duration` alone patches the eight localized `skilldata*.unity3d` bundles and passes the post-build feature check.
- **Guild Raid DR opt-in default (`07.11`)**: the GUI now leaves `guild_raid_boss_no_debuff_resist` off by default, matching `--all` and the feature catalog instead of silently zeroing boss DR on every GUI build.
- **Guild Raid debuff-resistance verification (`07.13`)**: `expected_feature_keys()` now checks `guild_raid_boss_no_resist` independently from `guild_raid_boss_no_immunities`, and the DR feature status text no longer describes itself as debuff resistance.
- **Reference DEX validation**: `apply_all_patches()` now validates `classes8.dex` against the reference SHA-256 for SO-only builds too, so a non-reference client cannot pass through without `--force`.
- **Staged pre-publication verification**: `repack_and_sign_apk()` accepts a verifier and checks the signed staged APK before replacing the output; the CLI and GUI pass `inspect_apk`/`verify_report`, so a failed verification leaves the previous build untouched. The undocumented `FWT_SKIP_VERIFY=1` bypass was removed.
- **Documentation and CLI help**: fixed the `--all --force` README example (incompatible with the awakenings), corrected stale help for Fire Support, Rune Reveal, Awake Animations and dev log commands, removed retired `--dev-debuggable`/`--dev-snapshots`/`--lab-traps` flag references from DEV_BUILD and the dev manifest docstrings, and corrected the release verifier's alignment wording.
- **CI and dependencies**: `pip-audit` is now blocking on the Ubuntu audit job and `filelock` is pinned to a patched release; Linux unit tests run under Xvfb with `python3-tk` so the GUI rendering parity test executes.
- **CI mypy compatibility**: `core/awake_animation_clips.py` and `tools/probe_guild_hire.py` now use explicit return casts/annotations so the GitHub CI resolver (`mypy 2.5.0`) passes as well as the local pinned toolchain.

### Changed
- **Development dependency cleanup (`#16`)**: absorbed the Dependabot `hypothesis` bump from `6.170.34` to `6.173.3` in `requirements-dev.txt`; the superseded PR was closed. Runtime dependencies are unchanged.

## [2.5.70] - 2026-12-10

### Added
- **Endorsi Skill 2 Reflect Duration (`12.12`, `--endorsi-reflect-duration`, included in `--all`)**: `Compressed Shield` now casts its 37.5% Damage Reflection for **2 turns** instead of 1. `_turnEnd` 0 -> 1 on skills `1052739` / `3149891` across all 8 localized `skilldata*.unity3d` bundles; the tooltip's `@0-1` token renders `_turnEnd + 1` automatically, so no localized string edits are needed. The 80% Charming debuff on the same skill also lasts 2 turns (shared skill window, by design). Implemented in `core/endorsi_reflect_duration.py` with baseline checks, `packer="original"` re-encryption, round-trip verification, and an independent asset inspector check.

### Fixed
- **Recommended-hero screen crash (`08.08`, `DUNGEON_RECOM_INFO`)**: the always-on cave previously loaded a `StateSnapshot`, built `recom_list` with `friend_list_json`, and destroyed the snapshot with `StateSnapshot::~StateSnapshot` (`0x7E0A14`). That double-freed a state-owned buffer and crashed the client with `Scudo ERROR: invalid chunk state when deallocating` followed by `SIGABRT` (`pc 0xB3B918`, `lr 0x7E0B18`). Reproduced on 2.5.69, 2.5.70 `--all` and an always-on-only build, but not on a zero-patch control build; disabling `08.08` alone also removed the crash. The cave now answers `{"CMD":"DUNGEON_RECOM_INFO","packet_no":<echo>,"ERROR":0,"msg":"","recom_list":[]}` without loading any snapshot (`tools/gen_dungeon_recom_cave.py`, `core/dungeon_recom_info.py`, Unicorn tests in `tests/test_dungeon_recom_info.py`). Manual friend selection still works via `GET_FRIEND_LIST`; only the automatic pre-battle pick has no candidates, matching stock offline behavior.
- **Event Shop always open (`08.13`, always-on)**: the embedded server's shop catalog carried a fixed period (`2026-06-01 .. 2026-12-31`), so the Event Shop disappeared once the device clock passed 2026-12-31. Replaced 4,409 `start_date` rows with `2000-01-01 00:00:00` and 4,356 `end_date` rows with `2099-12-31 23:59:59`, both byte-length preserving with no cave. Other event windows and all purchase limits are unchanged; `event_limits_daily` (`02.05`) still governs daily purchase quantities. Tracked as `08.13` in the feature catalog and as an always-on baseline bugfix in the inspector.
- **Unlimited daily friend deletions (`08.14`, always-on)**: the client capped friend removal at 5/day through the inlined `GameDefs::MaxRemovalFriendCount = 5` (`FriendListItem::OnConfirmRemoveFriend` RVA `0x1C3F904` and `FriendMakeGUI::UpdateFriend` RVA `0x1C40938`). Because `libil2cpp.so` ships with Covault-encrypted method bodies, a 156-byte post-Covault installer in the unused `FunctionType::printRight` body (`0xB3D544`) chains into the second `patch_words` call (`0xAB0118`), replays the stock helper, and rewrites both comparisons to **500** through `PATCH_IL2CPP_HELPER` with per-site runtime validation. `LimitCountManager::ResetDaliyData` is untouched; the server `REQ_REMOVE_FRIEND` path needs no change.
- **Test-suite parity for the new always-on fixes**: the reference `result.counts` expectations in `tests/test_core_patches.py` now include `event_shop_always_open` and `friend_delete_limit`, and `test_reference_all_patch_counts_and_egl_integrity` derives `event_gene_unlimited` from `EXPECTED_PATCH_COUNTS` instead of a stale hard-coded value.
- **Donor clip validation (`tests/test_awake_animation_clips.py`)**: the `m_RotationCurves >= 30` sanity check now uses 20 for Kitty's `AndroidGirl_Skill2` donor (22 curves; the Alex/Sione Skill 3 donors keep 30), matching the Kitty animation layout added in 2.5.69.

## [2.5.69] - 2026-12-09

### Changed
- **Kitty Skill 2 (`12.10` `--kitty-rebalance`, `12.09` `--kitty-awakening`, `12.11` `--kitty-heros-mark`)**:
  - Knockback lowered from 10 to **5 tiles** (matching `_range = 5`, `_skillRangeType = 5`) and cloned from Warrior Guardian `34869344` (`_effectTarget = 0`, `_effectChance = 1.0`) so **every enemy in the ray** is pushed to the farthest reachable tile regardless of blockers.
  - Clean 4-slot resolution order: **face-away (`type 207`) → push 5 tiles (`type 122`) → stock Stun on DoT (`17371177`, 2 turns with `_turnEnd = 1`) → damage (`160%–200%` Atk)**, with localized `_tooltip` tokens mapped to `@4-3@3-0@0-1@2-3`.
  - **Cooperative Attacks enabled despite Push**: added a post-Covault client hook in `core/kitty_awakening_native.py` on `GameRule::IsCastableSkillWithCoopPlay` (`0x15D946C`) returning `true` for Kitty Skill 2 (`0x100062`), bypassing the engine's stock `type 122` Push exclusion.
  - **Guaranteed Back-Attack Direction Bonus**: added post-Covault hooks on `GameRule::CalculateDirectionFactor` (`0x15E8EE0` in `core/kitty_heros_mark.py`) and `GameRule::CheckDirectionFactorCondition` (`0x15D91CC` in `core/kitty_awakening_native.py`) so every enemy in Kitty Skill 2's ray receives both the full direction-bonus damage multiplier and the on-screen Direction Bonus indicator alongside the visual face-away.
- **Kitty Passive (`12.10` `--kitty-rebalance`)**:
  - Removed even/odd turn-parity logic from *Master of Mechanics*: `_effect01` recovers MAX HP **every turn** (`2%→20%`, new effect `0x1000610C` with `precondition = 255`), `_effect02` grants `+0.5%→+5%` Attack per enemy in range (`type 51`), and `_effect03` grants `+1%→+10%` Attack **while standing on Lava terrain** (`type 58`, `precondition = 116`, `_preconValue = 6.0`).
- **Kitty Hero's Mark Lv 10 (`12.11` `--kitty-heros-mark`)**:
  - **Own-tile Lava conversion for Skills 2 & 3**: resolves Kitty's live tile via `ICharacterAsset::get_tile` (`[caster + 0x28]`, direct `Il2CppClass.interfaceOffsets` lookup matching Alex Awakening) and temporarily sets `SkillData._skillEffectRange = 0, _skillEffectRangeType = 9` around the second `GameStage::ChangeTileType` call before restoring the original bytes. Skill 1 and the Awakening stay area-only.
  - **Counterattack Lava guard**: skips Lava terrain conversion when `castPowerInfos[0].attackType == SkillAttackType.Counter (3)` so Kitty's counterattacks do not flood the map with Lava.
- **Awakening Ver2 Full-Screen Cut-In & Animation Fix (`12.08` `--awake-animation-clips`, `12.09` `--kitty-awakening`)**:
  - Extended `12.08` to Kitty by injecting a clean `AndroidGirl_Skill3` clip (cloned from `AndroidGirl_Skill2`, leaving `AndroidGirl_Appeal` untouched) at `_animationNames[16]` and setting Kitty's Awakening skill to `_useParameterKind = 5` (matching Alex and Sione).
  - Fixed `core/kitty_awakening_native.py` so Kitty returns slot `0x10` when `12.08` is enabled, fixed the Alex 6★ row vaddr used for chain detection (`0x6DB754 -> 0x6DADFC`, which previously dropped Alex's animation hook when Kitty was also enabled), and updated `HandleInputState::CastingAction` (`0x1885DBC`) and Auto-Battle `ExcuteAttackStateWithAwakeningSkill` (`0x1A3901C`) to enter **`AwakeningAttackVer2State`** so Alex, Sione, and Kitty all display the full-screen portrait + Awake sound cut-in (`ShowSkillCutIn` / `etc_ui_skillcutin_01`) followed by their slot-16 `_Skill3` animation.
- **Documentation & Governance**:
  - Refreshed the README feature-group ID ranges to match `docs/FEATURE_CATALOG.md` (up to `01.11`, `02.14`, `03.16`, `04.08`, `06.12`, `07.14`, `08.12`, `12.11`, `13.06`), aligned the display name to "FWT Reborn Patch" across root docs, package metadata and the constitution (v1.0.3), brought `docs/PATCH_SPEC.md` up to date, restored the missing `[2.5.27]` entry from commit `c42d4f6`, and added release version-parity/tagging and maintainer direct-push notes to `CONTRIBUTING.md`.
- **Dependencies & Toolchain**:
  - Bumped compatibility-safe pins (`pandas 3.1.1 -> 3.1.2`, `pydantic-settings 2.16.3 -> 2.16.4`, `hypothesis 6.170.27 -> 6.170.34`, `pwntools 4.15.0 -> 4.15.1`, `polars[rtcompat] 2.1.0 -> 2.2.0`, `cryptography 50.0.2 -> 51.0.1` after byte-identical AES-CBC/PKCS7 cipher verification).
  - Pinned REA to `@6.8.0` in `AGENTS.md` and `docs/PATCH_SPEC.md` (REA `7.0.0` rejects the FWT `--binary` workflow) and synced the Linux host Node.js `26.12.1` toolchain docs.

## [2.5.68] - 2026-12-07

### Added
- **Story Dialogue Skip Button (`01.11`, `--story-skip-button`, in `--all`)**:
  - Added [`core/story_skip_button.py`](core/story_skip_button.py) (post-Covault installer at `0xAB3368` -> cave `0xB323EC..0xB329B8`, RW scratch `0xBE6B48..0xBE6B58`) hooking `DialogGUI.OpenDialogueWindow` (`0x1787194`), `ScenarioSkipButton.OnSkipSceneButtonPressed + 0x60` (`0x1AB1970`), and `SubSceneDialogueMgr.OnCloseDialogEvent` (`0x1D24104`) so the native dungeon `ScenarioSkipButton` appears during Lobby Story (`SubScenario`) dialogues and skips straight to story completion (`READ_SUB_STORY`) in one tap while leaving dungeon cutscenes untouched.
- **Kitty Awakening, Rebalance & Hero's Mark (`12.09`–`12.11`, included in `--all`)**:
  - `12.09` (`--kitty-awakening`, [`core/kitty_awakening.py`](core/kitty_awakening.py), [`core/kitty_awakening_assets.py`](core/kitty_awakening_assets.py), [`core/kitty_awakening_native.py`](core/kitty_awakening_native.py)): enables Kitty's 5★→6★ Awakening (`0x110065 → 0x110066`, Rock/Red Awakening Stones `2228245` via Momo donor `0xBA33C8`, 6★ stat growth `_hpf = 347`, `_apf = 107.4`) and unlocks **"Overdrive Cannonball"** (`0x100065`, cloned from MoMo's Awake with Passive Reset `t=165`, `44k–80k` Defense-ignoring damage, and `172%–235.9%` Attack damage).
  - `12.10` (`--kitty-rebalance`, [`core/kitty_rebalance.py`](core/kitty_rebalance.py)): adds **Lava** (`_moveType1 = 6`) as Kitty's 2nd terrain advantage alongside Glacier, and rebalances Skill 1 (`135%–200%`, Sione range `(5, 0)`, Amora 3×3 AoE `(1, 1)`), Skill 2 (`160%–200%`, 10-tile knockback, Khun face-away `t=207`, keeps Stun), Skill 3 (`200%–250%`, `60%–100%` DoT, `20%–40%` Weakening), and Passive (`+1%–10%` Atk per enemy, `+5%` Atk on even turns, keeps odd-turn HP recovery).
  - `12.11` (`--kitty-heros-mark`, [`core/kitty_heros_mark.py`](core/kitty_heros_mark.py)): adds **"Molten Core"** (`0x11006110`, cloned from MoMo's mark, `+5%–20%` Awake damage boost across Lv 1–10) with a `>= 2` Lava Terrain party set effect (`+10%` ATK and `+10%` Final Skill Power for all allies) plus a post-Covault `Character::TakeSkill` (`0x1F06D10`) runtime hook (`0xAB32FC` -> `0xB2E198`) that turns all of Kitty's active skills' affected tiles into **Lava** (`MovingType.Lava = 6`) once the mark reaches Lv 10.

## [2.5.67] - 2026-12-07

### Added
- **APK `android:versionName` patch version suffix**:
  - Updated [`core/apk_tooling.py`](core/apk_tooling.py) to append `-{APP_VERSION}` (e.g. `0.682-2.5.67` for release, `0.682-2.5.67-dev` for dev unless `--dev-keep-version` is set) to `android:versionName` in `AndroidManifest.xml` so the installed patch version is visible directly in Android App Info.
- **Costume Shop 90% Discount (`02.14`, `--costume-shop-discount`, in `--all`)**:
  - Added [`core/costume_shop_discount.py`](core/costume_shop_discount.py) discounting all 589 positive `price_jewelry` entries across `shop_kind: 22` (`item_category: 16`, both Hero costumes and Lord costumes) in `libfwt_local_server.so` by 90% (`max(1, price // 10)`).
- **Energy Flask 5-Hour Claim Windows (`06.11`, `--energy-flask-5h`, in `--all`)**:
  - Added [`core/energy_flask_5h.py`](core/energy_flask_5h.py) extending both daily Energy Flask claim windows from 3 hours (`12:00–15:00`, `18:00–21:00`) to 5 hours (`12:00–17:00`, `18:00–23:00`) across `libfwt_local_server.so` (`laboratory_use_fields` at `0xA65574`, `0xA65580`, `0xA655C8`, `0xA655D0`) and `files/Resources/datatable/laboratorytimezone.unity3d`.
- **Max Stamina Cap Raised (>999,999) (`06.12`, `--max-stamina-999k`, in `--all`)**:
  - Added [`core/max_stamina_999k.py`](core/max_stamina_999k.py) (post-Covault installer at `0xAB3360` -> cave `0xB35960..0xB35A34`) raising all 7 inlined `Define.MaxStamina` (`30000` / `30001`) comparison sites in `libil2cpp.so` (`0x178D838`, `0x17D7C0C`, `0x18226B8`, `0x1B2A088`, `0x1DA91F0`, `0x162545C`, `0x1626F64`) to `1,048,576` (`0x100000`).

### Changed
- **Alex Awakening (`12.01` / `12.02`, Destiny Lance terrain)**:
  - Updated `hook_take_skill_caster_tile` in [`core/alex_awakening_client.py`](core/alex_awakening_client.py) to also convert **1 cell around Alex's landing tile** (in addition to the existing **1 cell around the Boss's landing tile**) into permanent Thornbush after swapping positions, keeping single-target Boss damage, and updated the English tooltip in [`core/alex_rebalance.py`](core/alex_rebalance.py).

### Fixed
- **Expedition re-send `"mercenary already in use"` (`08.11`, `expedition_resend_fix`, always on)**:
  - Added [`core/expedition_resend_fix.py`](core/expedition_resend_fix.py) patching `0x94208C` (`mov w9, #0x16` -> `b #0x942220`) in `expedition_friend_selection_error_json` to skip the cross-expedition `friend_idx_1`/`friend_idx_2` busy check (`ERROR: -133`) while preserving duplicate-in-same-expedition (`-131`), self-selection (`-134`), and valid-friend (`-130`) checks.
- **Guild Raid / Unknown Paradise / Arena mid-battle daily/weekly reset `ERROR: -101` (`08.12`, `daily_reset_battle_fix`, always on)**:
  - Added [`core/daily_reset_battle_fix.py`](core/daily_reset_battle_fix.py) (cave `0xB29AC8..0xB29B74`, RW flag `0xBE6B40..0xBE6B44`): Guild Raid battles crossing daily/weekly reset are accepted and closed cleanly (displaying the score and returning to the lobby) while `is_scored_guild_raid_dungeon` (`0x8DE0B4`) returns `0` so today's score and play count remain untouched; Unknown Paradise (`0x816484`, `0x8165A4`) and Arena (`0x95CD80` in `refresh_arena_week_state`) also settle cleanly across cycle/week resets.

## [2.5.66] - 2026-12-06

### Added
- **Event Shop Gemstones & Limited Edition Order Fix (`02.12`, `--gemstone-shop`, in `--all`)**:
  - Added [`core/gemstone_shop.py`](core/gemstone_shop.py) replacing the three "Take Care of Summer" equips (`2236278`, `2237278`, `2238278`, including the NUL-split Copy 1 across `0x1DB2F1` and `0x2128DB`) with **Red Gemstone (`"200001"`)**, **Green Gemstone (`"200002"`)**, and **Blue Gemstone (`"200003"`)** (server hex codes for `item.unity3d` `2097153..2097155`) at **5 event coins** each with a **100/day** limit per color, and reordered Limited Edition `display_order` `21..30` cleanly (Costumes `21..24`, Awakening Golem Fragments `25..27`, Gemstones `28..30`).
- **Premium Shop Thematic Package Organization & Lv.6 Gems x10 (`02.13`, `--premium-shop-rebalance`, in `--all`)**:
  - Added [`core/premium_shop.py`](core/premium_shop.py) scaling the four Lv.6 Gem packs (`65236`, `65238`, `65240`, `65242` inside Starter Special Packages `103147..103150`) 10x from **3** to **30** Lv.6 gems per 200 crystals, and thematically organizing the 160 active packages in `Available year-round` (`package_group_code: "185"`) across all four live Premium Shop tabs: `Surprise Sale!` (`"112"`, 28 Equipment Set packages), `Limited-Time Package!` (`"111"`, 51 Costume & Soul Gear packages), `Starter Special Package` (`"215"`, 38 Starter/Gem/Collab Hero packages), and `Available year-round` (`"185"`, 63 Original FWT Hero packages).

### Changed
- **Alex & Sione Simplified Awake Animations (`12.08`, `--awake-animation-clips`)**:
  - Promoted `awake_animation_clips` (`12.08`) into `--all` in [`fwt_patcher.py`](fwt_patcher.py) and enabled `var_awake_animation_clips` by default in [`gui/main_window.py`](gui/main_window.py) (alongside `12.01` Alex Awakening and `12.04` Sione Awakening).
- **Mythical Stone Event Shop Price (`02.07`, `--mythical-stone-shop`)**:
  - Lowered the Mythical Stone (`2330278`) Event Shop offer price from **50** to **5** event coins in [`core/mythical_shop.py`](core/mythical_shop.py).
- **Event Shop Discount Special Product Tab (`02.03`, `--event-discount`)**:
  - Updated `apply_event_discount` in [`core/core_patches.py`](core/core_patches.py) to divide `Special Product` (`tab_pos: 3`) items by 100 from stock (1/10 of earlier 90%-off prices), preserve fixed-5-coin offers (`2040031`, `200001..200003`), and discount the NUL-split `2256278` row (`123` matched rows total).
- **Hero Gene Packs (`98x` Event / `10x` Honor+Ancient) & Unknown Paradise `6105` Lock Fix (`02.04`, `--event-gene-unlimited`)**:
  - Updated `apply_event_gene_unlimited` in [`core/core_patches.py`](core/core_patches.py) (cave `0xB29980..0xB29AC8`): Event Shop hero genes (`2239278..2261278`) now deliver **98 genes per purchase** (matching Amorrar `6101`) with a `232/day` client-safe `uint8` limit (`22,736` genes/day); Honor Shop (`1101, 1102, 1105`) and Ancient Shop (`110000..110004`) hero genes now deliver **10 genes per purchase** (matching Gemstone Shop & Guild Shop); and `shop_buy_count_for_code` (`0x880904`) returns `0` for these hero-gene codes and Unknown Paradise unlimited offers (`6105` 4★ Rune box & `6103` Unknown Fruit), fixing the `buy_count >= 255` single-purchase lock bug and self-healing existing saves.
- **Runes: Percentage-Only (`04.03`) & 4★ Boss Damage Reveal (`04.06`)**:
  - Updated [`core/core_patches.py`](core/core_patches.py) (`0x6ED510`) and [`core/apk_tooling.py`](core/apk_tooling.py) (`runeoption.unity3d`) to zero both `_valueType` `1` and `4` scaled flat rune attributes (`780` rows total -> `3,028` `%`-only rows).
  - Updated [`core/rune_reveal_max.py`](core/rune_reveal_max.py) (`04.06`) to gate Pink `+12` promotion on **4★ runes (`_runeGrade == 4`)** only via `0xA1E57C` (leaving 1★–3★ stock) and guarantee **+% Damage (to boss)** (`"429400"`, +16%) appears exactly once across sub-stat slots `1..3` (never slot `4`).

## [2.5.65] - 2026-12-05

### Added
- **Basic Hero Skill One-Click Max Upgrade (`13.06`, `--basic-skill-max`, in `--all`)**:
  - Added [`core/basic_skill_max.py`](core/basic_skill_max.py) (cave `0xB3B608..0xB3BA84`, hooking `0x800E40` in `CreatureSkillStateAccess::level_up` and `0x8C4CF0` no-mix split) so a single gold upgrade takes any basic hero skill (slots 0–2) straight to its maximum level while charging the exact summed stock gold cost (and clamping to the highest affordable level when gold is insufficient). Covered by Capstone and Unicorn tests in `tests/test_basic_skill_max.py`.
- **Rune Attribute Reveal, Rune Max Upgrade & Guaranteed Equipment +10 (`04.06`, `04.07`, `03.12` in `--all`; `04.08` opt-in / excluded from `--all`)**:
  - `04.06` (`--rune-reveal`, [`core/rune_reveal_max.py`](core/rune_reveal_max.py), cave `0xB36100..0xB362C8`, in `--all`): hooks `0xA2E310` inside `grant_rune_json` so newly granted runes (mail/boxes) receive `"enchant_cnt":12`, are promoted to 5★ (`max_enchant_cnt = 15`) via `normalize_rune_row_json` (`0x914828`), and roll all 4 random sub-stats via `0xA2E65C` before delivery, leaving existing saves untouched.
  - `04.07` (`--rune-max-upgrade`, [`core/rune_reveal_max.py`](core/rune_reveal_max.py), cave `0xB36080..0xB360A0`, in `--all`): hooks `0x828338` (`RUNE_ENCHANT`) so one normal gold upgrade takes any rune (`+0`..`+14`) straight to 5★ `+15` with forced success at single-step gold cost, while keeping Guaranteed Rune Upgrade (`RUNE_AUTO_ENCHANT`) at `+12` by default so players can preview attributes and sell unwanted runes.
  - `04.08` (`--rune-guaranteed-15`, [`core/rune_reveal_max.py`](core/rune_reveal_max.py), cave `0xB360A0..0xB36100`, opt-in / excluded from `--all`): hooks `0x827104` (`RUNE_AUTO_ENCHANT`) so guaranteed rune upgrades targeting `+12` also jump straight to 5★ `+15` (leaving explicit lower targets like `+3/+6/+9` untouched).
  - `03.12` (`--equipment-guaranteed-10`, [`core/equipment_guaranteed_10.py`](core/equipment_guaranteed_10.py), cave `0xB35DE4..0xB36080`, in `--all`): relocates and extends `kFwtDecidedEnchantRows` from 45 to 50 rows (adding step-9 decided-gold costs for quality grades 1..5), updates `0x89FFBC`/`0x89FFC0` and loop bound `0x8A01A0`, and hooks `0x7EB358` inside `EQUIPMENT_AUTO_GRADEUP` so guaranteed enhancement requests for `+9` upgrade to `min(10, max_enchant_cnt)` across both plan cost calculation and `EquipmentGradeupStateAccess::gradeup`.
  - Covered by Capstone and Unicorn tests in `tests/test_rune_reveal_max.py` and `tests/test_equipment_guaranteed_10.py`.
- **Soul Gear & Costume One-Click Max Enhance / Upgrade (`03.13`–`03.16`, in `--all`)**:
  - Added [`core/soulgear_costume_max.py`](core/soulgear_costume_max.py) (cave `0xB37724..0xB37B4C` plus in-place hooks):
    - `03.13` (`--soulgear-enhance-max`): takes Soul Gear straight to `+10` in one click while summing the stock per-step enhancement costs (`0x8B2E80` / `0xA1C300`).
    - `03.14` (`--soulgear-upgrade-max`): upgrades Soul Gear straight to max tier in one click (`0x8B2D60` / `0xA1C368`).
    - `03.15` (`--costume-enchant-max`): enhances a Costume straight to `+10` in one click (`0xA1B624` / `0xA1B890`).
    - `03.16` (`--costume-upgrade-max`): upgrades a Costume straight to max rank (`+5`) in one click (`0xA1B704` / `0xA1BA50`).
  - Covered by Capstone and Unicorn tests in `tests/test_soulgear_costume_max.py`.
- **Alex & Sione Simplified Awake Animations (`12.08`, `--awake-animation-clips`, opt-in / excluded from `--all`)**:
  - Added [`core/awake_animation_clips.py`](core/awake_animation_clips.py) to inject donor Biped `_Skill3` `AnimationClip` assets with matching body and weapon bone hierarchies (`Dominic_Skill3` -> `Paladin_Skill3` in `paladin.unity3d`; `Dojin_Skill3` -> `Scione_Skill3` in `scione.unity3d`), append their PPtr to all 7 hero prefab `Animation.m_Animations` lists (leaving empty attachment `Animation` components untouched), populate `_animationNames[16]` (extending Paladin's 16-element array to 17 and preserving Sione's existing 17-element `Scione_Cos_03` layout), and register the `.anim` asset in `AssetBundle.m_Container`.
  - Updated [`core/alex_awakening_client.py`](core/alex_awakening_client.py), [`core/sione_awakening_native.py`](core/sione_awakening_native.py), and [`core/awake_animation_clips.py`](core/awake_animation_clips.py) so `use_skill3_anim=True` switches `SkillContainer::get_animationType` (`0x2022FA0`) from `mov w0, #3` (`Skill2`) to `mov w0, #0x10` (slot 16) and chains `0xAB3378` through cave `0xB29800..0xB29980` to redirect Auto-Battle `ExcuteAttackStateWithAwakeningSkill` (`0x1A3901C`) for `0x100185`/`0x100307` into `AttackState` (`0x1A390F8`), making simplified `_Skill3` playback work in both Manual and Auto-Battle without touching `--all` or stock builds (`use_skill3_anim=False`). Requires `--alex-awakening` and/or `--sione-awakening`.

### Changed
- **Owned Costume Package Shop (`02.08`, `--costume-packages-all`, in `--all`)**:
  - Added a fourth code cave (`0xB358C0..0xB35958`, hooking `0x987C50`) via [`tools/gen_owned_costume_caves.py`](tools/gen_owned_costume_caves.py) and [`core/costume_packages.py`](core/costume_packages.py) to filter out costumes that have already reached max upgrade level (`upgrade_costume >= 5`).
  - Renamed GUI feature group `03` to `"Equipment, soulgear and costumes"` in [`gui/feature_catalog.py`](gui/feature_catalog.py) and [`docs/FEATURE_CATALOG.md`](docs/FEATURE_CATALOG.md) to accommodate `03.12`–`03.16`.

### Fixed
- **Dungeon retreat / defeat `"Not enough Crystals."` popup (`08.10`, `dungeon_retreat_fix`, always on)**:
  - Device capture on `2.5.64-dev` and `libfwt_local_server.so` disassembly confirmed that giving up a regular dungeon (`"700100"`) sends `GAME_RESULT` with `"is_win":false` and `"score_type":1`, hitting `0x8080B0` (`cbz w8, #0x810740`) → `0x810740..0x810770` (which rejected `is_win == 0` unless `score_type == 4 && score == 0 && score_bonus == 0 && replay_data == "null"`) and returning `ERROR: -101` (`ERROR_NOT_ENOUGH_JEWELRY` → `"Not enough Crystals."`).
  - Added [`core/dungeon_retreat_fix.py`](core/dungeon_retreat_fix.py) replacing the four matching `is_win == 0` rejection branches with `nop` (`0x8080B0` `GAME_RESULT`, `0x81115C` `INFINITY_RESULT_GAME`, `0x812B80` `TOG_RESULT_GAME`, `0x8167BC` `RIDDLE_RESULT`), preserving upstream field validation and downstream zero-reward / closed `pending_battles` state handling.
- **`--dev-log-limit 0` / uncounted `--dev-log` 64-bit pointer truncation (`core/core_patches.py`)**:
  - Replaced `encode_mov_w` (`add w<rd>, w5, #0`) with 64-bit `encode_mov_x` (`add x<rd>, x5, #0`) in `_build_dev_log_cave` so ARM64 heap payload pointers above 4 GiB are never truncated.

## [2.5.64] - 2026-12-03

### Added
- **Guild Raid mercenary gem bridge (`07.14`, `--guild-raid-mercenary-gems`, in `--all`)**:
  - Bridges cloned mercenary equipment's synthetic negative `equip_idx` back to the player's original positive `equip_idx` so all socketed gem bonuses (including MP when paired with `12.07`) apply on Guild Raid self-mercenaries — **device-validated in this build**, instead of returning `EmptyGemAttributes`.
  - Self-relocating post-Covault dual installer hooked at `0xAB3364` (`add x1, x1, #0xeb7` -> `bl 0xB3BD7C`) inside `AbstractManglingParser::parseFunctionType` (`0xB3BC10..0xB3C16C`, 1,372 B; all runtime-modified bytes strictly below `0xB3C000` on single 16 KB page `0xB38000`).
  - Installs **Hook A** over `0x16041B4..0x16041C0` (ending at `str x8, [x21, #0x10]` inside `GameRule.CreateDummyInventoryCreature`, resuming at `0x16041C4`) to record `{synthetic < 0, original > 0}` into a 128-entry ring-buffer side table at `0xBE6338..0xBE6B38` (monotonic 8-byte cursor at `0xBE6B38..0xBE6B40` in the loader-mapped `LOAD[4]` RW tail page, leaving `p_memsz` untouched for `alex_awakening` compatibility), and **Hook B** over `InventoryGemsManager.GetBonusAttributes(long)` (`0x1EF0168..0x1EF0174`, resuming at `0x1EF0178`) to remap negative `x1` on hit while leaving positive IDs and misses untouched. Both stubs fail closed with zero PC-relative instructions; covered by Capstone and Unicorn tests in `tests/test_guild_raid_mercenary_gems.py`.
- **Guild Raid boss 0% debuff resistance (`07.13`, `--guild-raid-boss-no-resist`, in `--all`)**: debuff *resistance* (effect type `127`, `저항력`) is a percentage chance to shrug off a debuff the unit is not fully immune to — distinct from immunity. The 70 Guild Raid boss rows reach exactly one such effect through their skills (`_skillEffectId 36179971`, stock `_effectValue 0.30` + `0.01/level`), and no skill outside the Guild Raid boss set references it, so zeroing that row in all 8 `skilleffecttable*.unity3d` bundles removes the resistance without touching any hero, potential or equipment. Combined with `07.12`, debuffs the bosses are not immune to now land 100% of the time.
- **MP Gem Bonus (`12.07`, `--mp-gem-bonus`, opt-in / excluded from `--all`)**:
  - Hooks `StatContainer.GetMaxMPBonusConstant` (0.682 client RVA `0x16E4EBC`) via a self-relocating post-Covault installer at `0xAB336C` (`add x2, x2, #0x3fd` -> `bl 0xB30DB0`) in the free `AbstractManglingParser::parseEncoding` tail (`0xB30C88..0xB30FFC`, 884 B: 296 B hook body + 552 B installer/helpers + 32 B runtime replay buffer `0xB30FD8` + 4 B idempotence flag `0xB30FF8`).
  - Reads and structurally validates the 4 stock prologue words at boot (rejecting branches, `ret`, `adr`, `adrp`, and `ldr <literal>`) without baking client bytes, copies them into the replay buffer with an absolute jump back to `RVA + 0x10`, type-checks `dataContainer->klass->vtable` (`+0x122` / `+0x130`, clamped to 255) for `CreatureDataContainer.GetEquipment(int)` (`0x1F714E0`) so non-creature `ICharDataContainer` types bail safely without touching `+0xF8`, dispatches `i = 0..14` through the matched vtable slot, and sums positive `GemAttributes._mp` (`+0x4C`, ignoring stock `-1` sentinels) via `InventoryGemsManager.get_Instance()` (`0x1EF3778`) and `GetBonusAttributes(long)` (`0x1EF0168`) for all heroes and Guild Raid mercenaries.
  - Ships opt-in (`--mp-gem-bonus` / GUI toggle `12.07`, disabled by default and omitted from `--all`). **Device-validated in this build**: an MP gem raises Max MP both on the hero screen and in battle; covered by Keystone/Capstone checks and Unicorn emulation in `tests/test_mp_gem_bonus.py`.

### Fixed
- **`07.11` was zeroing boss DEF, not debuff resistance**: the feature labelled "Guild Raid boss 0% Debuff Resist" writes `_dr = 0.0` in `monsterdata.unity3d`, and `_dr` is the DR (damage reduction / defence) stat — the same stat `StatContainer.GetDRBonusConstant` returns and the DEF gem (`4678`) feeds. It shipped inside `--all` in 2.5.63, so Guild Raid bosses lost 10%–25% DR (about +11% to +33% damage taken). It is now **opt-in only**, out of `--all`, and relabelled in the CLI, GUI and inspector as `0% DR (Defence), not debuff resist`.

## [2.5.63] - 2026-12-02

### Added
- **Sione Awakening, Rebalance & Hero's Mark (`12.04`–`12.06`, included in `--all`)**:
  - `12.04` (`--sione-awakening`): enables Sione's 5★→6★ Awakening (`0x120305 → 0x120306`) using a Scissors-type (`_creatureType = 2`, Green Awakening Stone `2228261`) donor rule, and adds **"Your worst nightmare"** (`0x100307`, 4-turn cooldown, S3 range/FX, Heuksa Awake AoE/icon, 600%–1200% damage, 300% DoT for 3 turns, conditional 16%–25% current HP Poison for 3 turns).
  - `12.05` (`--sione-rebalance`): adds **Poison** (`_moveType1 = 7`) as Sione's 2nd terrain advantage and updates *From Death* (`1049345` → `1049349` / `1049350`) for permanent `+3,000` Attack on kill and `+6,000` Attack on ally death sharing a `30,000` Attack cap.
  - `12.06` (`--sione-heros-mark`): adds **"Black Bride's Book"** (`0x12030110`) with Evan's Hero's Mark icon/stats, `+4%–40%` Skill 1 damage (`Lv 1–10`), and a `>= 2` Scissors party set effect (`+10%` Final Skill Power, `+20%` Reflect Damage).
- **Guild Raid Boss 0% Debuff Resist & Vulnerability Options (`07.11`–`07.12`, included in `--all`)**:
  - `07.11` (`--guild-raid-boss-no-debuff-resist`): sets `_dr = 0.0` across all 70 Guild Raid boss rows in `monsterdata.unity3d` regardless of spawn level (`-1.0`, `10.0`..`25.0` → `0.0`).
  - `07.12` (`--guild-raid-boss-no-immunities`): removes Decrease Defense (`33`, `132`), HP% DMG (`72`, `79`), and Weakening (`22`) immunities from all 70 Guild Raid bosses in `powermon.unity3d` while preserving crowd-control and instant-death immunities.
- **Event Shop Perfect Gene `10x100/day` (`02.11`, `--event-perfect-gene-1000`, included in `--all`)**:
  - Updated Event Shop offer `2219278` (`39999`) in `libfwt_local_server.so` from 5 daily purchases of 10 (`50/day`) to 10 daily purchases of 100 (`1,000/day`).

### Removed
- **Retired development features (`10.01`, `11.01`, `11.02`)**: `--dev-debuggable` (blocked by AppSealing at runtime), `--dev-snapshots`, and `--lab-traps` (unimplemented placeholders) were removed from the CLI, from `DevOptions`, from the GUI and from `EXPECTED_PATCH_COUNTS`; `docs/FEATURE_CATALOG.md` now documents the three IDs as retired and reserved against reuse.

### Fixed
- **Sione Awake DoT scaling (`12.04`)**: updated `Your worst nightmare` DoT (`0x10030701`) from flat `300%` to progressive `30%–300%` (`_effectValue = 0.30`, `_effectValueFactor = 0.30` across Lv `1..10`).
- **6★ Awakening stat growth (`_hpf`, `_apf`) for Alex (`12.01`) and Sione (`12.04`)**: stock 6★ rows for unawakened heroes carry 5★ growth factors (`_hpf`, `_apf`). Scaled `0x130186` (Alex, `combatType = 3` Balance median: `_hpf 87 → 347`, `_apf 21.2 → 83.5`) and `0x120306` (Sione, `combatType = 2` median: `_hpf 71 → 280`, `_apf 28.7 → 109.9`) across all 8 localized `creaturedata*.unity3d` bundles, and documented the benchmark in `docs/HERO_AWAKENING_GUIDE.md`.
- **Mythical Stone (`2040031`) restart inventory sync (`08.07`, `convert_hex_guard`)**: extended `core/convert_hex_guard.py` with a server-side filter in `items_for_client_json` (`0x913A64` → cave `0xB30BC4`) that omits non-hex template rows (such as `13000K` and `13000Y`) from `GET_MY_ITEM_INFO`, preventing the client's `OnGetMyItemInfo` dictionary from throwing `ArgumentException` on duplicate `-1` keys and ensuring `2040031` loads on every restart.
- **VIP Mystery Dungeon mercenary cancel lockout (`08.09`, always on)**: cancelling the pre-battle mercenary selection for a Mystery Dungeon ticket left its `mail_idx` in the server's `pending_battles` (`RIDDLE_START` with `req_recommend_friend = true`), and the next attempt was rejected with error `-101`, permanently locking the ticket out. `core/riddle_merc_cancel_fix.py` rewrites `0x804C84` (`tbz w19, #0, #0x804D24` → `b #0x804D24`) so mercenary selection can be re-entered while the ticket is still in the mailbox (still verified at `0x803D74` and `0x803D88`); the fix is built in, shown as "always on" in the GUI and reported by `--inspect`.
- **`--inspect` coverage for the 2.5.63 features**: `core/patch_inspector.py` now reports `event_perfect_gene_1000`, `riddle_merc_cancel_fix`, `sione_awakening`, and `sione_heros_mark` instead of leaving them unreported.
- **Alex Hero's Mark false negative in `--inspect` when Sione's Hero's Mark is also active (`12.01` / `12.06`)**: both features share the `fwt_valid_soulgear_idx::kIds` stub region at `0xB30B24 + idx * 32`, so verification rejected the Sione-chained branch word as "not applied". `core/alex_heros_mark.py` now accepts either the feature's own `b` or the equivalent chained branch.

## [2.5.62] - 2026-11-26

### Fixed
- **Preserve plaintext `UnityFS` format for `stringtableenglish.unity3d` (`08.01`, `--english`)**: in `2.5.61`, `core/apk_tooling.py` encrypted `stringtableenglish.unity3d` with AES-CBC after patching its 10 leftover Korean rows, even though the stock bundle is stored as unencrypted `UnityFS`. That caused the game client to reject the encrypted bundle and fall back to Korean `stringtable.unity3d` across server selection, lobby, and menus. Preserved plaintext `UnityFS` output for unencrypted datatables in `core/apk_tooling.py`, added a plaintext-container assertion in `core/english_localization.py` (`inspect_english_localization_assets()`), and covered it in `tests/test_english_localization.py`.

## [2.5.61] - 2026-11-26

### Added
- **Complete English localization for Summon, Shop, mini-shops, server UI, and leftover client tables (`08.01`, `--english`, included in `--all`)**:
  - Added `core/english_localization.py` and `core/english_localization_data.py` translating all **1,735** unique Korean strings across **4,097+** embedded JSON catalog arrays in `libfwt_local_server.so` (Shop hub categories, banners, mini-shop items/packages/descriptions, Summon banners/bubbles/guarantees, and event headers), plus **44** SHA-256-verified NUL-split boundary fragments and 9-language event headers.
  - Translated all **796** user-facing small NUL-terminated C++ strings in `.rodata` (including Summon `Change Rotation`, rotation dialog/timer, Tower of Dawn rules, stage/achievement missions, and event mails) within exact original UTF-8 byte budgets, including exact-length matches for the 4 fixed-`memcpy` literals and a two-instruction ARM64 SSO update at `0xA4B17C`/`0xA4B184` (`"5+ attempts"`).
  - Translated the **10** leftover Korean rows in `stringtableenglish.unity3d` and **4** repair labels in `shipyarddataenglish.unity3d` inside `assets/fwt_resources_v1.zip`, updating `ResourceContract` automatically.
  - Updated `core/hero_shop_offers.py`, `core/mythical_shop.py`, `core/surprise_transcendence_package.py`, and `core/patch_inspector.py` so `--english` and all shop patches (`02.07`, `02.09`, `02.10`) compose and verify cleanly together.

## [2.5.60] - 2026-11-25

### Fixed
- **Boot-time register preservation in `07.10` (`guild_raid_skill_turn_gate`) & `08.07` (`convert_hex_guard`)**: `installer_entry` now preserves caller-saved `x0..x3` across `PATCH_IL2CPP_HELPER` (`0xAB575C`) before returning into `__android_log_print` (`0xAB3378`), preventing boot-time `x0..x3` corruption; verified with Unicorn sentinel assertions.
- **Inspector & release-gate integrity (`core/patch_inspector.py`, `tools/verify_release_apk.py`)**: reconciled `alex_heros_mark` (`12.03`) native `.so` + resource checks instead of letting `asset_only_specs` discard `.so` results; added `dungeon_recom_info` (`08.08`) to `BASELINE_BUGFIX_KEYS` in `verify_release_report()`; fixed `tools/verify_release_apk.py` ZIP local header offset (`+26`) and integrated full `inspect_apk()`/`verify_release_report()` checks; bounded ELF program header reads in `check_apk_alignment()`.
- **Core engine, CLI, GUI & tooling reliability**: fixed `archive_additions` dropping & non-deterministic timestamps in `_patch_resources_zip_file()`; fixed `apply_lan_redirect()` pre-mutation idempotency & validation; centralized `validate_patch_options()` in `fwt_patcher.py` and allowed `--install --uninstall --restore`; fixed GUI Dev toggle state trapping, `-dev` stem slicing, modal About/Changelog grab deadlock, LAN validation, and pre-install cancellation; hardened `tools/create_distribution_zip.py` (`.env` dotfile exclusion + deterministic `source/README.txt` timestamp), `tools/extract_env_keys.py` (`0o600` atomic temp file), `tools/patch_labcount_datatable.py` (`adb pull`), and `scripts/setup-linux-toolchain.sh` (TLS/checksum enforcement).
- **Test suite, CI & documentation parity**: synced `2.5.60` across `core/version.py`, `pyproject.toml`, `README.md`, and `docs/FEATURE_CATALOG.md`; updated `tests/test_release_flag_line.py`, `tests/test_suite_health.py`, `tests/test_gui_feature_parity.py`, `tests/test_version.py`, and added synthetic Principle V unit tests (`tests/test_principle_v_invariants.py`).

## [2.5.59] - 2026-11-25

### Added

- **Guild Raid lord skills auto-cast at most once per turn (07.10, `--guild-raid-skill-turn-gate`, shipped in `--all`)**: stock auto-cast re-fired a reserved lord skill whenever the gauge recharged inside the same turn — wasted energy for one-turn buffs. A 388-byte cave at `0xB30990` (dead `AbstractManglingParser::parseEncoding` tail, entered from the boot word `0xAB3374` — `mov w4, w19` — which runs after the five existing installers) installs a 4-word absolute trampoline over `Player$$ExecuteReservedLordSkill` RVA `0x018E6FF0` (`0x2A1403E0, 0xAA1F03E1, 0x97FC1B68, 0x370019C0` — the last stock hold gate `mov w0,w20 / mov x1,xzr / bl 0x17edd98 / tbnz w0,#0 -> hold`), common to all four guild skills and disjoint from the 07.06 Fire Support stub at `0x018E7060`. The body replays the displaced block, then gates Guild Shelling (`0x20000001`), Absolute Protection (`0x20000003`) and Combat Support (`0x20000004`) against a 16-byte state slot at `0xBE62C8` (`{GameStage instance, currentTurnNo, cast bitmask}`, mapped RW page tail right after `alex_awakening_scratch`): a set bit holds the cast at `0x018E7334` — reservation (check) kept, gauge undrained — until `GameStage::get_currentTurnNo` advances; an unset bit is marked and the flow resumes at `0x018E7000` straight into the stock manager reload and the 07.06 stub. Fire Support (`0x20000002`) is never marked, so its minion gate keeps full authority; unexpected ids and a null `GameStage::get_instance` fail open to stock; a new battle resets the state on instance change. Practice Battle (same `stageType == 7` path) gets the same gate. Reference patch count: 2; emulated end-to-end with Unicorn in `tests/test_guild_raid_skill_turn_gate.py` (per-skill bits, same-turn hold, turn-advance release, Fire Support unmarked, stock-hold precedence, fail-open, instance reset, installer helper write/refuse/skip) and registered against every other cave and scratch slot in `validate_cave_layout()`.

## [2.5.58] - 2026-11-22

### Changed
- **Merlin picks the deadliest Awakening, not the nearest ally (14.03, same `--merlin-auto-support`)**: between two reachable allies whose Awakening skill is one turn from ready, `CompareFindTargetStep + 0x178` used to decide by team slot order — and stock distance decided whenever the slot comparison fell through — so Merlin could walk to the ally next to her instead of the one whose Awakening actually hits harder. The two cross-ally calls in the `14.01` cave body (`0xB2B468` / `0xB2B474`) now call `awaken_power` (`0xB3088C`, appended to the `0xB30538` cave, 852 -> 1112 B), which sums the ally's Awakening damage multipliers from `SkillData._effect01..04` resolved through `SkillEffectTableManager::GetData` (`0x202730C`), counting only `_skillEffectType == 0` (damage) rows. It returns `0x7FFF - power`, so the untouched `b.lt` keeps meaning "lower rank wins" and "no Awakening skill" (rank `0x7FFF`) ranks last: a support/heal Awakening never outranks a damaging one. Distance only matters again when both ranks tie. Same cave, same option, same patch count (4); emulated in `tests/test_merlin_auto_support.py` (power ordering, non-Awakening ally, equal-rank distance fallback, stun-only and multi-effect Awakenings).
- **Merlin Slot-1 Auto Mode casts before stepping onto bonus cells (14.02, same `--merlin-auto-support`)**: `14.01` fixed *who* Merlin supports, but `CharactersAI::InitActing` (`0x1A35F2C`) calls `MoveEnableToTile` at `0x1A35F68` **before** any skill evaluation, and that call sets `AIPhaseAction` — the following `NormalStateFindTargetWithPath` then returns immediately, so a reachable bonus/occupy/item cell outranked every skill. A new 828-byte cave at `0xB30538` (dead `parseEncoding` tail, straight after `dungeon_recom_info`; entered by turning the 14.01 installer's tail `ret` at `0xB2B244` into `b 0xB30538`) installs a fifth 4-word absolute trampoline at that call site. For Merlin in Team Slot 1 in Auto Mode the body now runs before the tile move: every skill index above *Magic infusion* uses the stock pair (`IsEnableUsingSkill` + virtual `EnableUseSkillToTarget`, `useportal = 1`) — so a ready Awakening skill (`1053189`, slot 4) is **cast** instead of walking — and *Magic infusion* (`1053188`) then runs the stock support branch only (object + ctor + controller `SetState`/`Execute`/`IsExecuted`, without the `FindAttackPlayer` fallback). Any decline replays the four displaced words and resumes at `0x1A35F78`, i.e. the cell move happens exactly as before; Merlin's ordinary attacks in slots 0/1 still lose to the cell, and manual play, Slots 2+, mercenaries, monsters and PvP defense never reach the body. Reference patch count rises from 3 to 4; emulated end-to-end with Unicorn in `tests/test_merlin_auto_support.py` (cast-wins, no-ally fallback, Awake-wins, Awake-declined, and eight guard exclusions that must not call into the client).

### Fixed
- **Mercenary auto-select recommendations (08.08, always-on `dungeon_recom_info`)**: the embedded server never implemented `DUNGEON_RECOM_INFO` — one of the protocol's empty stubs — so the pre-battle "auto select" option received a generic `{"ERROR":0,"msg":""}` ack with no `recom_list`, and no friend mercenary was ever picked automatically (manual selection worked, since `GET_FRIEND_LIST` serves the full 164 KB roster). A new 832-byte cave at `0xB301F8` (unused `itanium_demangle::AbstractManglingParser::parseEncoding`, demangler-only profile) wraps the only dispatch call in `fwt::EmbeddedStub::handle_json_request` (`0x7DAED0`): it byte-scans the request for `"DUNGEON_RECOM_INFO"` without any C++ call and forwards every other CMD to the stock dispatcher untouched; on a match it echoes `packet_no` via the server's own `int_field` (`0x7E08B8`), loads the state via `load_state_snapshot` (`0x7DDECC`), builds `recom_list` with `friend_list_json` (`0x8D5674`, key `"friends"` — the same source `START_GAME` serves as `recommend_list`), and answers `{"CMD":"DUNGEON_RECOM_INFO","packet_no":<echo>,"ERROR":0,"msg":"","recom_list":[...]}`; if the state cannot load it falls back to the stock plain ack. Reference patch count: 2 (hook + cave); emulated end-to-end with Unicorn in `tests/test_dungeon_recom_info.py` (both libc++ string layouts, passthrough ABI preservation, plain-ack fallback, edge-length payloads, single-digit `packet_no` echo).

## [2.5.57] - 2026-11-22

### Fixed
- **Merlin Slot-1 Auto Support true cooldown check (14.01, `--merlin-auto-support`)**: the `IsUseSupportSkillState` hook body tested `[Skill + 0x30] == 1` as if it were the remaining Awakening cooldown, but that field is a turns-**elapsed** counter (`Skill::ResetRemainCoolTime` `0x1B718E0` stores `0` there), so the check failed for any Awakening skill with `_cooltime != 2`, or with Lord/stage/buff cooldown modifiers applied — and it wrongly accepted allies whose Awakening skill was two or more turns from ready. The check at `0xB2B3CC` now tail-calls the client helper at `libil2cpp` RVA `0x1606428` (`IsAwakeningSkill(skill) ? Skill::GetCurrentCoolTime(skill) : -1`) through a new 48-byte trampoline cave at `0xB2B620..0xB2B650` (free `parseName` tail, registered in `validate_cave_layout()`), preserving `x8`/`x9`/`x10`/`x30` around the call. Team slot tie-breaking, stock healing rules, manual play, Slots 2+, and enemy/PvP defense AI are unchanged; reference patch count rises from 2 to 3.

## [2.5.56] - 2026-11-22

### Added
- **Feature 13.04 (`--trait-multi-unique`) — Unique Attributes per Multi-Roll Trait Batch**: Multi-roll (10x) Trait changes never repeat the same attribute (`potentialType`) within one rolled batch while leaving single-roll draws and `trait_allow_duplicates` (`13.02`) cross-slot stacking intact, with graceful fallback if a modded table exhausts unique candidates.
- **Feature 13.05 (`--trait-immunity-weight-x2`) — Double Immunity Trait Weights (Slots 3-5)**: Increases immunity Trait roll weights in Slots 3, 4, and 5 (`kFwtPotentialDataRows` rows `300`..`302`, `potentialType` `35`/`36`/`37`) from stock `335` to `20,000` (2x the `10,000` normal-stat weight).
- **Hero Trait max-quality rolls (13.01, `--trait-max-quality`, included in `--all`)**: rewrites `kFwtPotentialDataRows` (`0x6CBBC8`) against `kFwtPotentialGradeRows` (`0x6D242C`) so every weighted `(potential_type, slot_phase)` pool assigns 100% of its weight to its highest-grade (`grade == 5`, pink) row while keeping each attribute's original roll odds.
- **Allow duplicate hero Traits across slots (13.02, `--trait-allow-duplicates`, included in `--all`)**: patches `0x8BFF74` (`b.eq 0x8C00F0` -> `b 0x8C00F0`) in `choose_potential_code_json` (`0x8BFDF0`) to bypass building the cross-slot `potentialType` exclusion set, allowing multiple slots on the same hero to roll the same stat (e.g. `+400 Crit Rate`) while preserving current-slot `pt_code` exclusion (`w4 = 1`) on Modify Trait.
- **Hero Limit Break +10 levels per step (13.03, `--limit-break-step-10`, included in `--all`)**: updates all 45 rows of server `kFwtCreatureLimitBreakCosts` (`0x756CF0`) and client `limitbreakcost.unity3d` so each Limit Break jumps to the next 10-level milestone up to Lv 120 (`70→80→90→100→110→120`) while keeping single-row costs orthogonal to `--limit-break-cost-fixed`, `--limit-break-cost-tenth`, and stock prices.
- **Merlin Slot-1 Auto Mode support targeting (14.01, `--merlin-auto-support`, included in `--all`)**: installs a post-Covault client hook (`0xAB3300` -> `0xB2B1B4`) on `AIStatePhaseFindSupport` / `InPlace` (`IsUseSupportSkillState` and `CompareFindTargetStep`) so Merlin in Team Slot 1 during Player Auto Mode casts *Magic infusion* (`1053188`) on reachable living allies whose Awakening skill has remaining cooldown `== 1` (breaking ties by team slot order and falling back to normal attacks when out of range), while keeping all healing skills, Slots 2+, manual mode, and enemy/PvP defense AI unchanged.

## [2.5.55] - 2026-11-21

### Changed
- **Battle of Honor rank points (01.06)**: set victory rank points to a fixed
  100 instead of 2x (losses unchanged).
- **Guild Raid Fire Support auto-cast (07.06)**: replaced the 0-based odd-turn
  gate in `Player$$ExecuteReservedLordSkill+0x2b4` (`0x018E7060`, cave
  `0xB2ABC0..0xB2ACFC`) with live minion detection via
  `GuildSkillEffect$$GetEnemyWithoutBossMultiTargets()` (`0x01BAAFB4`). Reserved
  Fire Support (`0x20000002`) now holds whenever `Count == 0` and fires
  immediately as soon as minions spawn on the map, regardless of turn parity.
- **Alex terrain advantage (12.02, `--alex-rebalance`)**: added
  `MovingType.Thornbush` (`5`) as Alex's second advantage terrain
  (`_moveType1 = 5` alongside `_moveType0 = 1` Field) across all 7 Alex rows
  (`1245569..1245574`, `3342725`) in all 8 localized `creaturedata*.unity3d`
  bundles, matching the Thornbush tile created by *Destiny Lance*.

### Fixed
- **Guild Raid Absolute Protection persists for all hits (07.09, `--guild-raid-protection-persist`)**: moved the post-Covault installer hook to the common exit block at `0xAB32F4` (`mov w8, #1` -> cave `0xB2AE18..0xB2AFC0`, 424 B) and patched a 3-entry client table via `PATCH_IL2CPP_HELPER` with a self-healing `sysconf`/`mprotect`/icache fallback: `0x1877C60` (`bl RemoveMultiTarget` -> `bl GetMultiTarget`) plus `GuildSkillEffect::OnEndTurnCamp` expiry guards at `0x1BAA2FC` and `0x1BAA318` (`nop`). Absolute Protection now protects integrally for 1 full turn across all incoming hits and expires cleanly at turn end. Now enabled in `--all` and verified in Guild Raid.
- **[KB-001](docs/KNOWN_BUGS.md) — Mythical Stones & non-hex inventory sync (08.07, `convert_hex_guard`)**: added an always-on post-Covault client guard (`0xAB3370` -> `0xB2B098` -> `UtilFunc$$ConvertHexU32+0x94` at `0x0181178C`) that returns `-1` for non-hex or `>8`-character `item_code` strings instead of throwing `FormatException`. Prevents `OnGetMyItemInfo` from aborting on corrupted starter rows (`13000K`, `13000Y`) so later items (`2040031` Mythical Stones, `200002` Green Gems) load and display properly across game restarts.
- **Alex's Hero's Mark (12.03)**: resolve the cooldown hook's trampoline
  target at runtime instead of using an unrelocated address, and read the
  character data container from its verified field. The level-10 cooldown
  description uses the standard equipment wording. A device test confirmed
  first-turn availability and battle startup. The set uses Lily's team-wide
  +20% Final Skill Power pattern (`type 68`, `_effectTarget=2`,
  `_precondition=255`) alongside the +10% Attack effect.
- **Alex's Hero's Mark inspection**: validate the set effect types, targets,
  conditions and values in the inspection report.

## [2.5.54] - 2026-11-20

### Added
- **Guild Raid Absolute Protection persists for all hits (07.09, experimental)**: the shield now reduces every hit on protected allies until its native turn expiry instead of only the first hit per ally. The runtime client patch is fully implemented and statically tested, but is currently **blocked by the AppSealing anti-tamper watchdog** which kills the game process after detecting the modified code page. The feature is selectable via `--guild-raid-protection-persist` but not included in `--all`. Future development options are documented in `output/guild-skill-research-2026-11-20.md`.
- **Alex's Hero's Mark — "The Unbroken Lance" (12.03, `--alex-heros-mark`)**: gives Alex a Hero's Mark in his Soul Gear tab with the Thanatos artwork. Destiny Lance gains +25% damage per mark level (cumulative, +250% at Lv10) and becomes first-turn castable at Lv10. The mark's set effects grant all allies +20% damage and +10% Attack while at least one ally is alive. The icon is added as a new archive member cloned from Thanatos's mark. The client installer hooks the covault exit-path branch at `0xAB3304`, so the mark ships in the same build as the Battle Arena team-save hook at `0xAB337C`.

### Changed
- **Alex Skill 1 (Piercing Lance, 12.02)**: cast range and area-of-effect pattern now match Skill 2 (Valiant Charge) — the 5-tile piercing pattern `(5, 13, 5, 19)` replaces the Phantom-derived `(3, 13, 3, 19)`.
- **Alex Skill 2 (Valiant Charge, 12.02)**: the stat reduction changes from Attack to **Defense** — a new collision-free effect row `0x10018107` of the verified native type `DRDownRate` (132) replaces the retired `0x10018101` (`APDownRate` 59), preserving the -10%→-30% level profile across all 8 localized bundles.

## [2.5.53] - 2026-11-20

### Added
- **Surprise Transcendence Package 2 (02.10)**: Offer 75103 costs 500 diamonds and delivers ten Ultimate Equipment Transcendence Tickets and ten Universal Transcendence Tickets. Other promotions keep the stock package.

### Fixed
- **Hero-gene Subjugation rewards (08.03)**: Disable the Coocoo Box bonus branch in stages that drop hero genes. Regular drops, gene rewards, and bonuses in stages without genes retain their existing rules.

### Known Issues
- **[KB-001](docs/KNOWN_BUGS.md) — Mythical Stone display resets after restart (02.07)**: purchases from the Special Product offer are charged, delivered, persisted by the server, and usable in the same session, but the inventory and costume enchant screens show zero after restarting the game. No stones are lost. Workaround: spend the stones in the session in which they are bought.

## [2.5.52] - 2026-11-20

### Fixed
- **Percent-only equipment options (03.05)**: Exclude scaled flat options such as +267 Counter Damage and +67 Defense. Combining this filter with 03.02 still gives maximum-quality rolls for the eligible percentage options.

## [2.5.51] - 2026-11-20

### Fixed
- **Equipment option potions**: The release enables both percentage-only rolls and maximum-quality ("always pink") rolls. Existing locked options retain their values.

### Changed
- **Alex Skill 3 (`--alex-rebalance`)**: Giga-break now uses the cast range of Jakyak's *Do not Chase me* and retains Alex's existing area of effect.

### Added
- **Unknown Paradise full ship repair (06.10)**: Restore the ship to full HP on the first eligible timed repair tick, Instant Repair, or revive.
- **Cipher key extractor ([tools/extract_env_keys.py](tools/extract_env_keys.py))**: one-command setup for the `.env` cipher variables. The secrets live inside the game's own asset pack: a 484-byte Unity `TextAsset` (`DefineResources/Assembly`, inside `assets/bin/Data/datapack.unity3d`) whose blob embeds its own single-DES key and IV, so no secret values ship with the repository. Validated against the reference APK (`fwt_0.682_offline_v1574.apk`, 966 MB): the blob is recovered with UnityPy, decrypts to 15 secret strings and maps to the 10 cipher variables (`FWT_CACHE_CRYPT_*`, `FWT_DATATABLE_CRYPT_*` including the `_REVERSED` forms, `FWT_NETWORK_CRYPT_*`, `FWT_ID_KEY_*`) following the documented `.env` conventions. Prints key lengths only, never the values. Adds unit tests (synthetic blob round-trip, `.env` merge) and an integration test gated on the reference APK; the README quick start documents the step.
- **GitHub Authorial Governance Workflows**: added `.github/workflows/pr-policy.yml`, `.github/workflows/pr-policy-comment.yml`, and `.github/workflows/issue-triage.yml`, updated issue/PR templates and `CONTRIBUTING.md` to enforce the issue-first `needs-triage` -> `approved` contribution workflow, and added fork-safety tests in `tests/test_github_workflows.py`.

### Docs
- Translated the awakening guide to English and renamed it to [docs/HERO_AWAKENING_GUIDE.md](docs/HERO_AWAKENING_GUIDE.md) (replacing the former non-English draft); removed dead internal-only references from the guide, the feature catalog and the patch specification.
- Updated [README.md](README.md) and `docs/*.md` to match the `2.5.50` codebase (including current `--all` counts, `04.05` rune upgrade status, shipped `12.01`/`12.02` hero modifications, CI OS matrix, code-cave allocations, and `[assets]` extra) and converted remaining non-English identifiers/output strings in `tools/patch_audit.py` and `tests/test_no_win_box.py` to English.

## [2.5.50] - 2026-11-18

### Fixed
- **Alex Awake (`--alex-rebalance`, `0x100185`)**: Fixed the Boss swap targeting/ordering regression and reduced the post-swap Thornbush terrain transformation to a 1-cell radius centered on the Boss's destination tile (`Hook 5b` / `0x10018501`).
- **Code Review Remediations**: Resolved static analysis, path-handling, APK validation, ELF segment bounds/translation, and resource-safety findings across `core/`, `gui/`, `tools/`, and `tests/`.

### Changed
- Translated remaining non-English helper scripts, comments, CLI messages, and test internals across `tools/` and `tests/` to English, and normalized documentation IP placeholders away from private LAN addresses.

## [2.5.49] - 2026-11-18

### Added
- **Alex Skill, Passive & Awake Rebalance (`--alex-rebalance`, feature `12.02`, included in `--all`)**:
  - **Skill 1 (`1048961`)**: Updated geometry to match Phantom's Skill 1 `(3, 13, 3, 19)` and added Ian's Skill 1 co-op damage bonus (`23531665`, `+1%..+10%` at Lv 1–10).
  - **Skill 2 (`1048962`)**: Updated geometry to match Sehee's Skill 2 `(5, 13, 5, 19)`, replaced fixed flat Atk reduction with a percentage Atk reduction scaling from `-10%` to `-30%` at Lv 1–10, and added co-op Final Skill Power scaling from `+10%` to `+25%` at Lv 1–10.
  - **Skill 3 (`1048964`)**: Updated geometry to match Lance's Skill 2 `(2, 0, 3, 8)` and added co-op Final Skill Power scaling from `+10%` to `+25%` at Lv 1–10.
  - **Passive (*Knighthood*, `1048963`)**: Preserved the native `+10%` damage bonus against debuffed targets (`0x10018105` on the passive itself instead of duplicating it across active skills) and replaced incoming crit damage reduction (`26742786`) with `+20%` co-op attack damage (`0x10018103`) and `-5%..-25%` incoming hit damage reduction while at least 2 allies remain alive (`0x10018104`).
  - **Awakening (*Destiny Lance*, `0x100185`, when combined with `--alex-awakening` / `12.01`)**: Added a permanent 1-cell Thornbush terrain transformation centered on the Boss's post-swap destination cell (`MovingType.Thornbush = 5`, `_turnStart = 0`, `_turnEnd = 99`) via `Hook 5b` (`GameStage$$ChangeTileType` on `target._orgPositionTile`), keeping single-target unconditional Boss swap (`0x10018501`, `21172225`, `_skillEffectRange = 0`) and updated localization across all 8 languages.
  - Added [`core/alex_rebalance.py`](core/alex_rebalance.py), inspector verification (`inspect_alex_rebalance_assets`), CLI/GUI parity (`--alex-rebalance`, `var_alex_rebalance`), and unit tests in [`tests/test_alex_rebalance.py`](tests/test_alex_rebalance.py).
  - Documented the complete client/server rebalancing methodology and Alex benchmark in [`docs/SKILL_REBALANCE_GUIDE.md`](docs/SKILL_REBALANCE_GUIDE.md) and promoted [`tools/lab_alex_skill_rebalance.py`](tools/lab_alex_skill_rebalance.py) to a thin CLI wrapper around `core.alex_rebalance`.

## [2.5.48] - 2026-11-18

### Changed

- Updated Feature 07.07 (`--guild-raid-skills-max`): **Absolute Protection** (`536870915` across all 8 `guildskillinfo*.unity3d` client bundles) now also sets `_effect03Id = 1048581, _effect03Target = 1`, restoring **100% max MP** to all allies alongside its 100% 1-hit DR (`1048579`) and 100% max HP heal (`1048580`).

## [2.5.47] - 2026-11-18

### Added

- Feature 07.07 (`--guild-raid-skills-max`) maxes the remaining three Guild Raid skills in `guildskilldata.unity3d`: Guild Shelling (`1048577` -> 1,000,000 flat boss damage), Absolute Protection (`1048579` -> 100% 1-hit DR clamped at `1.0`, `1048580` -> 100% maxHP heal), and Combat Support (`1048580` -> 100% maxHP heal, `1048581` -> 100% maxMP restore shared across Shelling/Fire Support/Combat Support, `1048582` -> up to 20 removable debuffs dispelled).
- Feature 07.08 (`--guild-raid-boss-no-counter`) sets `_car = 0.0` (0% counterattack rate, down from `300` / 3% inherited from `CreatureData._baseCar`) across all 70 Guild Raid boss rows (`400-01`..`400-07` host and spawn levels 1..9) in `monsterdata.unity3d`.

### Changed

- Upgraded Feature 05.05 (`--single-gem-fang`): spending one Dragon Fang (`0x7F5148`) on any locked equipment gem slot now hooks `GemStateAccess::mutate_equipment_hole` (`0x8ADE80` -> `0xB2AD10`) to unlock all three gem slots (`hole_pos` `1`, `2`, `3`) at once while preserving any already-open hole and its socketed gem (`gem_code_attr`), keeping the `0x1DCACEC` client bag check bypass.

### Fixed

- Feature 08.06 (`hero_exp_cap`, always-on built-in fix): hooks all three battle/expedition EXP addition sites (`0x80963C` stage, `0x81831C` Tower of Dawn, `0x945E30` expedition) to cave `0xB2AD70` (`creature_max_total_exp_for_level_json` `0xA245DC`), and forces `70` at `0x902008` in `creature_level_max_value_json` when `"level_max"` < `70`, preventing Lv71+ EXP overflow and unlocking Limit Break (`70 -> 72`) for already-overflowed un-transcended 6★ heroes.
- Unknown Paradise Mobile Repair Shop (`WORLDBOSS_RESULT_EVENT` event `10002` at `0x75F6C0`): stopped overwriting `0x75F6C0` (`row_type == 2`) with a type-3 reward row in `apply_mode_drops_x10` (and restores older patched binaries back to stock), keeping `worldboss_travel_repair_offer` and `Instant Repair` working after World Boss battles while preserving daily `500 + 500` Kraken Scales via `0x8E69F4` -> `0xB2AB00`.

## [2.5.46] - 2026-11-18

### Added

- Feature 07.06 (`--guild-raid-fire-support`) updates Guild Raid Fire Support (`536870914`): sets effect `1048578` in `guildskilldata.unity3d` to `_value01=1.0, _value01Factor=0.0, _value02=0.0, _value02Factor=0.0` (100% maxHP minion damage ignoring DR across all turns) and installs a runtime IL2CPP hook at `Player$$ExecuteReservedLordSkill+0x2b4` (`0x018E7060`) via `0xAB335C` -> `0xB2ABC0` so active/reserved Fire Support with full energy holds across even UI turns and auto-fires at the start of odd UI turns (`1, 3, 5...`), leaving all other guild skills on normal immediate timing. Validated live on emulator.

### Changed

- Unknown Paradise (World Boss, part of `--mode-drops-x10` / `01.06`): daily attack rewards are fixed at 500 + 500 Kraken Scales (`0x8E69F4` -> `0xB2AB00`), and weekly/final rank & grade rewards (`0x75EB90`, 22 rows, plus matching `worldbossreward*.unity3d` client datatables) are multiplied by 10x.

### Documentation

- Add a Project Scope statement (offline game preservation of a discontinued title, personal single-player use) and reverse-engineering output hygiene rules to internal contributor guidelines: verbose disassembly and hex output is kept out of summaries, plus a dated-handoff recovery protocol for provider-side content-filter blocks.

## [2.5.45] - 2026-11-16

### Added

- Feature 12.01 (`--alex-awakening`) adds Alex's original 5★→6★ Awakening and Destiny Lance in the new **Original hero modifications** section: updates the client evolution and 26 localized/shared skill tables, embedded server evolution and skill rules, and reference-verified client targeting/swap hooks (Giga-break jump, boss-only manual selection, Auto boss targeting, and no-boss availability). Validated visually on device in Guild Raid (Auto and manual); release builds suppress DEV skill telemetry.

### Documentation

- Document the Alex Awakening and Destiny Lance architecture, code-cave reservations, verification evidence, and the Original hero modifications section in [HERO_AWAKENING_GUIDE.md](docs/HERO_AWAKENING_GUIDE.md), [PATCH_SPEC.md](docs/PATCH_SPEC.md), and [CODE_CAVES.md](docs/CODE_CAVES.md).

## [2.5.44] - 2026-11-15

### Added

- Feature 02.09 adds unlimited Evan and Alex gene offers for 5 event coins and 1 Honor medal, respectively, and increases the remaining Honor Shop Diamond bundle from 60 to 100. Device validation is pending.

## [2.5.43] - 2026-11-15

### Changed

- Feature 04.04 now guarantees the top-quality row instead of only biasing the draw: the rune option table (`0x6ED510`) is rewritten so each pool's highest-`_quality` rows carry the whole pool weight and every other row drops to zero. Rune rolls land on the maximum value every time, and combined with 04.03 they never land on a fixed-value attribute.

## [2.5.42] - 2026-11-15

### Fixed

- Feature 03.05 now also rewrites the option picker's zero-weight fallback (`0x9A2AAC`): a pool whose rows are all flat returns no option instead of falling back to its best-quality flat row, so the flat attributes stop reappearing after their weights are zeroed.
- Feature 04.03 now zeroes the flat `_weight` rows in the client `runeoption.unity3d` table too, matching the server-side `kFwtRuneOptionRows` filter.

## [2.5.41] - 2026-11-15

### Added

- Feature 03.11 lets one appropriate hammer complete the current equipment transcendence tier to +15, +20 or +26; the confirmation and stat preview reflect the target.

## [2.5.40] - 2026-11-15

### Added

- Feature 02.08 changes Lucky Costume Special Boxes 3 and 4 to give one copy of every eligible costume the player already owns, with up to 10 purchases per package per day and batch collection from the shop mailbox.
- Feature 02.07 adds Mythical Stone to the Event Shop for 50 event coins, with a daily limit of 100, and sets the remaining Balance Jade offer to 20 purchases per day.

### Fixed

- Signature inspection now resolves relative APK paths before invoking apksigner on Windows network workspaces.

## [2.5.39rc3] - 2026-11-14

Test build that adds the guaranteed, discounted +12..+15 rune upgrades to the
rc2 feature set.

### Added
- 04.05: rune upgrades +12→+13, +13→+14 and +14→+15 always succeed and
  charge a tenth of the gold, and the guaranteed one-step +12 price now
  shows and charges 95,060 instead of 950,600 (client price hook).

## [2.5.39rc2] - 2026-11-14

Test build with the max-quality option rolls (03.02 reworked) and the flat
hero limit-break price (06.09). Mercenary gem bonuses, rune-upgrade discounts
and the separate translation build remain in progress.

### Added

- Feature 06.09 `limit_break_cost_fixed`: every hero limit break costs a flat
  1,000,000 gold and 100 Balance Jade, in the server table and in the client
  `limitbreakcost.unity3d`. It ships in `--all` and is mutually exclusive with
  the 90% discount (06.06), which now defaults to off.

### Changed

- Feature 03.02 now biases the option-roll table itself: each pool keeps only its
  top-quality rows, so potions, granted gear and re-rolls all produce the maximum
  value for the attribute and the equipment grade. The old mastery-bias words are
  no longer written because that path bypasses locked attributes.

## [2.5.39rc1] - 2026-11-14

This test build includes the guild loading fix. Equipment pink-roll bias,
mercenary gem bonuses, rune-upgrade discounts and the separate translation
build remain in progress.

### Changed

- Feature 04.03 also excludes fixed-value rune attributes while its quality
  factor is enabled; the reference table and inspector cover all 3,808 rows.

### Fixed

- Feature 07.03 preserves JSON `null` when the configured mercenary has no
  costume, avoiding an infinite battle loading screen. Missing or invalid
  weekday heroes fall back to the selected guild mercenary. Validated with the
  supplied save in practice mode and with an isolated missing-weekday scenario.
- Feature 02.06 discounts nine additional category-6 server coin prices and
  adjusts the separately assembled 20,000-coin item. The emulator's assembled
  response was verified; purchase debit remains untested.

## [2.5.38] - 2026-11-14

### Changed

- Organize GUI patch options into numbered thematic groups and add a matching
  [feature catalog](docs/FEATURE_CATALOG.md) with stable IDs, CLI flags and option fields.
- Make the configuration column scrollable so development, device and build
  controls remain reachable at the window's minimum size.

## [2.5.37] - 2026-11-14

### Fixed

- Reject unusable save backups and report timed-out installations as unknown.
- Refuse builds with missing required resource archives; inspect every supported
  localized shop table and the client +10 upgrade table along with server patches.
- Verify APK signatures with `apksigner` and compare requested LAN endpoints and
  rune quality values. Release packaging and registration verify APK contents
  and signed build identity, including after a file is renamed.
- Resolve native file locations from the input ELF's `PT_LOAD` segments, including
  development helpers; fail closed for malformed or unsupported mappings.
- Make the resource-repack unit test independent of an apktool download.

- **Friend/Ancient Coin shop purchase crash.** The event-shop lifetime-counter
  hook returned through the previous function's epilogue instead of the
  `shop_buy_count_for_code` epilogue (`0x880A1C`), corrupting the stack during
  `all_daily_counts_for_client_json`; buying from those shops killed the
  process. The cave now returns through the correct epilogue.
- **Daily Event Shop Limits now cover the event-period rows that stayed
  blocked after 24 hours.** Every `limit_type=4` row is now converted to daily
  (1,423 rows total), and the lifetime `shop_buy_counts` lookup is bypassed for
  event-shop codes (`699xx`/`703xx`).

## [2.5.36] - 2026-11-14

### Added

- **One Modification Stone per equipment option change
  (`--equipment-single-mod-stone`).** The stock formula charges 1 stone with
  0-1 locked lines, 2 with two locks and 4 with three locks. The embedded
  server helper now returns 1 for every lock count, and a post-covault client
  hook rewrites the lock-count argument in `EquipmentOptionChangeGUI`, so the
  cost label and the client inventory check both accept one stone.
- **Percentage-only equipment option rolls
  (`--equipment-percent-options`).** Every flat `randoptiontable` row
  (`_valueType=1`, e.g. +100 Crit, +50 HP) has its six roll weights zeroed;
  the percentage rows (`_valueType=2/4`, e.g. +10% Crit Rate, +2% HP) keep
  their weights. The embedded server table `fwt_randoption_rows`
  (`0x621E60`, 1856 rows x 40 bytes) gets the same treatment for the flat
  option groups (296 weights), so the server cannot draw a flat row either.
  A fresh install extracts the patched client table; an existing install
  keeps the previously extracted
  `/sdcard/Android/data/com.nexon.fwar/files/Resources/datatable/randoptiontable.unity3d`
  until the app data is cleared or that file is replaced.
- **+10 equipment upgrade always succeeds
  (`--equipment-upgrade-10-guarantee`).** The embedded server roll reads the
  fail-probability table at `0x6BC118`; the +9 entry (`0x6BC160`, 595082) is
  set to 0 so the deterministic roll returns success before hashing. The
  client `equipsuccessprobability` row for `_baseEquipEnchant=9` also gets
  100000 on all six grade columns. +0..+8 and +10 -> +11 keep their stock
  probabilities; +21..+26 stay in `--upgrade-no-fail-above-20`.
- **Validated on device (2026-11-13):** one stone shown and charged with two
  locked lines (server response kept the locked lines and charged exactly one);
  a re-roll produced four percentage attributes; ten +9 items reached +10 with
  ten direct server requests, while three +10 -> +11 requests still failed.

## [2.5.35] - 2026-11-13

### Changed

- **Feature catalogue cleanup.** The demoted features were removed from the engine, CLI, GUI,
  inspector and distribution report: recycling by tickets, Select All 4★/5★, equipment option
  mastery factor, both 50% Limit Break profiles, the 3-hour Mana Stone Compactor, the 3-hour
  Energy Flask and Stamina Cashback. The 90% Limit Break profile is the only Limit Break
  option left.
- **Gold Cylinder and Mana Stone Compactor are now x10 multipliers.** The Gold Cylinder hook
  computes `level*100000 + 100000` (was `level*10000 + 10000`); the Mana Stone Compactor scales
  both reward bases from `level*20 + 60` to `level*200 + 600`.
- **Phantom win boxes are a built-in bug fix.** `battle_has_mapped_coocoo_box` is forced to
  report `is_win_box: false` in every build; there is no `--no-win-box` flag anymore. The
  embedded server never inserts a box item, so the guard only hid phantom result rows.
- **Event shop client tables match the server rules.** `shopdata*.unity3d` now sets the gene
  rows to `limit_type=255 / purchase_count=255`, converts event `limit_type=3/4` rows to daily
  (`1`), and discounts `_coinPrice` in campaign (category 6) and event (category 11) rows.
  `shopcontentsdata*.unity3d` discounts `_purchaseNum` and converts the same limit types. The
  patcher verifies each table's sentinel before writing, so a second pass is a no-op.

### Fixed

- **Unlimited Event Shop Genes no longer locks after the first purchase batch.** Both the
  embedded server catalog and every localized client `shopdata` row are unlocked; the server
  keeps `limit_type=255` and the client no longer carries the old type-1/3 row that required a
  restart.
- **Campaign shop discounts reach every campaign counter.** Friend-point rows, Ancient Coin
  and Guild Raid `_coinPrice` rows (category 6) and the event coin rows (category 11) are
  discounted by 90%; the previous pass only covered friend prices and category 11.
- **Daily Event Shop Limits are applied by the release line.** `--all` enables
  `--event-limits-daily`; the feature was missing from the eight-flag release list used by
  2.5.30–2.5.34.
- **6★ recycling no longer biases the pieces.** After the per-set split the cave distributes
  each set's weight across every selected piece (`divmod` per code, remainder spread over the
  rows), so all codes of a selected set have the same drop weight instead of the first pieces
  absorbing the remainder.
- **One Dragon Fang per slot also relaxes the client inventory gate.**
  `EquipmentGemsGUI.OnDragonFangButtonPressed` compared the slot index with the owned fang
  count (slot 2 required two fangs, slot 3 required three). A post-covault hook rewrites that
  branch (`0x1DCACEC b.le` -> `b`) at startup; the server still charges one fang, so the client
  no longer demands extra copies in the bag.

### Investigated

- **Phantom win box origin.** The stock offline responder already contained
  `battle_has_mapped_coocoo_box`; no patch introduced the function. The phantom rows came from
  the payload advertising a box while `coocoobox_reward` stayed `null` and the reward list
  empty. The fix is kept as an unconditional bug fix rather than a user-facing option.

## [2.5.34] - 2026-11-12

### Fixed

- **The whole `--all` feature set is back in the build.** Releases 2.5.30 through 2.5.33 were
  built from an explicit list of eight flags instead of `--all`, which silently dropped every
  feature the umbrella enables — recycling stopped granting 6★ equipment (reported from play),
  and with it went single black hammer, single dragon fang, 10x campaign gold/XP, gene drop
  priority, no equipment drops, event shop discount, unlimited event genes, daily event limits,
  3h laboratory, energy flask x10, 10x campaign event coins, 64-bit guild raid scores, gem
  mining x10, devil soul x10, mode drops x10, guild raid rewards x10, the arena fixes and the
  option/rune quality rows. `--all` sets 41 fields; the release line is now `--all` plus the
  flags it does not cover (`--no-win-box`) and the two numeric factors.

## [2.5.33] - 2026-11-12

### Fixed

- **The raid mercenary is the hero configured for today (`--guild-raid-mercenary`).** The game
  keeps one hero per weekday in `guild_hired_soldier_info` (`mon_crs_idx` … `sun_crs_idx`) and
  writes that map when the mercenary is set; `hired_soldier_idx` does not move, so changing the
  mercenary of the day left the previous hero on the field — reported after swapping today's
  mercenary and still getting the old one. The cave now reads the weekday map first: the weekday
  comes from the server clock, `((server_now_epoch(state) / 86400) + 4) % 7` (1970-01-01 was a
  Thursday, so 0 is Sunday), the matching `<weekday>_crs_idx` is read with
  `raw_object_field(state, "guild_hired_soldier_info")`, and `hired_soldier_idx` is kept as the
  fallback for saves with no weekday entry. Everything else — equipment, costume, runes, soul
  gears — still comes from the live ownership lists, so no registration step is needed.

### Note

- The mercenary the game itself hires is a snapshot of the deck registered when the mercenary was
  configured; on this save that snapshot is from 31/10 and nine of its fifteen items are by now
  equipped on other heroes. The patch ignores it on purpose.

## [2.5.32] - 2026-11-12

### Added

- **The guild raid hires your own mercenary, with everything he is wearing
  (`--guild-raid-mercenary`).** The embedded server answered the hire with a mirror row
  shipped inside the APK (level 120, code `00120646`), so the raid always showed a
  stranger. The projection is now built from the player's save: `hired_soldier_idx` gives
  the id, and every ownership list (`creatures`, `costumes`, `equipments`, `runes`,
  `soulgears`) is filtered by `crs_idx`, filling all seven
  `GuildBattleHiredProjection` slots — `hired_info`, `hired_costume`, `hired_equips`,
  `hired_runes`, `hired_soulgears` plus the `all_costumes` / `all_soulgears` lookups the
  client resolves the references against. The substitution is unconditional: in the raid a
  mercenary that already fought a stage cannot be picked again, so any name on the member
  list delivers the player's own unit. The branch at `0x930100` jumps into a cave hosted in
  `itanium_demangle::DtorName::printLeft` (`0xB34860`), generated from AArch64 assembly by
  `tools/gen_merc_cave.py`.

### Fixed

- **A cave could build the whole projection and still be discarded.** The stock function
  marks the projection valid two instructions before its epilogue (`0x9302BC mov w8,#1 ;
  strb w8,[x19]`); jumping straight to the bare epilogue at `0x9302C4` left `+0x00 valid`
  zero and the dispatcher answered `{"ERROR":-101,"msg":""}` with nothing in the log.

### Waiting for a device check

- `--guild-raid-mercenary` was measured, not validated: the payload carries
  `crs_idx=49 code=00130816 level=74`, 15 equipments, costume 77, 3 runes, 3 soulgears,
  88 `all_costumes` and 108 `all_soulgears`, and the raid screen still has to be seen.

## [2.5.31] - 2026-11-12

### Fixed

- Build with `--no-win-box`: the battle result payload no longer advertises a cocoo box the
  embedded server never grants, so the end-of-battle list stops showing box slots that never
  reach the inventory (reported with the stage skip ticket). Carries every patch from 2.5.30
  plus this one.

### Details from 2.5.26 – 2.5.31 Development Cycle

- **Note on lock-safe option boost (later reverted):** the experimental caller gate cave at
  `0xB39860`/`0xB39874` described below was later removed because `[x29, #-0x38]` did not hold
  the locked-option set; `equipment_option_factor` directly patches `weighted_randoption_id_json`
  (`0x9A2AF4`/`0x9A2B14`) and defaults to `0` (`off`) so locked lines stay untouched unless
  explicitly enabled.

#### Fixed (2.5.26 – 2.5.31)

- **The end-of-battle list no longer shows Cocoo Boxes that never arrive (`--no-win-box`).**
  Reported with the stage skip ticket: the result screen listed box slots and an appearance
  count, and the inventory never received anything. The payload's verdict comes from
  `battle_has_mapped_coocoo_box` (`0x8da77c`), whose single caller (`0x80f0d8`) writes
  `,"is_win_box":` followed by the literals `true` (`0x4f04e6`) or `false` (`0x4d5da7`).
  The embedded server hardcodes `coocoobox_reward: null` and `coocoobox_reward_list: []` in
  every response template and no code path inserts a box item into the inventory, so the
  `true` only fed the client's rendering. Rewriting the function prologue to
  `mov w0, wzr ; ret` answers `false` everywhere, which makes the list match the drops that
  actually land. Safe because the function has exactly one direct caller in the library.

- **`tools/dump_fn.py` read `.rodata` and `.data.rel.ro` 16 KB off.** The helper mapped
  every address with one constant delta (`file offset = vaddr - 0x4000`), which is only
  correct for `.text`; the library has four `PT_LOAD`s, so `file offset = vaddr` holds for
  `LOAD1` (`.rodata`) and the delta grows by 0x4000 per load (`.text` 0x4000,
  `.data.rel.ro` 0x8000, `.data` 0xC000). Consequences measured with the corrected map:
  the rune tables decode cleanly — `kFwtRuneRewardTypeRows` at `0x61e134` (17 rows of 16 B:
  `weightNo, weightValue, runeType, slotOnly`), `kFwtRuneRewardRows` at `0x61def0`
  (11 rows of 44 B, 11 ints) and `kFwtRuneAttrsRows` at `0x61e244` (216 rows of 28 B) —
  where the previous session concluded "the stride is not 16 bytes" and stopped. The
  annotator now resolves literals it used to blank out: `0x3dd1e6 → "gacha_weight_no"`,
  `0x5d1aab → "item_count"`, `0x22bf8c → "shop_code"`, `0x548de0 → "contents-shop-rune"`.
  `parse_segments()`/`file_offset()` are pure and covered by `tests/test_dump_fn.py`
  (synthetic ELF plus the real PT_LOAD deltas, `.bss` unmapped).

- **Locked equipment options now survive the first roll (`--equipment-lock-fix`).**
  `EquipmentStateAccess::change_option` (`0xa1832c`) rolls twice: it calls
  `refresh_equipment_options_for_code_json` (`0xa16fb8`), which re-rolls the whole set with
  no lock set and no mastery bonus and writes the result into the equipment record, and only
  then reads `lock_list` from the request and rolls again with the locks. The locked lines
  are restored from the record the first roll just overwrote, so a locked attribute came
  back with a fresh value until the same lock list was sent twice. Measured on the device
  over 50 rolls: 10 violations in 17 rolls where the lock list changed, 0 in 35 where it
  repeated. NOPing the refresh call (`0xa18354`) leaves the locked preset intact and the
  single locked roll writes the record; verified on device, including the transition roll.
  This is a stock-server bug, not a regression of the option-quality patch: it reproduces
  with none of our equipment patches applied.

- **Equipment option boost lock gate *(reverted)*:** an earlier attempt routed both call
  sites (`0x9a15ac`, `0x9a1b74`) through a 20-byte cave that tested `[x29, #-0x38]`
  (`w4 = 450 * N` only when unlocked). Because `[x29, #-0x38]` did not reliably hold the
  locked-option set, that cave gate was reverted; `apply_equipment_option_factor()` sets
  `0x9a2af4` (`w8`) and `0x9a2b14` (`w9`) directly inside `weighted_randoption_id_json`,
  which can take `:mastery-good-pick` and bypass locks (`0` / off by default).

- **Rune box: slot and type roll randomly again, quality stays fixed (`--rune-box-random-roll`).**
  The rune identity in `pick_battle_rune_code` (`0x982c1c`) comes from
  `stable_reward_roll_text` (`0x987454`), a deterministic FNV-style hash of fixed strings
  that the Korean dev added to pin the rune quality and the fourth attribute. Measured
  side effect: nine 4★ box purchases produced nine identical codes. The code itself is
  built by `snprintf("%llX")` at `0x9832e8` — it is **hexadecimal**: `0x31402` =
  slot 3, grade 1, 4★, type 2, where type 0/1/2 is attack/defense/HP. Three purchase
  rounds on the emulator pinned the two levers: rerouting the `-slot` roll (`0x982f04`)
  makes the slot vary, and the type-table loop (`0x983178) reads `x0` without any of the
  four rolls feeding it, so the type has to be seeded at the loop entry. A plain
  incremented counter is not enough — 1, 2, 3 all fall inside the first weight bucket and
  every box came out attack — so the cave now carries a 32-bit **xorshift32** over a word
  kept in the zero-filled padding between `.data` and `.bss` and leaves the mixed value in
  `w0`. `-grade`, `-quality` and `-type` stay untouched: the star never moved because each
  `kFwtRuneRewardRows` row carries its own grade weights (the box row is
  `0, 10000, 0, 0, 0`), which is the dev's deterministic design. Verified on device: five
  purchases produced three distinct slots and three distinct types. The 68-byte cave is
  hosted by `itanium_demangle::DtorName::printLeft` (`0xb3981c`) — the first host tried,
  `__stdinbuf<wchar_t>::imbue`, is reached by the locale setup and crashed the game at
  boot. `--inspect-so` reports `1/1 slot roll rerouted, type loop seeded: True,
  grade/quality still deterministic: 3/3`.

#### Added (2.5.26 – 2.5.31)

- **Equipment options: scale the Lord-mastery quality bias (`--equipment-option-factor N`).**
  `weighted_randoption_id_json` (`0x9a2790`) turns the mastery bonus it receives into a
  probability in 1/10000 units — `q = min(10000, (total*bonus + remaining - 1) / remaining)`
  at `0x9a2b28`, and the good row is granted when `q > hash % 10000` (`0x9a2c78`). Callers
  pass `mastery_level * 30` with the mastery clamped to 15, so the ceiling the game itself
  allows is **450 (~4.5% per roll)**, which is why the potion still rolled average lines even
  after the mastery fix. Both reads of that argument (`0x9a2af4` → `w8`, `0x9a2b14` → `w9`)
  are replaced with a single `movz`, so every path that reaches the picker — potion, granted
  gear, re-rolls — uses `450 * N`, capped at the game's own 10000 (100%). Default in the GUI
  and under `--all` is `N = 10` → 4500 (~45%). Verified with `--inspect-so` on the patched
  library: `Active (w8=4500, w9=4500)`; 19 bytes differ from the release library, in three
  regions.
- **4★ random rune box: roll any of the three rune types (`--rune-box-random-type`).**
  `pick_battle_rune_code` (`0x982c1c`) indexes `kFwtRuneRewardRows` (`0x61def0`, 11 rows of
  44 B) with the shop row's `gacha_weight_no` and filters `kFwtRuneRewardTypeRows`
  (`0x61e134`, 17 rows of 16 B) by that row's `typeWeight`. Every "4-Star Random Rune Box"
  entry (item_code `1131`/`1132`, shop_code `470008`) carries `gacha_weight_no = 9`, and
  group 9 in the type table holds a single row with `runeType 8` — which the picker rejects
  (`cmp w19, #2; b.hi`), so the box could never roll one of the three real types. Rows 11–13
  of that table (groups 10–12, all unreachable for the same reason) are rewritten into a
  three-row **group 9** with equal weights for types 0, 1 and 2 — the exact shape group 0
  uses for a fair roll. `--inspect-so` reports `Active (3/3 rows on group 9)`.
- **`tools/patch_so_device.py`: iterate on the embedded server without rebuilding the APK.**
  A patched APK is ~1 GB and does not install reliably over Wi-Fi, but a dev build that
  only touches `lib/arm64-v8a/libfwt_local_server.so` is a 13 MB file. `build` writes that
  `.so` from the reference APK (instrumentation only by default, no gameplay patches),
  `apply` swaps it into the app's private `lib/arm64` directory with root and keeps a copy
  of the installed library at `/data/local/tmp/libfwt_local_server.so.original`, `revert`
  puts it back and `status` prints sha256/pid/recent `FWTR-DEV` lines. The save under
  `/sdcard/Android/data/com.nexon.fwar` is never touched.
  **Measured with it: the dispatch-log cave cannot run on the MuMu emulator.** With the dev
  library installed the app died right after `offline convenience patches ready`; the
  houdini (ARM→x86) backtrace puts our cave in the frames —
  `#04 libfwt_local_server.so 0xb29f6c → #03 liblog.so __android_log_print+184 →
  #02 libc.so vsnprintf+192` — a SIGSEGV with no tombstone written. The same cave logged
  69 requests on a physical arm64 device, so this is the translator, not the cave: on MuMu
  install a full dev APK or expect the crash. Reverting the library restores the emulator
  (verified: pid alive, 14 `FwtLocalHttp` requests).
- **Response capture + log parser (phase 7).** `--dev-log-response` makes the exit cave
  log the body the dispatcher returns: `dispatch_json_impl` returns its `std::string` by
  value, so at the single `ret` (`0x7ecd68`) `x0` is a `std::string*` with the same
  libc++ layout the entry cave reads, and the line carries the same counter, so request
  and response pair by number (`FWTR-DEV-R-v2.5.26: <n> <json>`).
  `tools/dev_log_parse.py` turns any capture into JSONL plus a per-command timing
  report: it accepts `-v threadtime` and `-v time`, flags bodies cut by
  `--dev-log-limit` and reports counter gaps when logd's ring drops lines.
  First real session (physical arm64 device, Android 15): 69 requests, a 46-55 ms floor
  on nearly every command, with `GET_MY_INFO` 3.64 s, `GET_MAIL_INFO` 1.36 s and
  `GET_MY_GUILD_INFO` 1.08 s standing out.
- **Handler timing (phase 6, `--dev-timing`).** The entry cave samples `cntvct_el0`
  and every `ret` of `fwt_stub_handle_json` (`0x7e3d8c`, `0x7e3f20`, `0x7e3ffc`)
  branches to a cave at `0xb2a1bc` that logs `us = (now - start) * 1e6 / cntfrq`
  on tag `FWTR-DEV-T-v<version>` and replays the displaced `ret`. Hooking the returns
  (instead of wrapping the call in a detour) keeps the cave out of the C++ unwind
  chain, so a handler that throws cannot crash through a frame without CFI.
- **Build marker (phase 5, `--dev-marker`).** A dev build logs its identity once per
  process on its own tag (`FWTR-DEV-BUILD: FWTR-DEV v2.5.26 fp=3f9c1a04 n=39
  flags=...`), where `fp` fingerprints the build recipe (version + patch count +
  enabled instrumentation). `--dev-marker` alone installs a cave that logs nothing
  per dispatch, only the marker. `--inspect`/`--inspect-so` now report a "Dev Build
  Marker" feature, so a dev APK is distinguishable from a release without running it.
- **Hit counter in the dispatch log (phase 4, `--dev-counters`).** The dev log line
  now starts with a per-process counter (`FWTR-DEV-v2.5.26: 1234 {...}`). The
  binary has no free writable memory (`.bss` packed to the last byte, `.data`
  fully covered, `.data.rel.ro` "gaps" are relocation tables, and the unreferenced
  data objects are the game's tables reached through `adrp`+`add`), so the cave
  makes its own page writable once per process via the library's imported
  `mprotect`, gated by a magic byte — the same technique the offline APK author's
  own framework uses. `--dev-log` alone leaves page permissions untouched.
- **Dispatch log cave (phase 3, `--dev-log`).** One branch at the embedded server's JSON
  entry point (`fwt_stub_handle_json`, `0x7e3bd8`) sends execution through a 0x120-byte
  code cave carved inside `itanium_demangle::AbstractManglingParser` (`0xb29ebc`), which
  logs the payload carried in `x1` to logcat under `FWTR-DEV-v<version>` and returns into
  the real function after replaying the displaced `sub sp, sp, #0x90`. `%.*s` truncates at
  `--dev-log-limit` (default 1024; `0` logs the whole body). Every AArch64 encoder needed
  by the cave (`adrp`, `add`, `sub sp`, `stp`/`ldp`, `str`/`ldr`, `movz`) is verified by
  disassembling it with capstone, and the cave itself is executed under unicorn in
  `tests/test_dev_dispatch_log.py` — including register preservation and the branch back.
  A surgical-diff test asserts the dev build changes only the hook word and the cave.
- **Dead-code map and laboratory trap builds (phase 2).** `tools/dead_code_map.py`
  maps which code in `libfwt_local_server.so` is unreachable, combining direct-call
  decoding (capstone), `adrp`+`add` address materialization, relocations and export
  status over a reachability BFS, with per-assumption profiles (`conservative`,
  `demangler-only`, `lan-mode`, `error-paths`). `tools/lab_trap_apk.py` turns a
  candidate into an experiment: it plants `brk #0` in a chosen function and produces
  a signed, debuggable lab APK so a crash proves the code is alive. Results and the
  protocol are in `docs/CODE_CAVES.md`; the ~15 s analysis runs under the new `slow`
  pytest marker.
- **Dev build manifest patch (phase 1).** New `core/axml.py` rewrites the binary
  `AndroidManifest.xml` in place: every dev build gets
  `android:versionName="0.682-dev"` (the string is appended to the manifest string
  pool, keeping all chunks 4-byte aligned) and `--dev-debuggable` flips
  `android:debuggable` to `true` without changing the manifest size. That makes
  `adb shell run-as com.nexon.fwar`, the `--backup`/`--restore` `run-as` fallback,
  JDWP and `log.redirect-stdio` work on a **non-rooted** phone. Validated against
  `aapt2 dump badging`/`xmltree` in `tests/test_axml.py`.
- **Development build (dev instrumentation, phase 0 of 9).** New `DevOptions`
  block behind a `--dev` master switch (`--dev-debuggable`, `--dev-log`,
  `--dev-log-limit`, `--dev-log-commands`, `--dev-counters`, `--dev-marker`,
  `--dev-timing`, `--dev-snapshots`, `--dev-endpoint`, `--lab-traps`) and a
  **Development** card in the GUI with *Telemetry* / *Tools* / *Laboratory*
  groups. Nothing is wired into the binary yet: with the master switch alone a
  dev build is byte-identical to a release build, and a requested-but-unwired
  feature is reported as a build warning. Dev builds are forced to a `*-dev.apk`
  name (CLI, GUI and `tools/create_distribution_zip.py` all refuse dev
  artifacts). See `docs/DEV_BUILD.md`.

#### Fixed (Suite Guard)

- **Stale expectation in the `--all` patch-count test.** `gold_cylinder_fix` is a
  guard patch that legitimately reports 0 sites on the reference build (the
  reference already ships the 21,600 s timer) — the dedicated test asserts 0, but
  `test_reference_all_patch_counts_and_egl_integrity` still expected
  `len(GOLD_CYLINDER_SITES)`, leaving the suite red.

## [2.5.30] - 2026-11-12

### Fixed

- **The boot text is English again.** `--english` (`english_localization`: the C# string
  table bypass, the two localization gates and the Korean UI literals in the native
  library) was left out of the 2.5.28 and 2.5.29 command lines, so the loading screen went
  back to Korean. This build carries it together with every other validated patch.

### Added

- **Hero limit break (Awake) at a tenth of the cost (`--limit-break-cost-tenth`).**
  `CREATURE_TRANSCEND` is handled from `0x82108c`: it validates the creature, reads
  `level_max`, looks the row up in `kFwtCreatureLimitBreakCosts` (`0x756cf0`, 45 rows of
  24 bytes, level caps 70..118) and both **checks and spends** the gold and the material
  count from those same cells (`0x822a48` accumulates, `0x902314` subtracts), so the price
  the player must afford and the price charged can never disagree. Every quantity and gold
  value in the stock table is a multiple of ten, which makes a tenth-off exact. The patch
  validates the table by SHA against the stock digest (so it refuses to run on top of the
  50% variants), divides both columns, and is wired through CLI, GUI, `patch_so_device`
  and the inspector. The cost table is not exposed by any endpoint, so the client keeps
  its own numbers for display.
- **Soulgear enchant always succeeds (`--soulgear-enchant-always`).**
  `SOULGEAR_UPGRADE` has no roll at all — it only charges `2020029` and gold and bumps
  `upgrade_gear`. The roll lives in the **gold-paid** `SOULGEAR_ENCHANT`, which both
  actions reach through `SoulgearGrowthStateAccess::apply` (`0x8b29e4`): there an FNV-1a
  hash over `lord:sg_idx:enchant_cnt:sg_code` is compared against the success/failure
  tables at `0x6bc0c0` / `0x6bc118` (84.75% falling to 6%) and the verdict is materialised
  by a single `cset w8, lo` at `0x8b3b4c`. Replacing that with `mov w8, #1` makes every
  paid enchant succeed. This binary has no `hero mark` opcode, so nothing else was touched.

## [2.5.29] - 2026-11-12

### Added

- Build with the four patches validated on the emulator (options potion boost and lock
  fix, rune attribute quality, rune box slot/type roll) plus the two new server-side
  features: hero limit break at a tenth of the cost and the soulgear enchant always
  succeeding. See `[Unreleased]` for the mechanics of each one.

## [2.5.28] - 2026-11-12

### Fixed

- **Locked equipment options survive the first roll**, the options potion rolls better
  lines again, and the rune box finally varies slot and type. Details of each fix are in
  the `[Unreleased]` section above; this entry marks the build that was validated on the
  device with `--equipment-option-factor 10 --equipment-lock-fix --rune-quality-factor 10
  --rune-box-random-roll`.

## [2.5.27] - 2026-11-11

**Option quality and rune quality.** Two new features, both verified at the byte
level in the generated APK and covered by `tests/test_option_quality_patches.py`
(212 tests, ruff and mypy clean, release verification passing with 41 feature
reports).

### Option-change potion: best attributes (`--option-max-attributes`)

`normalized_equipment_options_vector_json` (`0x9a08cc`) takes a quality bias in its last two
arguments: a `bool` and an `int` worth ``mastery_level * 30``. Every path that grants or
re-rolls gear passes the player's Lord mastery (skill code 20301, clamped to 15) — granting a
new item (`grant_equipment_json`), smelting (`apply_equipment_smelt_json`) and the state-access
change handler all pass `1` plus the computed bonus. The potion path
(`refresh_equipment_options_for_code_json`, `0xa16fb8`) is the only one that calls the roll with
`false` and `0`, so it never received the mastery bonus at all.

The patch restores the maximum bias at the potion site: `mov w3, #1` and `mov w4, #0x1c2`
(15 × 30).

### Rune options: maximum quality row (`--rune-option-quality`)

`rolled_rune_options_json` (`0xa2e65c`) reads the Lord mastery (skill code 20501), clamps it to
15 and indexes a 30-byte-per-row weight table at `0x719f10` with it, so the mastery level picks
how good the rolled rune attributes are. The patch replaces the mastery lookup with `mov x0,
#0xf`, keeping the existing clamp and always selecting the best row.

### Why these two and not the rest of the requested list

The Lord mastery is the hidden multiplier the user suspected: `mastery_level_in_state`
(`0xa16d24`) is called by 30 sites, including gear grants, smelts, rune rolls and rune enchant
success. The remaining requested features (hero Awake cost, soulgear/hero-mark upgrade success,
the SkyRuneSlot defence-only bug, subjugate drop list) live behind data tables or inside
`libil2cpp.so`, which is stripped; mapping them needs an IL2CPP dump, and there is no
`dotnet`/`mono` on this machine to run Il2CppDumper.

## [2.5.26] - 2026-11-11

### Changed

- **Resource archive streaming.** `assets/fwt_resources_v1.zip` is extracted
  and rewritten through temporary files, keeping the ~811 MB nested archives
  out of RAM during the build.
- **Segment-aware offsets.** Internal vaddr→file-offset mapping uses
  `seg_offset()` and the reference ELF segment table.
- **Dead code cleanup.** Removed unused patch constants, `_relocate_cave`, the
  dead labcount helpers, unused theme constants and `FilePathPicker.set_path`.
- **Gold Cylinder guard.** The inspector distinguishes pristine, legacy and
  modified timer words, so the guard can fail on a drifted build.
- Distribution builds now require ~4× the input APK in free disk space.

## [2.5.25] - 2026-11-11

### Fixed

- **Patch engine integrity.** Removed the dormant slot-matched recycling cave
  that aliased the completion cave at `0xB3337C`; added explicit per-feature
  idempotence flags in the free `0xB33414` gap, bounds-checked every raw cave
  write, and refuse to emit an ELF/DEX whose size changed during patching.
- **Second-pass idempotence.** `flask_3h`, `gem_mining_x10`,
  `gem_mining_types`, `gem_level6`, `recycle_six_star`,
  `guild_raid_reward_x10` and the single-site patches now report zero changes
  on an already patched library; `IDEMPOTENT_PATCHES` is a single declared set.
- **Honest output hashes.** `PatchResult.so_sha256`/`dex_sha256` now hash the
  patched output; the input hashes are kept as `input_so_sha256` /
  `input_dex_sha256`.
- **Segment-aware file offsets.** Every vaddr→file-offset conversion now goes
  through `seg_offset()` and the reference ELF segment map, replacing the
  hand-mixed `DELTA_TEXT`/`DELTA_RODATA` convention.
- **Resource archive streaming.** `assets/fwt_resources_v1.zip` is extracted
  and rewritten through temporary files; peak RAM no longer holds multiple
  copies of the ~811 MB nested archive.
- **Dead code cleanup.** Removed unused patch constants, `_relocate_cave`, the
  dead labcount helpers, unused theme constants and `FilePathPicker.set_path`.
- **Gold Cylinder guard.** The inspector now distinguishes pristine timers from
  legacy/modified words, so the guard can actually fail on a drifted build.
- **Recycling set bias removed.** The native `_weightValue` column made four
  6★ sets up to ~31x more likely than the rest. The server table and the
  client `equipreward.unity3d` now split each alchemy group's original total
  weight equally across the sets of its slot (difference ≤ 1 unit), so all
  obtainable 6★ sets have the same chance.
- **Embedded catalog safety.** Event Shop gene/limit replacements now assert
  the match length before writing, and campaign/event discounts use an explicit
  patch flag instead of treating any JSON whitespace as "already discounted".
- **Mode drops no longer rely on data heuristics.** The Dimension hook is the
  authoritative marker, so a second pass cannot skip or double-multiply the
  Nephthys, Lost Island and Sky Library tables.
- **World Boss settlement cave** now executes the original `cmp x2, #1`
  before multiplying, preserving the conditional branch flags.
- **Inspector fail-open checks.** Event discount, daily limits, gene priority,
  crystal skill assets and the DEX backup prompt now require positive
  evidence; duplicate display name for the two Battle Arena fixes removed.
- **Sacred Lands** is now included in the resource-patch gate, so enabling it
  alone actually patches `setitemtable`/`equipselectlist`.
- **Save restore safety.** Restores validate the save schema, create an
  on-device timestamped backup, use a randomized `/data/local/tmp` name and
  verify the copy with `cmp` before reporting success.
- **Lab datatable push safety.** The tool aborts when the device backup fails
  or is empty, never overwrites an existing `.orig`, validates `--cooltime`,
  writes the output atomically and verifies the re-encryption round-trip.
- **APK replacement safety.** `apksigner verify` runs before the output is
  replaced, and the previous good build is kept as `.prev`.
- **CLI correctness.** Mutually exclusive mode/summon/recycling/limit-break/
  stamina groups, `--limit-break-gold-half` is honored under `--all`,
  `--recycle-tickets` overrides the 6★ default, `FWT_SKIP_VERIFY=1` no longer
  skips `--install`, and a build with no feature selected is rejected.
- **ADB safety.** Device ids are validated against `adb devices`, multiple
  ready devices require `--device`, `package_state()` distinguishes
  `unknown` from `not installed`, uninstall happens only after a verified
  build, and a slow install timeout is re-checked with `pm path`.
- **DEX MUTF-8.** String decoding accepts `C0 80` NULs and CESU-8 surrogate
  pairs instead of rejecting valid DEX files.
- **GUI safety.** Closing the window during a build asks for confirmation and
  waits for the current tool; backup/restore/uninstall share a busy guard; the
  log pump survives per-line errors and caps work per tick; duplicate Battle
  Arena labels removed.
- **Distribution ZIP safety.** Rejects secrets/artifacts by extension, uses
  relative path components for exclusions, skips itself, writes atomically,
  and fails when a requested APK is missing.
- **Dependency/docs drift.** `core.version.versioned_output_path` no longer
  treats `2.5.250` as versioned; README, changelog ordering/dates and the
  release date now match `2.5.25`.

### Changed

- CI now auto-marks APK-dependent tests, runs a Windows matrix, measures
  coverage, and installs the analysis/assets extras needed by the tests.
- `requirements.txt` pins the AVX2-free `duckdb==1.5.6`; `dev` includes the
  optional asset/ELF dependencies.
- Ruff/mypy settings tightened (strict markers, `W`/`C4`/`SIM`/`PT`, and
  mypy `check_untyped_defs`/`warn_unreachable`).

## [2.5.24] - 2026-11-10

### Fixed

- **Guild Raid self-mercenary via runtime override (no version bump).** The
  hire list is left untouched (the player is not injected into
  `guild_members`; the guild state stays intact). Instead the server's
  `guild_battle_hired_projection` hook (`0x930100`) now always builds the
  projection from the player's own daily mercenary
  (`infinity_local_hired_soldier_json` + `hired_info_with_transport_identity`
  with the player's lord), ignoring the selected guild member. The client keeps
  the list filter `nop` (`0x1EE5220`). Effect: after choosing any member in the
  hire screen, the battle fields the player's own configured mercenary.

## [2.5.23] - 2026-11-10

### Added

- **Guild Raid self-mercenary client filter removed.** `InventoryCreatureSmall_GuildRaidMercenary.UpdateListMember` compares each guild member's lord with `LordData.get_lordID` and branches to the skip path (`0x1EE5220`: `b.eq 0x1EE531C`), so the player never appeared in the hire list. A post-covault cave (hook `0xAB3380`, cave `0xB336D8`, base from `0xBE3798`) now NOPs that branch, letting the player's own mercenary be listed. Combined with the existing server-side self projection cave (`0xB3367C`) and the manually added membership, the self-mercenary flow is complete.

## [2.5.22] - 2026-11-10

### Fixed

- **Battle Arena save, second gate.** After the defence-count fix the handler
  still returned `-101`: it runs `exact_json_object_field_set` against an
  auth-only schema (`CMD`, `packet_no`, `lord_idx`, `access_code`) while the
  real arena request also carries `attack_teams`, `def_arena_force` and
  `defence_teams`, so the schema check failed before the teams were parsed. The
  failure branch at `0x841AC8` (`tbz w0,#0,#0x841EBC`) is now a `nop`, letting
  the handler parse and store the sent teams.

## [2.5.21] - 2026-11-10

### Fixed

- **Battle Arena team save now succeeds.** With the 2.5.19 client hook the game
  sends `ARENA_SET_ATTACK_TEAM` (eight attack members, four defence leaders),
  but the offline server rejected it with `ERROR_NOT_ENOUGH_JEWELRY` (-101): the
  handler required **eight** values for `defence_teams` in the size check
  (`cmp x8, #0x40` at `0x841BA0`) and in `valid_owned_team_json` (`w2=8` at
  `0x8425A0`). Both sites now expect four (`#0x20` / `w2=4`), matching the
  client payload, so the parsed teams reach the existing store path
  (`arena_attack_teams` / `arena_defence_teams`). Validated on the emulator:
  `ARENA_SET_ATTACK_TEAM` must now return `error=0` and the teams must leave
  `-1`.

## [2.5.20] - 2026-11-10

### Added

- **Guild Raid self-mercenary (`guild_raid_mercenary`) is now complete.** The
  anti-self branch in `guild_battle_hired_projection` (`0x930100`) is no longer
  NOP'd: it branches to a self-projection cave (`0xB3367C`, tail of the shared
  select_all slot) that builds the hired projection from the player's own
  mercenary using the same helpers the guild member list uses for the self
  entry — `infinity_local_hired_soldier_json` (`0xa6af78`) plus
  `hired_info_with_transport_identity` (`0xa6ae64`, kind 2) — writes it to the
  projection `+0x08` slot, sets the valid flag and jumps to the epilogue.
  Non-self selections fall through to the original `0x930104` flow, so hiring
  guild members is unchanged. Costume/equipment slots keep their `null`/`[]`
  defaults (the client uses the player's own data). The cave and the Battle
  Arena cave share the 0xF0 slot with per-range SHA guards.

## [2.5.19] - 2026-11-10

### Fixed

- **Battle Arena team Save fix works and is enabled again.** The 2.5.17 hook
  crashed AppSealing for two stacked reasons: the client RVA was mis-encoded
  (`movz #0xFCC` + `movk #0x1AA6` produced `0x1AA60FCC`, not the intended
  `0x01AA6FCC`), and the write ran during the early startup trampoline. The
  corrected hook runs from the epilogue of the covault permission-finalization
  function (`0xAB337C`, after `covault code permission finalization complete`),
  reads the cached libil2cpp base from the server global `0xBE3798`, and calls
  `patch_words` with `w1 = 0x01AA6FCC` (low `0x6FCC` + high `0x01AA`). Verified
  on the patched emulator: the game boots, the covault finalization completes,
  and client memory at base+`0x1AA6FCC` reads `aa1403e8` (`mov x8, x20`) with no
  crash. Enabled by `--all` and in the GUI; mutually exclusive with
  `--select-all-4-5` (same cave slot).

## [2.5.18] - 2026-11-10

### Changed

- **Battle Arena save fix is now opt-in and marked experimental.** The client
  hook described below is correct in the disassembly (the Save handler throws a
  NullReferenceException when the team manager is null), but installing it at
  startup makes AppSealing's `libcovault-appsec.so` abort with SIGSEGV before
  Unity starts (validated on the patched emulator: 2.5.16 boots, 2.5.17 with the
  hook does not). The feature therefore left `--all` and the GUI default; use
  `--battle-arena-save-fix` only for experiments. The patcher, inspector and
  tests are kept for the follow-up work (apply the hook after the covault
  permission finalization, or find a non-code patch).

## [2.5.17] - 2026-11-10

### Fixed

- **Battle Arena team Save works again (`--battle-arena-save-fix`).** The client's
  `ArenaAttackTeamListGUIInInventory.Init` stores its team manager at `+0x60`
  only when an il2cpp type-hierarchy check passes; offline the check fails and
  the manager stays **null**, so `OnOKButtonPressed` throws a silent
  `NullReferenceException` and the Save button appears dead. A runtime
  `patch_words` hook (installed through the same trampoline used by
  `select_all_4_5`) rewrites client RVA `0x1AA6FCC` (`csel x8, x20, xzr, eq` →
  `mov x8, x20`) so the manager is always stored. Enabled by `--all` and in the
  GUI; mutually exclusive with `--select-all-4-5` (same installer slot).

## [2.5.16] - 2026-11-09

### Added

- **Gems Level 6 (`--gem-level6`).** The lobby gem table at `0xBA8478` points
  to the nine level-1 gem code strings (`16781` .. `96781`, attributes 1..9).
  The gem level is the last digit of the code, so the patch rewrites it from
  `1` to `6` (`16786` .. `96786`): every gem obtained (mining) or bought
  (20-crystal roll) in the lobby gem screen is now level 6, keeping the same
  attribute. Nine single-byte `.rodata` edits, enabled by `--all` and in the
  GUI; verified by the inspector (9/9 codes at level 6) and **validated in the
  lobby gem screen on 2026-11-09** (gems obtained/bought came as level 6).

## [2.5.15] - 2026-11-09

### Added

- **Sacred Lands set (group 4028) added to the slot-4 recycling pool.** Its
  quality-5 pieces are `16860423` Uku Uka (weapon), `33834247` Breechclout and
  `50873607` Oma (all `_equipGrade` 4, support-type only). Slot 4 now has 45
  pieces. The Tower of Dawn sets (ticket list `10010`, three entries) stay
  tower-exclusive and are intentionally not part of the recycling pools.

## [2.5.14] - 2026-11-09

### Fixed

- **Recycling pools now follow the 6★ set selection ticket list.** The
  authoritative list of obtainable 6★ sets is `equipselectlist` list `10009`
  (the ticket that the mileage summon grants): **66 sets / 198 pieces**, not the
  previous 26. The 145 hero-exclusive sets (`setitemtable`
  `_setPreconditionid == 101`, "Deimos only"/"Ragna only"/...) stay out; the
  class-restricted sets (62-69, "Attack-type characters only" etc.) are valid
  and remain. Each list piece is mapped to its quality-5 counterpart (golden
  six-star display) and split by slot (`_equipGrade`): slot 1: 36, slot 2: 45,
  slot 3: 39, slot 4: 42, slot 5: 36.

## [2.5.13] - 2026-11-09

### Fixed

- **Recycling rewards are now slot-matched.** `_equipGrade` is the equipment
  **slot** (1..5), not the star level; 2.5.9-2.5.12 filtered the pool by
  `_equipGrade == 5`, so every reward was a slot-5 piece. The reward table now
  uses **five 6★ pools, one per slot** (quality 5 + secret grade 3, the golden
  six-star display):
  - slot 1: 57 pieces, slot 2: 63, slot 3: 192, slot 4: 78, slot 5: 174
    (564 total, spread over the 26 generic 6★ sets);
  - group `0x65+N` (normal) and `0x6A+N` (final) receive the slot-N pool, so
    filling the slot-N bar always rolls a six-star piece of that same slot
    (weapon/shield/accessory still random).

## [2.5.12] - 2026-11-09

### Changed

- **Recycling 6★ pool now covers every generic 6★ set.** The pool grew from the
  vanilla 10 sets (30 pieces) to **26 sets / 390 pieces** (the 32 hero- or
  condition-specific sets from `setitemtable` `_setPreconditionid != -1` are
  excluded, as requested). All pieces are grade 5 + secret grade 3 and the
  rotation offset is 0 (no reference row already holds its target code), so the
  first pass still changes exactly 873 rows.

## [2.5.11] - 2026-11-09

### Fixed

- **Recycling reward is always 6★ and random again.** Instead of forcing a
  single code, the 873 alchemy reward rows (groups 102-111) now receive the
  game's own 30-piece 6★ pool (grade 5 + secret grade 3, already present in
  group 106: 10 weapons, 10 shields/armors and 10 accessories across ten 6★
  sets). Every capsule roll therefore yields a random 6★ piece while keeping
  the vanilla roll and slot variety. The rotation offset (3) is chosen so the
  first pass changes exactly 873 rows and the second pass changes none.
- **Select All 4★/5★ is no longer part of `--all`.** The client hook broke the
  recycling screen's Select All (it re-delivered the pending capsules and
  raised the alchemy-gauge error), so `select_all_4_5` is now opt-in via
  `--select-all-4-5` (experimental) and off in the GUI.

## [2.5.10] - 2026-11-09

### Fixed

- **Recycling 6★ reward is now slot-matched.** The 2.5.9 patch rewrote all 873
  alchemy reward rows to the same Absolute Gavel, so every completion gave an
  identical weapon. A cave at the pick result (`0x89D088`, returns to
  `0x89D08C`) reads the recycled equipment code from the item struct
  (`string at x19+0x20`) and replaces the reward with a 6★ piece
  (grade 5 + secret grade 3) of the SAME slot. The pool at `0xB333C4` holds two
  pieces per slot:
  - slot 1: `16863619` Absolute Gavel of Defense, `16863507` Carnage Scythe;
  - slot 2: `33837461` Absolute Aegis, `33837334` Gold Dragon Armor;
  - slot 3: `50811273` Necklace of Endurance, `50549121` Firmament Bracelet.
  The choice within the slot uses the last digit of the recycled code, so
  recycling different pieces varies the reward while keeping the slot.

## [2.5.9] - 2026-11-09

### Added

- **Recycling grants 6★ equipment** (`recycle_six_star`, now the `--all`
  default). The native completion pick (0x9A2FB8) selects from
  `kFwtEquipRewardRows` by `0x65/0x6A + grade` (groups 102-111, 873 rows). The
  option rewrites only the `_equipCode` of those rows (server `.rodata`
  0x639760 and the client `equipreward.unity3d`) to **16864643 Absolute Gavel
  of Defense**, a grade-5 item with `_secretegrade` 3 (the 6★ tier). The native
  grant, response append and alchemy point accounting are untouched, so
  recycling behaves exactly like vanilla except for the reward. CLI
  `--recycle-six-star`, GUI checkbox and inspector entry.

### Changed

- `--all` now enables `recycle_six_star` instead of the experimental
  transcendence-ticket cave. The ticket path (`--recycle-tickets`) remains
  available but is marked experimental and is mutually exclusive with the 6★
  reward.

## [2.5.8] - 2026-11-09

### Fixed

- **Recycling tickets were never delivered to the client.** The completion
  trampoline called `grant_item_json` into its own scratch buffer and jumped to
  the cleanup at `0x89D238`, skipping the native response append
  (`0x89D154..0x89D1A0`). It now writes the `ItemInfo` into the native slot
  (`sp+0x1e0`) and returns to `0x89D154`, so the ticket is both stored in the
  state and published in the response items.

## [2.5.7] - 2026-11-09

### Added

- **Guild Raid Rank Rewards x10** (`guild_raid_reward_x10`). The daily and
  weekly guild-raid rank reward mails (item `150001`, gold and the secondary
  reward) are multiplied by 10. Enabled in `--all`, CLI
  `--guild-raid-reward-x10`, GUI checkbox and inspector entry.

## [2.5.6] - 2026-11-09

### Fixed

- **Energy Flask infinite collection.** The `flask_3h` datatable rewrite made
  the client offer 8 three-hour windows (including 15-18h) while the server's
  window guard in `laboratory_use_fields` only accepts 12-15h and 18-21h.
  Collections outside those windows were silently discarded (the state kept
  `use_count` at 0), so the flask stayed available and could be used
  indefinitely. The Energy Flask windows are no longer rewritten;
  `flask_3h` now only changes the Mana Stone Compactor timer to 3h.

### Added

- **Energy Flask x10 Stamina** (`energy_flask_x10`). The free stamina grant in
  `laboratory_use_fields` (`0xA65648`, `add x0, x19, #0x64`) now awards 1,000
  points instead of 100 on every collection. The original 12-15h/18-21h
  windows and the native use-count accounting are preserved. Enabled in
  `--all`, CLI `--energy-flask-x10`, GUI checkbox and inspector entry.

- Decide whether to keep the experimental stamina cashback companion or
  replace it with a server-side result-handler patch.
- Add automated runtime smoke tests for the GUI and ADB flows.
- Refine recycling so the alchemy point item count is consumed per completion;
  the 2.5.4 cave delivers tickets, but the accumulated points are not spent yet.

## [2.5.5] - 2026-11-09

### Fixed

- **Coocoo Level x2 after the Pit of Nephthys reset.** Extend
  `coocoo_level_x2` to the 702xxx tier (30 stage rows total, up from 20). The
  post-reset path uses the 702 table, which previously stayed at level 220.
  The final stage of the 702 tier now drops level-440 coocoos as well.
- **Ancient Coins / campaign shop discount.** Verify the `shop_content: 5`
  rows and raise the campaign discount from 50% to 90%
  (`ceil(price * 0.1)`, minimum 1) across all 94 campaign items. The Ancient
  Coins rows use `price_code` + `price_count`; the server purchase handler
  reads the patched `price_count`. Runtime check: `SHOP_BUY_CONTENTS` `5209`
  charged 90,000 gold instead of 900,000.
- **Battleship Parts upgrade cost.** Raise the Unknown Paradise battleship
  part discount from 50% to 90% (41 non-zero int64 costs,
  `ceil(cost * 0.1)`). The reference part 1 level 1→2 cost drops from 5,000 to
  500 gold.
- **Gem upgrade gold fee.** Add `gem_upgrade_gold_half` (CLI
  `--gem-upgrade-gold-half`, GUI checkbox, inspector entry, included in
  `--all`). `GemStateAccess::graft` now subtracts half of the client-provided
  `fee_gold` at `0x8ACA6C`, leaving the duplicate/consumable gem cost intact.

### Changed

- GUI, CLI and inspector labels updated from 50% to 90% for the campaign shop
  and battleship parts; the Coocoo Level x2 label now says 30 stages and
  includes the Pit of Nephthys tier.
- `expected_feature_keys` and the patch-count tests cover the new
  `gem_upgrade_gold_half` feature.

## [2.5.4] - 2026-11-09

### Fixed

- **Battle Arena / Battle of Honor PvP team save.** The client sends the four
  teams as eight members, but the offline server stores only the four team
  leaders. `REQ_REGISTER_PVP` and `SET_DEFENSE_TEAM_PVP` now compact each
  eight-value vector to its leaders before validation, so all four groups of
  two persist.
- **Equipment recycling.** The 2.5.2 implementation filled reward tables
  `102`..`111`, which are not the tables used by the runtime alchemy selector,
  and read `w28` after it had been overwritten by the reward-string length.
  The new implementation removes the wrong table fill, captures the real 1..5
  grade before the overwrite, forces the native reward pick to return a valid
  dummy row, and grants the class/Ultimate transcendence ticket from the
  completion trampoline. Select All no longer corrupts unrelated rewards.

### Added

- **Gem Type Restriction.** Gem-mining rolls now pick only from MP (2),
  Counter Rate (6), Counter Damage (7), Dodge (8) and Hit Rate (9). HP, ATK,
  DEF and CRIT (1/3/4/5) are already sold as level-6 gems in the Special
  Beginner Package. Included in `--all`, CLI `--gem-mining-types`, GUI checkbox
  and inspector.
- Version bumped to `2.5.4`.

## [2.5.3] - 2026-11-09

### Fixed

- **Energy Flask was always active.** The `flask_3h` patch used to branch
  directly from `0xA655C8` to the laboratory success path, bypassing the
  cooldown and use-count checks. The original `cmp w22, #2` is restored, the
  Mana Stone Compactor's three timer sites are set to 10,800s (3h), and the
  Energy Flask keeps its 3-hour daily windows from
  `laboratorytimezone.unity3d`. The Gold Cylinder remains at 6h.

### Added

- **Battle of Honor rank points x2**: the existing `mode_drops_x10` feature
  now also doubles the rank points earned on a PvP victory (30-40 -> 60-80)
  via a trampoline on `pvp_score_delta` at `0x95563C`; losses are unchanged.
- **Gems x10 (Mining)** (`gem_mining_x10`): the gem-mining count site at
  `0x8AB110` branches to a cave that changes the grant from 1 to 10. Every
  gem-mining roll, including the 20-crystal paid roll, awards 10 gems of the
  same rolled type. Included in `--all`, CLI `--gem-mining-x10`, GUI checkbox
  and inspector.
- Version bumped to `2.5.3`.

## [2.5.2] - 2026-11-09

### Changed

- **Recycling now grants transcendence-ticket items instead of equipment.**
  The server-side bar-completion handler (`0x89D150`) is redirected to a
  trampoline that grants one item per completed bar:
  - normal completion: class I–V equipment transcendence ticket
    (`130001`–`130005`, matching the alchemy grade);
  - final/full-bar step: Ultimate Transcendence Ticket (`130006`, the black
    hammer used for +16..+20).
  A second trampoline at `0x89CEF8` saves the native reward-table selector so
  the completion code can distinguish the final step. The alchemy reward tables
  are filled with a valid hammer row only so the native pick succeeds; the
  selected equipment is never granted. Alchemy points and bar progression are
  untouched. The old `equipreward.unity3d` asset rewrite and the green Past
  Breaking Hammer are removed.
- The CLI flag is now `--recycle-tickets` (the old `--recycle-hammers` remains
  as an alias). GUI and inspector labels were updated.
- Version bumped to `2.5.2`.

## [2.5.1] - 2026-11-08

### Fixed

- **Equipment recycling gave 5★/6★ pieces instead of the common hammer.**
  Tables 102–103 (alchemy grades 1–2) used equipment code `16864643`, whose
  Korean name is "금의 망치" but which `equiptable` defines as the 5★ set
  weapon **Absolute Gavel of Defense** (`equipKind` 1). It has been replaced
  by the real common hammer, **Ruby Hammer** (`16921863`, 루비 해머,
  `equipKind` 2, grade 3). Black Dragon's Hammer IV (`16930082`) and Past
  Breaking Hammer (`16930193`) remain unchanged. The server
  `kFwtEquipRewardRows` and client `equipreward.unity3d` are both rebuilt.

### Changed

- The `Missing required packaging tools` error now lists exactly which binaries
  are missing and explains that `pip install` does not provide `zipalign`,
  `apksigner` or `keytool`. It points to `ANDROID_HOME`/`JAVA_HOME`,
  `scripts/setup-linux-toolchain.sh` and the README troubleshooting section.
- Added `python fwt_patcher.py --check-tools`, a preflight report for the
  `zipalign`, `apksigner`, `keytool` and `adb` paths plus the optional Python
  modules (`dotenv`, `UnityPy`, `cryptography`).
- README now explicitly separates Python requirements from the Android
  SDK/JDK build tools and includes a troubleshooting row for this error.

## [2.5.0] - 2026-11-08

### Added

- **50% Off Battleship Parts** (`ship_parts_half`): halves the three int64
  gold-cost arrays used by `worldboss_ship_part_gold_cost` (`0x75F790`,
  `0x75F880`, `0x75F950`), covering all seven Unknown Paradise battleship
  parts. CLI flag `--ship-parts-half`; matching GUI checkbox.
- **90% Off Core Crystal Upgrades** (`crystal_skill_90_off`): changes the
  `WORLDBOSS_SHIP_SKILL_LEVELUP` charge from 50 to 5 Kraken Scales
  (`0x84A2C0`) and rewrites the 29 client `crystalskillcost` rows from 50 to
  5, so the Unknown Paradise Core Processing Plant UI and the server agree.
  CLI flag `--crystal-skill-90-off`; matching GUI checkbox.

### Corrected

- The 2.4.0 note that coocoo sweep had no reward source was based on a
  malformed direct `DUNGEON_SWEEP` API request. Client-side **Subjugate** on
  Rock Coocoo's Garden 10 (3 sweeps) granted **12 level-440 coocoos** (4 per
  sweep), 16,500 gold and 480 event coins, and incremented `clear_cnt` 1 → 4.
  The 10x item multiplier still does not scale exp creatures; that is why
  `coocoo_level_x2` is the compensation.

### Validated

- **Coocoo Level x2 (runtime)**: Rock Coocoo's Garden 10 now drops four
  level-440 coocoos. The result screen and the save both confirm the four new
  monsters (`mon_idx` 1370–1373, `mon_level` 440). The earlier level-220 result
  came from a 2.3.0 APK that was still installed on the test device, not from
  the 2.4.0 patch.
- **Battleship part 50% (runtime)**: part 1 level 1→2 charged 2,500 gold
  instead of the original 5,000 (`lord_info.gold` 991,317,242 → 991,314,742).
- **Crystal skill 90% (runtime)**: skill 1 level 1→2 charged 5 Kraken Scales
  instead of 50 (`280001` count 590 → 585).
- Coocoo Level x2 was rebuilt in 2.5.0 after the 2.4.0 APK was not the build
  installed on the test device. The runtime drop validation is performed with
  this build.

## [2.4.0] - 2026-11-08

### Added

- **Coocoo Level x2** (`coocoo_level_x2`): doubles the stored coocoo level
  in all 20 Coocoo Garden stage rows (700010–700100 and 701010–701100). The
  final stages now drop level-440 coocoos instead of level-220, compensating
  for the fixed four-creature reward that the 10x item-drop multiplier cannot
  scale. CLI flag `--coocoo-level-x2`; matching GUI checkbox.

### Investigated / Known limitations

- **Dungeon Subjugation Ticket sweep** (corrected in 2.5.0): the server's
  `DungeonSweepStateAccess::finish` (`0x8D31C8`) only appends
  `clear_stage_info`, which led to the initial conclusion that the sweep had
  no reward source. Runtime testing in 2.5.0 shows the client **Subjugate**
  path does grant 4 coocoos per sweep (12 for 3 sweeps) plus gold and event
  coins. The 10x item multiplier does not scale exp creatures, so
  `coocoo_level_x2` is the correct compensation.
- **Guild Raid self-mercenary**: the existing NOP at `0x930100` removes the
  first self check in `guild_battle_hired_projection`, but the function then
  indexes the 1,000-row offline PVP opponent table using
  `lord_idx - 9900001` (`0x930118`/`0x930138`). The player's own lord ID
  (for example `993838`) is outside that range, so the projection returns
  empty and the self selection still fails. A code cave that builds the self
  projection from `infinity_local_hired_soldier_json` is required.

## [2.3.0] - 2026-11-08

### Added

- **Sacred Lands restoration** (`sacred_lands_restore`): the support-only
  slot-IV set was shipped with `_itemGrade: 1` in every client
  `setitemtable*.unity3d` bundle even though all of its equipment pieces are
  grade 4. The wrong grade hid it from the grade-4 rotation and ticket lists.
  The option restores grade 4 in all localized set tables and adds group `4028`
  to the ★4 set selection ticket lists (`10001`, `10004`). CLI flag
  `--sacred-lands-restore`; matching GUI checkbox.
- **Kraken Scale event reward**: the offline server's fixed three-event
  rotation never reaches the `10004` reward row. Event `10002`, which is the
  current event in every rotation window, had no usable item reward. It now
  grants the same Kraken Scale row as `10004`. Runtime validation through
  `WORLDBOSS_RESULT_EVENT` granted 290 Kraken Scales (item `280001` =
  `2621441`). This is part of `mode_drops_x10`.

### Fixed

- **Event Shop event-period limits**: the previous patch converted
  `limit_type:3` (Lifely) rows only. All 22 Event Shop rows using
  `limit_type:4` (Honor) are now converted to daily limits too, so every
  event-purchase restriction resets after 24 hours. The reference total is
  now 1,246 rows.
- **Build output naming**: generated APKs now default to
  `output/FWT-Reborn-Patched-<version>.apk` (for example
  `FWT-Reborn-Patched-2.3.0.apk`), and the patcher suite ZIP defaults to
  `output/FWT-Reborn-Patcher-Suite-<version>.zip`. Any custom output name
  without the current version gets it appended automatically. The standalone
  APK is no longer wrapped in a ZIP;
  `tools/create_distribution_zip.py --apk-only` only stages/copies the
  versioned APK.

### Validated

- Unknown Paradise was exercised with an advanced save through the embedded
  HTTP server (`WORLDBOSS_GET_MY_INFO`, `WORLDBOSS_START_GAME`,
  `WORLDBOSS_RESULT_GAME`). The daily reset date and the missing Kraken Scale
  source were confirmed from the live responses.

## [2.2.0] - 2026-11-08

### Added

- **10x Devil's Soul EXP Boost** (`devil_boost_x10`): using a Devil's Soul as
  an EXP-synthesis material now applies a 20x multiplier instead of the native
  2x. CLI flag `--devil-boost-x10`; matching GUI checkbox.

### Fixed

- **Battle of Honor Honor Coins**: the embedded server granted and displayed a
  hardcoded 6 coins per PvP win. The server result immediate is now 60, matching
  the 10x mode-drop option. The client preview asset remains patched as well.
- **Dimension Breakthrough genes**: the gene roll is now unconditional and the
  rolled gene count is multiplied by 10, instead of relying on a very low
  native drop chance.
- **Select All 4★/5★**: Multi Extraction now also accepts quality-4/5
  equipment. The runtime client hook includes a second `patch_words` call that
  routes those items into the Epic quality bucket, so Select All extracts
  high-grade gear whose quality was previously filtered out.

## [2.1.0] - 2026-11-08

### Added

- **Remove Equipment Drops** (`no_equip_drops`): removes equipment from every
  campaign/island stage drop pool and redistributes its weight proportionally
  to the other eligible drops in that stage (gold, items, monsters, manastone,
  genes and energy).
- **Recycling Capsules Give Hammers** (`recycle_hammer_rewards`): the
  alchemy/disassemble capsules now grant only hammer equipment. Normal
  capsules give gold/common or black hammers; the red/set capsule gives the
  green hammer. The server equipment table and the client `equipreward`
  table are patched together.
- **No Upgrade Failure Above +20** (`upgrade_no_fail_above_20`): sets the
  infinite-transcend success table for +21..+26 to 100%, so no insurance card
  is needed.
- **50% Hero Limit Break Cost** (`limit_break_cost_half`): halves both the gold
  and the material count (Unknown Fruit / Balance Jade) for all 45 limit-break
  rows. The legacy gold-only option remains available but is mutually exclusive.
- CLI flags: `--no-equip-drops`, `--recycle-hammers`, `--upgrade-no-fail` and
  `--limit-break-cost-half`; matching GUI checkboxes.

### Changed

- **Event Shop Discount is now 90%** (was 50%): every `shop_content:2` item is
  charged 10% of its original price, rounded up, with byte-length preservation.
- `--all` enables the new options and uses the combined limit-break cost patch.

## [2.0.1] - 2026-11-08

### Fixed

- Fresh installs no longer stop at the bootstrap error screen. When the internal
  `assets/fwt_resources_v1.zip` is patched, the build now rewrites the archive
  SHA-256, file count and uncompressed byte contract in `classes8.dex` so the
  bootstrap accepts the modified archive.
- The complete bootstrap UI is now English: title, status, progress format,
  failure details and the **Retry** button. The 47 hard-coded Korean strings are
  translated through a smali reassembly pass, which keeps the DEX string table
  lexicographically sorted and avoids the ART verification crash caused by the
  old in-place string rewrite.
- The English save-copy branch is now patched in smali (`saveCopy` returns the
  English string) instead of relying on fixed DEX offsets.
- LAN redirect DEX edits are applied before the smali rebuild, so both the
  offline and LAN builds keep the backup-prompt bypass.

### Changed

- Added a pinned apktool 2.10.0 dependency for the bootstrap smali pass. It is
  downloaded once to the user cache and verified against SHA-256; set
  `FWT_APKTOOL_JAR` to use a local copy.
- The internal resource archive is now rebuilt by replacing only the two
  patched datatables and copying every other ZIP record verbatim. This keeps the
  resource/contract hashes identical between Windows and Linux instead of
  depending on the host zlib implementation.
- `english_localization` now reports 55 changes: two SO gates, the `Qty`
  replacement, 51 bootstrap literals and the `saveCopy` branch.
- Project version bumped to `2.0.1`.

## [2.0.0] - 2026-11-08

### Added

- 10x Campaign Gold & Drops, 10x Campaign XP and 10x Expedition Rewards.
- 10x mode drops for Unknown Paradise, Battle of Honor, Dimension Breakthrough,
  Pit of Nephthys, Sky Library and Lost Island.
- 50% Campaign Shop discount across Honor, Ancient Coins, Guild Raid, Unknown
  Paradise and Friend Shop.
- Battle Arena team configuration save fix and empty-slot handling.
- Guild Raid self-mercenary selection.
- **Daily Event Shop Limits** option: converts event-limited rows
  (`limit_type=3`) to daily limits (`limit_type=1`) while keeping the original
  quantity, so items such as gem-upgrade materials can be purchased again after
  the daily reset.
- Patch version in the desktop window title/header and a new **About** menu
  with version, target build, repository, changelog and disclaimer information.
- This `CHANGELOG.md`.

### Changed

- Event Shop genes now use the catalog's `255` no-limit sentinel instead of
  `-1`, fixing the partial unlock where a large purchase could leave the item
  blocked afterwards.
- The campaign item trampoline now uses a stack flag and also multiplies item
  rewards for Pit of Nephthys and Lost Island stages.
- The patch version is now sourced from `core/version.py`; the CLI
  `--version` output uses the same value.
- Project version bumped to `2.0.0`.

### Fixed

- Pit of Nephthys subjugation now applies the item multiplier in addition to
  the base-gold multiplier.
- Event-limited shop items no longer stay locked for the whole event after the
  first purchase.
- English localization DEX patch replaced the unsafe bootstrap string rewrite
  with a bytecode-only `saveCopy` patch and checksum recalculation.
- **Runtime validation (2026-11-08):** Multi Extraction extracted 15 items
  including 4★/5★; Pit of Nephthys 10x Subjugate returned 400 items, 10,000 gold
  and 580 event coins; Dragon Fang showed `Today's Purchase Count 0/3`; a gene
  purchase dialog showed no limit.

### Known issues

- Stamina cashback companion: the embedded server treats
  `UPDATE_STAMINA_TIME` as read-only, so the companion cannot persist refunds.
  `--all` uses the server-side half-debit instead.
- Half-debit still requires full stamina in the client UI because the client
  validates the local stage cost table.

## [1.1.0] - 2026-11-07

### Added

- `stamina_potion_1000`: normal Stamina Potions restore 1000 points.
- `flask_3h`: 3-hour laboratory charge for the Mana Stone Compactor (the flag
  keeps its historical `flask_3h` name).
- Gold Cylinder six-hour timer guard.
- External `laboratorycount.unity3d` datatable patch tooling.
- Experimental host-side stamina cashback companion.
- 16 KB page-alignment and APK verification improvements.

### Changed

- `--all` uses the server-side 50% stamina half-debit again.
- Documentation and patch catalog updated with runtime findings.

### Fixed

- Laboratory datatable synchronization and patch idempotence.
- Stamina potion overcap display/state.

## [1.0.0] - 2026-11-06

### Added

- Initial cross-platform offline client patcher, GUI suite and reverse
  engineering documentation.
- Campaign, summon, event-shop, guild-raid, extraction and economy patches.
- APK repack, 16 KB alignment, signing, inspection and savegame backup tooling.

## Phase 8 — the DEV_DUMP endpoint

`--dev-endpoint` turns the instrumentation into a two-way channel: the entry cave spots a
`{"CMD":"DEV_DUMP"` request and the exit cave overwrites the returned `std::string` with
`{"ERROR":0,"DUMP":1}`. Verified on the MuMu by posting the command straight to the
embedded server over `nc` from the adb shell — the HTTP layer returned status 200 with the
injected body and a matching `Content-Length`.

The adb-shell route to `127.0.0.1:8010` works for **every** game command, which turns the
bench into a protocol console: no UI navigation needed to interrogate the embedded server.

Two defects found and fixed on the way: an inverted string-mode branch in the exit cave,
and a missing NUL after the injected payload that made the response log print the leftover
tail of the original body.

## 2.5.27 — option quality and rune quality

Two new features, both verified at the byte level in the generated APK and covered by
`tests/test_option_quality_patches.py` (212 tests, ruff and mypy clean, release verification
passing with 41 feature reports).

### Option-change potion: best attributes (`--option-max-attributes`)

`normalized_equipment_options_vector_json` (`0x9a08cc`) takes a quality bias in its last two
arguments: a `bool` and an `int` worth ``mastery_level * 30``. Every path that grants or
re-rolls gear passes the player's Lord mastery (skill code 20301, clamped to 15) — granting a
new item (`grant_equipment_json`), smelting (`apply_equipment_smelt_json`) and the state-access
change handler all pass `1` plus the computed bonus. The potion path
(`refresh_equipment_options_for_code_json`, `0xa16fb8`) is the only one that calls the roll with
`false` and `0`, so it never received the mastery bonus at all.

The patch restores the maximum bias at the potion site: `mov w3, #1` and `mov w4, #0x1c2`
(15 × 30).

### Rune options: maximum quality row (`--rune-option-quality`)

`rolled_rune_options_json` (`0xa2e65c`) reads the Lord mastery (skill code 20501), clamps it to
15 and indexes a 30-byte-per-row weight table at `0x719f10` with it, so the mastery level picks
how good the rolled rune attributes are. The patch replaces the mastery lookup with `mov x0,
#0xf`, keeping the existing clamp and always selecting the best row.

### Why these two and not the rest of the requested list

The Lord mastery is the hidden multiplier the user suspected: `mastery_level_in_state`
(`0xa16d24`) is called by 30 sites, including gear grants, smelts, rune rolls and rune enchant
success. The remaining requested features (hero Awake cost, soulgear/hero-mark upgrade success,
the SkyRuneSlot defence-only bug, subjugate drop list) live behind data tables or inside
`libil2cpp.so`, which is stripped; mapping them needs an IL2CPP dump, and there is no
`dotnet`/`mono` on this machine to run Il2CppDumper.
