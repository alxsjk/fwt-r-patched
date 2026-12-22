# Equipment sets — Mastery and Counter-attack flat-attribute inventory (issue #23)

Measured on the reference build (`0.682` offline v1574): `setitemtableenglish.unity3d`, `skilldataenglish.unity3d`, `skilleffecttableenglish.unity3d`, cross-checked against the other seven locales.

- **Scope**: flat set-effect rows of `_skillEffectType` 90 (Mastery), 83 (Counter-attack rate) and 85 (Counter-attack damage); all 27 rows are `_effectValueType` 4 (×10,000 points) and `_parameterKind` 255.
- **Result: 27 unique effect rows in 19 sets** (29 set/row references; row `152047700` is shared by three ★6 sets at the same tier). The earlier estimate of 17 sets in the #21 note was corrected by this full extraction.
- **Rule**: `new = current × 2 × star factor`, rounded up to the next multiple of 50 in display units. Star factor (issue #15): ★3/★4 0.60, ★5 0.75, ★6 1.00; Platinum and Soul Gear (no tier) 1.00. The ×2 multiplier matches the Defense / Crit rate / Dodge tier of issue #21.
- **Locales**: all eight locales ship the same 27 rows with identical values. No row is referenced by a non-set (monster/boss) skill, so no clones or skill repoints are needed.
- **Cap**: `152047652` (Super Ranger: Yellow 3pc Mastery) `_maxParameterValue` 1,000 -> **1,500**; every other row has `-1`.
- **Not included**: percentage Counter-attack damage rows (Iron Fist from the East 3pc 40%, Outer Space! 2pc 50%, `_effectValueType` 2); equipment base stats (`equiptable*`), random options (`randoptiontable*`) and all percentage rows.
- **Implementation**: feature `03.19` (`--equipment-mastery-counter-rebalance`, included in `--all`), `core/equipment_mastery_counter_rebalance.py`; shipped in release 2.5.73 (device validation pending).

## Mastery (×2) — 3 rows

| Set (group) / piece | Tier | Row | Type | Current | Rule result | New |
|---|---|---|---|---|---|---|
| Super Ranger: Yellow (1012) 3pc | ★5 | `152047652` | Mastery | 1,000 | 1,500 | **1,500** |
| Hot Hot Summer (2106) 2pc | ★5 | `153096311` | Mastery | 2,150 | 3,225 | **3,250** |
| Past-seeking Traveler (30002) 1pc | No tier | `26284034` | Mastery | 2,000 | 4,000 | **4,000** |

## Counter-attack rate (×2) — 13 rows

| Set (group) / piece | Tier | Row | Type | Current | Rule result | New |
|---|---|---|---|---|---|---|
| Iron Fist from the East (1102) 2pc · Lady's Luck (5127) 3pc · Alluring Sorceress (5136) 3pc | ★6 | `152047700` | Counter-attack rate | 5,000 | 10,000 | **10,000** |
| Dogged Recruit's Combat Equipment (1908) 2pc | ★3 | `152080405` | Counter-attack rate | 80 | 96 | **100** |
| Dogged Recruit's Combat Equipment (1908) 3pc | ★3 | `152080406` | Counter-attack rate | 120 | 144 | **150** |
| Dogged Soldier Combat Equipment (2908) 2pc | ★3 | `153128981` | Counter-attack rate | 100 | 120 | **150** |
| Dogged Soldier Combat Equipment (2908) 3pc | ★3 | `153128982` | Counter-attack rate | 150 | 180 | **200** |
| Outer Space! (3012) 3pc | ★5 | `154144805` | Counter-attack rate | 8,000 | 12,000 | **12,000** |
| Dogged Cadet Combat Equipment (3908) 2pc | ★3 | `154177557` | Counter-attack rate | 120 | 144 | **150** |
| Dogged Cadet Combat Equipment (3908) 3pc | ★3 | `154177558` | Counter-attack rate | 180 | 216 | **250** |
| Dogged Sergeant Combat Equipment (4908) 2pc | ★3 | `155226133` | Counter-attack rate | 140 | 168 | **200** |
| Dogged Sergeant Combat Equipment (4908) 3pc | ★3 | `155226134` | Counter-attack rate | 210 | 252 | **300** |
| Oblivious Past (5505) 3pc | ★6 | `156242019` | Counter-attack rate | -19,000 | -38,000 | **-38,000** |
| Dogged Officer Combat Equipment (5908) 2pc | ★3 | `156274709` | Counter-attack rate | 160 | 192 | **200** |
| Dogged Officer Combat Equipment (5908) 3pc | ★3 | `156274710` | Counter-attack rate | 240 | 288 | **300** |

## Counter-attack damage (×2) — 11 rows

| Set (group) / piece | Tier | Row | Type | Current | Rule result | New |
|---|---|---|---|---|---|---|
| Survival of the Fittest (1106) 3pc | ★4 | `152047716` | Counter-attack damage | 1,000 | 1,200 | **1,200** |
| Vengeful Recruit's Combat Equipment (1909) 2pc | ★3 | `152080407` | Counter-attack damage | 560 | 672 | **700** |
| Vengeful Recruit's Combat Equipment (1909) 3pc | ★3 | `152080408` | Counter-attack damage | 840 | 1,008 | **1,050** |
| Vengeful Soldier Combat Equipment (2909) 2pc | ★3 | `153128983` | Counter-attack damage | 580 | 696 | **700** |
| Vengeful Soldier Combat Equipment (2909) 3pc | ★3 | `153128984` | Counter-attack damage | 870 | 1,044 | **1,050** |
| Vengeful Cadet Combat Equipment (3909) 2pc | ★3 | `154177559` | Counter-attack damage | 660 | 792 | **800** |
| Vengeful Cadet Combat Equipment (3909) 3pc | ★3 | `154177560` | Counter-attack damage | 990 | 1,188 | **1,200** |
| Vengeful Sergeant Combat Equipment (4909) 2pc | ★3 | `155226135` | Counter-attack damage | 740 | 888 | **900** |
| Vengeful Sergeant Combat Equipment (4909) 3pc | ★3 | `155226136` | Counter-attack damage | 1,110 | 1,332 | **1,350** |
| Vengeful Officer Combat Equipment (5909) 2pc | ★3 | `156274711` | Counter-attack damage | 820 | 984 | **1,000** |
| Vengeful Officer Combat Equipment (5909) 3pc | ★3 | `156274712` | Counter-attack damage | 1,230 | 1,476 | **1,500** |

The New column applies the base-50 ceiling to the Rule result; for example Dogged Recruit 2pc 80 -> 96 -> 100, Hot Hot Summer 2pc Mastery 2,150 -> 3,225 -> 3,250 and Vengeful Recruit 2pc Counter damage 560 -> 672 -> 700.
