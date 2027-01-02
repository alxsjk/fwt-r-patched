# Sia campaign remediation (15.01 and 15.02)

This guide documents the two Sia features added to the public patcher. Both are
independent toggles, both are enabled by `--all`, and both are on by default in
the GUI. Chaos is intentionally not part of this change.

## Feature 15.01 — Sia difficulty consistency

The eight completed Sia islands are `275`, `276`, `277`, `278`, `279`, `280`,
`281` and `288` (Geumhwa). Every island has eight stages, each with Normal,
Hard (`+1` dungeon id) and Hell (`+2` dungeon id) rows.

The patched server and client tables apply the same package:

| Field | Hard | Hell |
| --- | --- | --- |
| Creature EXP | Normal + 3,000 | Normal + 5,000 |
| Player EXP | Normal + 10 | Normal + 20 |
| Mana stones | 2 × Normal | 2 × Normal |
| Energy on stage 4 and 8 | 2 × Normal | 2 × Normal |
| First clear, crystals | 50 | 50 |

Recommended combat power scales from the island's Normal `_combatpower`:
Hard is 1.25× Normal and Hell is 1.5× Normal (rounded half-up), matching the
modest HP x1.8 / AP x1.2 (Phamise/Ark) or Normal HP/AP (Sia) difficulty while
keeping endgame recommended CP below a sub-500k endgame party's power. Monster levels
follow the final complete island (`288`): Hard is Normal + 250 and Hell is
Normal + 500. Existing islands' Hard/Hell HP-rate and AP-rate curves are
deliberately left untouched. `_recomLevel` stays stock.

Geumhwa also receives its structural fixes:

- the 16 Hard/Hell first-clear crystal rows change from 5 to 50;
- Hell stage 2 loses the extra creature at ordinal 17 (creature id `5308497`);
- Hell stage 3, which had no monster rows, is rebuilt from its seven Hard rows
  at Hard + 250 levels with the same Hard HP/AP rates.

The client normalization spans all eight localized `dungeondata` bundles;
`dungeonreward`, `firstrewarddata` and `monsterdata` are shared bundles.

## Feature 15.02 — Phamise Hard/Hell

Phamise (region `289`, dungeon ids `0x121010`-`0x121080`) shipped with only
Normal rows and only `_main` client map bundles. Its Normal stage 1 is the
scripted story battle where Hella fights alone without equipment; the stock
six level-10 monsters are intentionally left at level 10 in Normal, Hard and
Hell. The rest of the Normal data stays stock.

Sixteen new stages are generated from the Normal data:

- 16 `dungeondata` rows in every locale (`_miNo` and `_strategy` = difficulty
  number, recommended CP = 1.25× Normal on Hard and 1.5× Normal on Hell);
- 132 `monsterdata` rows (two per Normal monster), with Hard/Hell levels at
  Normal + 250 / Normal + 500, HP rate × 1.8 and AP rate × 1.2 for both
  difficulties, following Geumhwa. Stage 9-1 is the exception: its Hard/Hell
  rows copy the stock Normal level 10, HP rate and AP rate and change only
  the monster ID, so the solo fight stays winnable; stages 9-2 through 9-8
  follow the curve;
- 16 `routedata` rows (`_routeId` 1-8 for Hard and Hell, `_dgX`/`_dgY` = -1),
  inserted after region 289's eight Normal routes. The Hard chain starts at
  Normal stage 8 and the last Hard route points at the first Hell route, as
  in the other islands. The client's `WorldDungeonListMenuGUI` derives
  `maxDungeonLevelType` from the routes and hides its difficulty control when
  that maximum is 0, so these rows are what reveal the Normal/Hard/Hell
  selector on island 9;
- 16 `missiondata` rows cloned from each Normal mission row with only
  `_missionId` changed, matching the complete islands. Normal stage 1's
  leftover `_missionLevel` of 5 is normalized to -1; every other Sia mission
  row already uses -1. The 34-turn `_turnlimit`, `_main01` reference and
  mission behavior are unchanged;
- 16 `dungeonreward` rows with the 15.01 package. Item-bearing rows switch to
  Balance Jade table `114`; Hard/Hell item chance is Normal minus 11 / minus 7.
  Boss rows without item rewards keep `-1`/`-1`;
