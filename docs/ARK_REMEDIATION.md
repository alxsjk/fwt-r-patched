# Ark campaign Hard/Hell remediation (Feature 16.01)

Feature 16.01 (`--ark-hard-hell`, option `ark_hard_hell`, included in `--all`
and enabled by default in the GUI) completes Normal/Hard/Hell for the first
continent.  The internal continent enum calls it **Ark**; the patch keeps the
first-continent campaign regions and skips the `0x100` Mustache Island
tutorial and the `0x112` Scenario-only region.

## Scope

The 11 regions and 123 combat stages are:

- `0x101` Verna through `0x109` Lista (12 combat stages each);
- `0x110` Ashan (12 combat stages);
- `0x111` Moon Island (3 combat stages).

The stock client already contains most of the old Ark Hard/Hell design:
monster rows for 116 Hard and 85 Hell stages, 201 per-difficulty map bundles,
mission rows and a few Hard/Hell-only assets.  The campaign metadata that
would expose those stages was never shipped: there were no Hard/Hell rows in
`dungeondata`, no Hard/Hell route chains, no Hard/Hell rewards or first
clears, and the embedded server's fixed reward and first-clear arrays had no
Ark Hard/Hell row at all.

The feature keeps those 201 stock difficulty maps and their extra
assets.  It only creates the 45 map bundles that never shipped: seven Hard
bundles in Verna and 38 Hell bundles across Verna, Tezen, Company and
Vulcan.  Each generated bundle reuses the Normal map (`Dungeon-*`), the Normal
`GameEventBattle` and `MonsterList` with the target Hard/Hell monster ids
substituted, and the stock Geumhwa sub-bundle layout.  No new map layout is
invented.

## Client tables

The preparation appends, per archive:

1. **246 `dungeondata` rows** in all 8 localized bundles.  Each is a copy of
   the stage's Normal row with `_dgId` low nibble 1/2, `_miNo` 1/2 and
   `_strategy` 1/2, and the Normal map prefab.  The recommended combat power
   (`_combatpower`) is 1.25× the Normal value on Hard and 1.5× on Hell,
   rounded half-up, using the same policy as Sia 15.01/15.02.  `_recomLevel`
   stays at the Normal value.
2. **246 `monsterdata` rows** when a difficulty set did not exist yet (all
   Normal ordinals copied with target monster ids).  Existing stock Hard/Hell
   monster rows keep their own composition and any extra boss/add ordinals.
   For every target row:
   - `_level` is the matching Normal row's level +250 (Hard) or +500 (Hell);
   - a negative Normal rate (`-1`, the table's implicit default multiplier
     1.0) is converted to its effective value before the curve is applied, so
     a fully default Normal stage gets Hard/Hell rates of `_hpRate` 1.8 and
     `_apRate` 1.2 (32 of the 123 Normal stages use `-1` on every monster and
     20 more use it on some monsters);
   - `_hpRate` is `effective Normal × 1.8` and `_apRate` is
     `effective Normal × 1.2`.
   Existing Hard/Hell rows without a matching Normal ordinal (extra adds)
   use the stage's highest Normal level and highest effective HP/AP rate as
   their donor, so they receive the same curve without changing creature ids
   or map references.
3. **246 `routedata` rows** per region: a complete Hard chain followed by a
   complete Hell chain, inserted after the region's main Normal route block.
   Hard stage 1 unlocks from the last Normal route (including the final story
   gate), Hard stage N unlocks from Hard stage N-1, Hell stage 1 unlocks from
   the last Hard stage and the final Hell route ends at `-1`.  Route ids and
   map coordinates come from the corresponding Normal combat route.  The
   extra post-game route `0x108160` (stored after Moon Island) is left
   untouched.
4. **Missions:** missing Hard/Hell mission rows are cloned from Normal; the
   seven existing combat rows that still carried `_turnlimit = 255` were
   normalized to the Normal mission's turn limit.  The designed non-255
   turn limits of the other stock Hard/Hell rows are preserved.
