# Hero skills — flat-attribute rebalance inventory (issue #14)

Measured on the reference build (`0.682` offline v1574): `skilleffecttableenglish.unity3d`, `skilldataenglish.unity3d`, `creaturedataenglish.unity3d`, `creaturerebirth.unity3d`.

- **Roster**: 115 heroes from the `creaturerebirth` chains (1★–6★ ids), their `_skill0`–`_skill4` across every star grade, deduplicated per hero — 1,510 distinct `skilleffecttable` rows.
- **Criterion**: flat (fixed-number) bonuses only — `_effectValueType` 1 (raw number) or 4 (×10,000 points; Defense / Crit rate / Dodge / Hit rate). Percentage rows (`_effectValueType` 2) are excluded, including `FinalDamageUpByRateBuff` (68, Final Skill Power %); the flat Final Power row `FinalDamageUpBuff` (69) has no hero rows.
- **Rule**: new value = current × multiplier (hero skills have no star tier, so no tier factor). `_effectValueFactor` (per-level growth) scales by the same multiplier.
- **Rounding (agreed for build 2.5.73, issue #21 follow-up)**: the final patched value is rounded up in display units — to the next multiple of 50, except Flat MP and MP regen, which round up to the next multiple of 10. The New column below shows the raw multiplier result before this ceiling; #22 applies the ceiling in the `--hero-flat-rebalance` profile (2.5.76; now included in `--all`).
- **Shared**: the row is also referenced by a non-hero creature skill (monster/boss) and would need a cloned row there — 71 of 82 rows.

**Result: 53 heroes, 82 rows.**

| Family | Effect types | Multiplier | Rows | Heroes |
|---|---|---|---|---|
| Flat Attack (×25) | `APUpConst` (17), `APUpWithMovingConstBuff` (43), `APUpWithMovingConstUtility` (74), `StatUp` attack (`_parameterKind` 0, value type 1) | ×25 | 22 | 18 |
| Flat HP (×28) | `HPUpConst` (26), `StatUp` HP (`_parameterKind` 7) | ×28 | 10 | 9 |
| Flat Defense (×2) | `DRUpConst` (23), `StatUp` Defense (`_parameterKind` 3) | ×2 | 22 | 22 |
| Flat Crit rate (×2) | `CRUpConst` (15), `CRUpConstUtility` (70), `CRUpWithMovingConstBuff` (114), `StatUp` Crit rate (`_parameterKind` 4) | ×2 | 18 | 17 |
| Flat Dodge (×2) | `DGRUpConst` (29) | ×2 | 7 | 6 |
| Flat Hit rate (×1.5) | `HRUpConst` (80), `HRUpConstUtility` (81) | ×1.5 | 0 | 0 |
| Flat MP (×3) | `MPUpConst` (88) | ×3 | 1 | 1 |
| MP regen (×3) | `MotRecover` (47), `StatUp` MP recovery (`_parameterKind` 1) | ×3 | 2 | 2 |

## Flat Attack (×25) — 22 rows, 18 heroes

| Hero | Skill (id) | Row | Type | Current | New | Shared |
|---|---|---|---|---|---|---|
| Amora | Reaper Trap (1051009) | `18354291` | APUpConst | 200 | **5,000** | — |
| Angela | Hey, You! (1049666) | `18354214` | APUpConst | 300 | **7,500** | yes |
| Aran | Adrenaline Rush (1050465) | `18354276` | APUpConst | 100 | **2,500** | yes |
| Banshee | Bleak Footsteps (1050258) | `18354256` | APUpConst | 150 | **3,750** | yes |
| Dolores | Greed is Good (1049091) | `18354277` | APUpConst | 440 | **11,000** | yes |
| Elektra | Blessing (1049106) | `18354182` | APUpConst | 275 | **6,875** | yes |
| Evan | Dragon Soul (1050433) | `18354264` | APUpConst | 450 | **11,250** | yes |
| Gillan | Hero's Essence (1049603) | `18354210` | APUpConst | 950 | **23,750** | yes |
| Hella | Promotion (1049188) | `18354192` | APUpConst | 300 | **7,500** | yes |
| Jinyo | Black Tortoise's Energy (1052673) | `18354307` | APUpConst | 1,000 | **25,000** | yes |
| Lily | Nasty! (1049649) | `18354309` | APUpConst | 330 | **8,250** | yes |
| Mas | Hymn for Ares (1048867) | `18354209` | APUpConst | 150 | **3,750** | yes |
| Mercedes | Spikes Royale (1050419) | `18354262` | APUpConst | 700 | **17,500** | yes |
| Mercedes | Enlil’s Wrath (1050420) | `18354263` | APUpConst | 700 | **17,500** | yes |
| Mercedes | Updraft (1050417) | `18354292` | APUpConst | 800 | **20,000** | yes |
| Mercedes | Ishtar's Ring (1050421) | `18354293` | APUpConst | 700 | **17,500** | — |
| Merlin | Energy filling (1053185) | `18354433` | APUpConst | 1,250 | **31,250** | yes |
| Mu | Exorcism (1049909) | `22483031` | StatUp | 2,250 | **56,250** | yes |
| Phantom | Skill Management (1050401) | `18354258` | APUpConst | 800 | **20,000** | — |
| Phantom | Twilight (1050405) | `18354294` | APUpConst | 700 | **17,500** | — |
| Ria | Static Blast (1052931) | `18354432` | APUpConst | 2,400 | **60,000** | yes |
| Sonic Boom | Ninja Skill: Train Ninjutsu (1048835) | `21237761` | APUpWithMovingConstBuff | 240 | **6,000** | yes |

## Flat HP (×28) — 10 rows, 9 heroes

| Hero | Skill (id) | Row | Type | Current | New | Shared |
|---|---|---|---|---|---|---|
| Azrael | Advent (1049892) | `19337225` | HPUpConst | 6,600 | **184,800** | yes |
| Dojin | Mystify Fire (1052788) | `19337257` | HPUpConst | 6,000 | **168,000** | yes |
| Elektra | Blessing (1049106) | `19337219` | HPUpConst | 3,800 | **106,400** | yes |
| Hella | Archmage's Assistant (1049185) | `19337264` | HPUpConst | 15,000 | **420,000** | — |
| Lily | Nasty! (1049649) | `19337256` | HPUpConst | 1,650 | **46,200** | yes |
| Mu | Summon Spirit (1049905) | `22482947` | StatUp | 22,500 | **630,000** | yes |
| Pink Bean | Rally to me! (1051029) | `19337253` | HPUpConst | 10,000 | **280,000** | — |
| Poni | Phoenix Breath (1049635) | `19337232` | HPUpConst | 4,100 | **114,800** | yes |
| Valkyrie | Demolish (1050115) | `19337234` | HPUpConst | 3,500 | **98,000** | yes |
| Valkyrie | Demolish (1050115) | `19337235` | HPUpConst | 4,000 | **112,000** | yes |

## Flat Defense (×2) — 22 rows, 22 heroes

| Hero | Skill (id) | Row | Type | Current | New | Shared |
|---|---|---|---|---|---|---|
| Angela | Discipline of a King (1049665) | `19140633` | DRUpConst | 1,000.00 | **2,000.00** | yes |
| Bearman | Unchain the Bear (1049140) | `19140697` | DRUpConst | 1,500.00 | **3,000.00** | yes |
| Chris | Lagrangian Technique (1048597) | `19140740` | DRUpConst | 2,300.00 | **4,600.00** | — |
| Churyeok | Flow of the Universe (1050753) | `19140743` | DRUpConst | 1,500.00 | **3,000.00** | — |
| Dojin | Portable Cheats (1052789) | `22483208` | StatUp | 2,000.00 | **4,000.00** | — |
| Dolores | Greed is Good (1049091) | `19140745` | DRUpConst | 220.00 | **440.00** | yes |
| Evan | Dragon Soul (1050433) | `19140729` | DRUpConst | 300.00 | **600.00** | yes |
| Frankenstein | Dark Spear: Erosion (1049937) | `19140759` | DRUpConst | 750.00 | **1,500.00** | yes |
| Gillan | Doping (1049601) | `22482967` | StatUp | 3,000.00 | **6,000.00** | yes |
| Hella | Promotion (1049188) | `19140612` | DRUpConst | 2,000.00 | **4,000.00** | yes |
| Henry | Hawk Eye (1048979) | `22482952` | StatUp | 1,500.00 | **3,000.00** | yes |
| Ildo | Last Resort (1050644) | `22483008` | StatUp | 1,300.00 | **2,600.00** | yes |
| Lance | Chain Up (1049220) | `19140704` | DRUpConst | 1,000.00 | **2,000.00** | yes |
| Lucas | Woowaawwkk (1050385) | `19140723` | DRUpConst | 130.00 | **260.00** | yes |
| Mas | Hymn for Zephyrus (1048866) | `19140611` | DRUpConst | 1,500.00 | **3,000.00** | yes |
| Mu | Exorcism (1049909) | `22483032` | StatUp | 700.00 | **1,400.00** | yes |
| Nirvana | Nirvana's Power (1049748) | `19140631` | DRUpConst | 2,500 | **5,000** | yes |
| Poni | Phoenix Breath (1049635) | `22482999` | StatUp | 1,550.00 | **3,100.00** | yes |
| Raboff | Morale (1049122) | `19140708` | DRUpConst | 400.00 | **800.00** | yes |
| Raskreia | Ragnarok (1049986) | `22483000` | StatUp | 660.00 | **1,320.00** | yes |
| Shu-Shu | Heart Attack (1049475) | `19140626` | DRUpConst | 1,500.00 | **3,000.00** | yes |
| Tao | Winner Takes All (1049457) | `19140614` | DRUpConst | 1,500.00 | **3,000.00** | yes |

## Flat Crit rate (×2) — 18 rows, 17 heroes

| Hero | Skill (id) | Row | Type | Current | New | Shared |
|---|---|---|---|---|---|---|
| Cleo | Dreamer (1048915) | `18223111` | CRUpConst | 600.00 | **1,200.00** | yes |
| Fruel | Pierce of the Ancients (1049154) | `18223106` | CRUpConst | 500.00 | **1,000.00** | yes |
| Gillan | Hero's Essence (1049603) | `18223112` | CRUpConst | 600.00 | **1,200.00** | yes |
| Hongyeom | Vermillion Energy (1050625) | `18223168` | CRUpConst | 2,800.00 | **5,600.00** | yes |
| Jenny | Tainted Love (1048692) | `18223127` | CRUpConst | 4,000.00 | **8,000.00** | yes |
| Jin | Sharpness (1049425) | `22482964` | StatUp | 200.00 | **400.00** | yes |
| Jin | Cruelty (1049428) | `24186881` | CRUpConstUtility | 1,000.00 | **2,000.00** | yes |
| Klein | Berserker (1049233) | `18223139` | CRUpConst | 400.00 | **800.00** | yes |
| Lee | Invincible Lee (1048851) | `18223110` | CRUpConst | 500.00 | **1,000.00** | yes |
| Lena | Fan Service (1049857) | `18223107` | CRUpConst | 700.00 | **1,400.00** | yes |
| Momo | Berserk Momo (1049729) | `18223153` | CRUpConst | 700.00 | **1,400.00** | yes |
| Mu | Yin Yang & Five Elements (1049908) | `18223113` | CRUpConst | 1,500.00 | **3,000.00** | yes |
| Raboff | Morale (1049122) | `18223108` | CRUpConst | 500.00 | **1,000.00** | yes |
| Rage | Show Time (1048722) | `18223120` | CRUpConst | 500.00 | **1,000.00** | yes |
| Reina | Dog Eat Dog (1050147) | `18223144` | CRUpConst | 500.00 | **1,000.00** | yes |
| Ria | Static Blast (1052931) | `18223189` | CRUpConst | 1,500.00 | **3,000.00** | yes |
| Sonic Boom | Ninja Skill: Train Ninjutsu (1048835) | `35065857` | CRUpWithMovingConstBuff | 200.00 | **400.00** | yes |
| Tyche | Blessing (1052817) | `18223188` | CRUpConst | 1,500.00 | **3,000.00** | yes |

## Flat Dodge (×2) — 7 rows, 6 heroes

| Hero | Skill (id) | Row | Type | Current | New | Shared |
|---|---|---|---|---|---|---|
| Cat Sidhe | Wild Cry (1050497) | `19927060` | DGRUpConst | 600.00 | **1,200.00** | — |
| Cat Sidhe | Sharp Claw (1050498) | `19927062` | DGRUpConst | 250.00 | **500.00** | — |
| Ian | Multi-kill! (1048707) | `19927042` | DGRUpConst | 1,400.00 | **2,800.00** | yes |
| Jakyak | Magic of Hill Rabits (1056869) | `19927078` | DGRUpConst | 1,000.00 | **2,000.00** | yes |
| Lena | Shout (1049859) | `19927079` | DGRUpConst | 650.00 | **1,300.00** | yes |
| Persona | Elusive (1049715) | `19927049` | DGRUpConst | 5,000 | **10,000** | yes |
| Rage | Show Time (1048722) | `19927043` | DGRUpConst | 2,500 | **5,000** | yes |

## Flat MP (×3) — 1 rows, 1 heroes

| Hero | Skill (id) | Row | Type | Current | New | Shared |
|---|---|---|---|---|---|---|
| Belle | Goddess of War (1049681) | `25759747` | MPUpConst | 2 | **6** | yes |

## MP regen (×3) — 2 rows, 2 heroes

| Hero | Skill (id) | Row | Type | Current | New | Shared |
|---|---|---|---|---|---|---|
| Hella | Archmage's Assistant (1049185) | `21499905` | MotRecover | 5 | **15** | yes |
| Merlin | Energy filling (1053185) | `21499920` | MotRecover | 28 | **84** | yes |

## Not included (separate decision)

- Percentage rows (`_effectValueType` 2): `APUpRate` (58), `HPUpRate` (87), `FinalDamageUpByRateBuff` (68, Final Skill Power %), `StatUp` attack % (`_parameterKind` 12, 22 rows) — plus one odd `StatUp` `_parameterKind` 12 row with value type 1 (`18354434`, Lee *Kinetic Volley*, `0.5`, tooltip shows 50%), treated as a percentage too. `DRUpRate`/`HPUpRate` etc.
- Other flat-ish families outside the agreed list: `CriticalDamageUp` / `StatUp` Crit Damage (`_parameterKind` 10), `CARUpConst`/`CADRUpConst` (counter rate/damage), `StatUp` Mastery (`_parameterKind` 6), `StatUp` Movement (`_parameterKind` 2), `RecoverMana` (44, instant MP restore, not regen), `HealValueUpConst` (151), `Shield`.
- Non-hero creature skills (224 monster/boss skills carry these rows).


## 2.5.76 experimental profile

Feature 13.08 uses the documented ceilings for base values and positive caps. Growth is multiplied without ceiling. The Vietnamese table has a distinct original value and growth for 22482967. The original enemy skill bindings are preserved via 54 copies in each locale. See [the integration notes](PATCH_SPEC.md#hero-flat-bonuses-1308-issue-22).