- 16 `firstrewarddata` rows with 50 crystals.
- 16 client `gamedata` bundles appended to `assets/fwt_resources_v1.zip`: Hard
  (`_sub00`) and Hell (`_sub01`) for each stage. The stock client loads these
  per-difficulty bundles for `GameEventBattle` and `MonsterList` and stops at
  0% load when they are missing. Each generated bundle contains the stage
  `Dungeon` asset and per-difficulty copies of `GameEventBattle` and
  `MonsterList` with the monster IDs rewritten from the Normal dungeon ID to
  the difficulty ID, plus the Normal bundle's `Sub00` asset only when it has
  one. Its container paths point at
  `region-121/dungeon-121-XX/sub00|sub01`.

On the server, the 16 Hard/Hell reward rows, 16 first-clear rows and 16 sweep
rows live in audited dead demangler ranges. The stock 942-row reward table,
916-row first-reward table and 1,067-row `kFwtDungeonSweepRows` table are not
resized.

## Server injection layout

Four lookup paths are patched to fall back to the Phamise extra rows only when
the stock lookup misses:

| Site | Stock instruction | Cave entry | Purpose |
| --- | --- | --- | --- |
| `0x8CEE88` | `b 0x8CEEF0` | `0xB2D984` | `battle_reward_rule_for_cmd` reward lookup |
| `0x8CD6C4` | `mov w0, w8` | `0xB2D9FC` | `is_installed_regular_dungeon_id` acceptance |
| `0x981A44` | `mov w20, wzr` | `0xB2DA7C` | `fwt_first_reward_data` first-clear lookup |
| `0x80219C` | `b 0x802558` | `0xB2DAC8` | `DUNGEON_SWEEP` sweep-row fallback |

The 708-byte Phamise lookup cave starts with the 324-byte reward/installed/
first-clear routines and then a 384-byte sweep fallback at `0xB2DAC8` (code
header plus 16 rows at `+0x40`). The reward and first-clear routines read 16
reward rows split across three dead ranges: `0xB3101C` (7 rows), `0xB39444`
(7 rows) and `0xB36EE4` (2 rows plus 16 first-clear rows starting at `+280`).
The sweep rows mirror each Phamise Normal row's stamina cost (15, 18, 20, 24,
24, 26, 26, 34), region 289, ticket count 1 and terminator 255 for both Hard
(`+1`) and Hell (`+2`) ids `0x121011..0x121082`. `validate_cave_layout()`
reserves all four full ranges. Stock prefixes/ranges are SHA-256 checked before
mutation, and all four hooks accept either the stock word or their target branch
for idempotence.

The stock `DUNGEON_SWEEP` handler (`0x802170`) looks up `dg_code` in
`kFwtDungeonSweepRows` and branches to error `-101` (rendered client-side as
"Not enough Crystals.") when no row exists. The 16 Phamise Hard/Hell ids are
absent from the stock table, so the Subjugation Ticket failed on every island-9
Hard/Hell stage while Normal stages and other islands worked. The sweep
fallback scans the 16 extra rows after the stock table misses and rejoins the
normal row-validation path with the matched row pointer; the stock table and
existing Normal and other-region entries are never modified.

## Post-`--all` behavior

The Sia server features run after `campaign_xp`, `campaign_gold`,
`no_equip_drops`, `gene_priority` and the other existing stage-table
transformations. New Phamise rows are cloned from the current Normal row in its
final transformed state, then the Sia increments are applied on the same scale:

- creature/player EXP bonus is multiplied by the `campaign_xp` ×10 factor;
- mana is doubled from the transformed Normal values;
- stage 4/8 energy is doubled from the transformed Normal value (`campaign_gold`
  multiplies the column by 10, so Hard/Hell end at 20 in `--all`);
- gold, drop weights, equipment removal, item weights and gene priorities are
  inherited from the transformed Normal row;
- the item table becomes `114` and its item weight is reduced by 11/7 relative
  to the transformed Normal row on item-bearing stages.

On the client, the same rules are expressed in pre-transform base values; the
client remains the display authority for stage names, levels and CP, while the
server remains the drop/reward authority.

## Verification and limits

- The server apply returns 112 changed rows (96 Hard/Hell reward rows plus 16
  Geumhwa first-clear rows) and 3 hook sites. Both are idempotent (second pass
  returns 0).