5. **246 `dungeonreward` rows** and **246 `firstrewarddata` rows**.  Rewards
   use the Sia/Phamise package:
   - Hard: +3,000 creature EXP, +10 player EXP;
   - Hell: +5,000 creature EXP, +20 player EXP;
   - mana minimum and maximum ×2;
   - milestone stages 4/8/12 (or Moon Island stage 3) double the Normal
     energy reward;
   - item-bearing stages keep Normal's item chance minus 11 (Hard) / 7
     (Hell) and use Balance Jade table 114;
   - every Hard/Hell stage has a 50-crystal first clear.

## Composition with permanent and optional transformations

On the server, the Ark fallback runs after `campaign_xp`, `campaign_gold`,
`no_equip_drops`, `gene_priority` and the other stage-table transforms, and
reads the Normal row at request time.  Every Hard/Hell reward row therefore
inherits:

- the ×10 XP values and the Ark difficulty EXP bonus in the same scale;
- the ×10 campaign gold/drop multiplier hooks, because their stage-prefix
  classifier matches the new Hard/Hell dungeon ids (`10`, `11`, `12`);
- the removal and redistribution of equipment drop weight (`no_equip_drops`),
  including the campaign-gold runtime drop hooks;
- the prioritized hero-gene weight (`gene_priority`).

The client side keeps the same reward rule with the base (×1) EXP bonus;
the server values are the authority for actual payouts.  Sia/Phamise and Ark are
composable in either feature combination: Ark chains in front of the three
Phamise fallback hooks and forwards every non-Ark id to the Phamise
dispatchers (or to stock when Phamise is disabled).

## Embedded-server fallback

No fixed server array was resized.  Instead, three small runtime fallbacks
fill the gap for Ark Hard/Hell:

- `is_installed_regular_dungeon_id` return site `0x8CD6C4`: accepts the Ark
  Hard/Hell ids by validating region/stage/difficulty; other ids fall through
  to stock or Phamise.
- `battle_reward_rule_for_cmd` lookup-miss site `0x8CEE88`: finds the Normal
  row in the existing 942-row table, writes a 140-byte synthesized row into
  reserved RW scratch at `0xBE6BC0`, applies the package above, and rejoins
  the stock copy path.
- `fwt_first_reward_data` lookup-miss site `0x981A44`: returns
  `{dg_id, 1, -1, 50, 255}` for Ark Hard/Hell and resumes stock.

All three dispatch routines live in an 816-byte unused demangler range
`0xB3ED94..0xB3F0C4` (`PointerType::printLeft`).  They are branch-installed
via tail branches and preserve the registers needed by the
stock/Phamise continuations (`w8`, `w9`, `w0`, `x19`, `x22`).  XP multiplier
and Phamise chaining variants are selected at build time from the feature
options; the inspector accepts every valid combination and verifies the
Phamise cave when a chained dispatcher is present.

## Verification

- `tests/test_ark_remediation.py` covers stage-id BCD encoding, energy
  milestones, reward packaging, the effective-rate curve for `-1` and mixed
  Normal rows, feature wiring, reference client round-trip and combined
  Sia/Phamise/Ark asset inspection.  The reference round-trip also asserts
  that no Hard/Hell Ark monster keeps a negative HP/AP rate.
- A Unicorn test maps the patched server ELF and executes all three Ark
  dispatchers for Hard/Hell, boss, Moon-Island and invalid/Phamise-fallback
  ids.  The reward test checks every output field against the transformed
  Normal row, including `no_equip_drops` (equipment weight 0) and the ×10
  campaign XP/gold composition.
- The build inspector checks 16.01's server and client halves independently.
  The full `--all` release APK reports 123 active feature reports with this
  feature and 03.32 (`multi_extraction_expanded`), and 122 without 03.32.