- The client preparation patches 13 resource archive entries: eight locale
  `dungeondata` bundles plus `monsterdata`, `dungeonreward`,
  `firstrewarddata`, `routedata` and `missiondata`. It also appends 16 new
  `gamedata` bundles (8 Hard, 8 Hell). A second pass with the patched entries
  and additions returns no changes.
- Region 289 ends with 24 routes (8 Normal, 8 Hard, 8 Hell; maximum `_miNo` =
  2), and 24 mission rows (8 per difficulty). The routes are inserted between
  the Normal block and region 512, preserving stock table grouping.
- Unit tests cover the pure table rules, scaling, idempotence, feature wiring,
  client bundle generation and cave geometry. The reference integration test
  exercises the APK/SO and the generated bundles, including the optional
  `Sub00` asset and container paths.
- Device testing of the initial 2.5.78 build exposed the missing Phamise
  routes and mission rows; the next 2.5.78 rebuild added them. Device testing
  then showed Hard/Hell stuck at 0% load because the stock client map bundles
  for region 121 had no `_sub00`/`_sub01` entries, and a separate
  investigation of Normal 9-1 found the four unused party slots counted as
  deaths. This final 2.5.78 rebuild adds the 16 map bundles and the targeted
  rank hook. Targeted suites, `ruff`, `mypy`, `compileall` and the build
  inspector pass on the final rebuild. A full-suite run on the loaded build
  host reported 1046 passed, 2 skipped and 8 deselected; four tests hit the
  120 s per-test timeout, and all four passed when rerun without the build
  running (three at the default timeout; the slow equipment reference-archive
  round trip needed 140.7 s with `--timeout=300`). The 03.32 recut raised
  recommended Hard/Hell CP; the 2.5.79 rebuild retuned it to 1.25×/1.5× Normal
  after endgame testing showed the earlier 2.5×/3.0× values were far above the
  real difficulty for 15.01, 15.02 and 16.01;
  leaving `_recomLevel` stock; device validation of this integrated build is
  still pending.
- Chaos, Phamise Chaos, and changes to existing islands' HP/AP curves,
  recommended levels or item-chance curves are outside this feature set.

## Stage 9-1 rank behavior

The reported persistent B on Normal stage 9-1 was reproduced with a three-turn
win and six kills. Server state confirmed the client sent `score_type: 4`; the
server merge and stored record were not at fault.

`ScoreManager.GetScoreGrade` computes rank from the mission turn limit and
the battle's clear turn together with `deadMemberCount`; the score, monster
level, `_recomGrade` and `_missionLevel` are never read. A loss always yields
B. For stage 9-1's 34-turn mission limit, the thresholds are:

| Result | Clear turns (no deaths) |
| --- | --- |
| SS | 1-10 |
| S | 11-14 |
| A | 15-17 |
| B | 18 or more |

Each dead member shifts the base grade one step toward B (for example, ≤10
turns with two deaths gives A, with three or more gives B), capped at B. In
9-1 the client counts
`deadMemberCount = AttackTeamManager.GetMemberCount(playedTeamIndex) - heroCount(playerCamp)`.
The scripted battle contains only the guest Hella (`TutorialPlayer`) while the
saved attack team has five slots, so four unused slots were counted as dead
even with a three-turn victory.

The always-on post-Covault client installer (the same installer as feature
08.14) now installs a 16-byte absolute trampoline at client RVA `0x1AB6690`
over the four-instruction dead-count site in
`ScoreManager.CalculateFinalScoreGrade`. Its body in the `0xB2B650` cave checks
the current dungeon id at `[DungeonManager.currentDungeonData + 0x10]`: for
`0x121010`, `0x121011` and `0x121012` it sets `w6` (`deadMemberCount`) to
zero; every other dungeon runs the original four displaced instructions
(`sub w6, w20, w26`, `sub w2, w22, w23`, `mov x0, x19`, `mov w1, w21`) and
resumes at `0x1AB66A0`. `PATCH_IL2CPP_HELPER` verifies the four expected
client words before installing the stub. Turn thresholds, score, rewards, the
server grade merge and every other stage remain stock.

The old `clear_stage_info` row with `score_type: 4` cannot prevent a new SS
clear: the client takes the best grade, the local server stores the minimum
`score_type`, and the result screen uses the freshly calculated grade. A saved
B is replaced once a run meets the SS turn/death criteria.
