# Equipment set flat bonuses — rebalance inventory

Measured on the reference build (`0.682` offline v1574): `setitemtableenglish.unity3d` (set groups and their 2pc/3pc skills), `skilleffecttableenglish.unity3d`, `skilldataenglish.unity3d`, `equiptableenglish.unity3d` (slot and star of each set piece).

- **Scope**: every set in `setitemtable` whose set effect rows carry a flat bonus (Set, Platinum and Soul Gear groups).
- **Result: 268 sets, 404 rows.** ★ = star tier from the piece `_secretegrade` (1=★4, 2=★5, 3=★6, 0=★3); `Platinum` and `Soul Gear` sets have no `equiptable` star tier.
- **Rule**: new value = current × multiplier × star factor, with the star factor taken from the transcend rule measured in #15: ★3/★4 **0.60**, ★5 **0.75**, ★6 **1.00**; Platinum and Soul Gear 1.00 (no tier).
- **Rounding (2.5.73)**: every patched value and stacking cap is rounded up in display units after the multiplier × star factor — to the next multiple of 50, except Flat MP and MP regen, which round up to the next multiple of 10. The New column below lists the pre-rounding multiplier result; the final rounded values and the `03.17` / Echo Assassin exceptions are recorded in [PATCH_SPEC.md](PATCH_SPEC.md).
- **Values**: `_effectValueType` 1 raw, 4 = ×10,000 points (Defense / Crit rate / Dodge / Hit rate). Percentage rows (`_effectValueType` 2) are excluded — including `FinalDamageUpByRateBuff` (68).

| Family | Effect types | Multiplier | Rows | Sets |
|---|---|---|---|---|
| Flat Attack (×25) | `APUpConst`, `APUpWithMovingConstBuff` | ×25 | 94 | 86 |
| Flat HP (×28) | `HPUpConst` | ×28 | 59 | 52 |
| Flat Defense (×2) | `DRUpConst`, `StatUp` | ×2 | 64 | 55 |
| Flat Crit rate (×2) | `CRUpConst` | ×2 | 63 | 56 |
| Flat Dodge (×2) | `DGRUpConst` | ×2 | 40 | 31 |
| Flat Hit rate (×1.5) | `HRUpConst` | ×1.5 | 24 | 19 |
| Flat MP (×3) | `MPUpConst` | ×3 | 27 | 22 |
| MP regen (×3) | `MotRecover` | ×3 | 15 | 14 |
| Flat Final Power (×50) | `FinalDamageUpBuff` | ×50 | 18 | 18 |

## Flat Attack (×25) — 94 rows, 86 sets

| Set (group) | Piece | Tier | Row | Type | Current | New |
|---|---|---|---|---|---|---|
| Born Assassin (1002) | 2pc | ★5 | `151130113` | APUpConst | 634 | **11,887.50** |
| Cold-Hearted Sniper (1008) | 2pc | ★5 | `152309761` | APUpConst | 440 | **8,250** |
| I'm a Cat (1016) | 2pc | ★4 | `152047665` | APUpConst | 340 | **5,100** |
| Knight of the Dawn (1017) | 3pc | ★6 | `152047673` | APUpConst | 760 | **19,000** |
| Knight of the Dawn (1017) | 3pc | ★6 | `152047680` | APUpConst | 300 | **7,500** |
| Primitive Vital Force (1103) | 2pc | ★5 | `152047703` | APUpWithMovingConstBuff | 250 | **4,687.50** |
| Toxicologist (1104) | 2pc | ★4 | `152047705` | APUpConst | 450 | **6,750** |
| Torn Throne (1114) | 3pc | ★6 | `152047762` | APUpConst | 1,000 | **25,000** |
| Power of the Ancients (1503) | 2pc | ★5 | `152047683` | APUpConst | 320 | **6,000** |
| Here Comes the Super Rookie! (1504) | 3pc | ★4 | `152047686` | APUpConst | 370 | **5,550** |
| Blue Moonlight Season (1505) | 3pc | ★5 | `152080416` | APUpConst | 317 | **5,943.75** |
| Tenacious Recruit's Combat Equipment (1903) | 2pc | ★3 | `152080389` | APUpConst | 76 | **1,140** |
| Tenacious Recruit's Combat Equipment (1903) | 3pc | ★3 | `152080390` | APUpConst | 114 | **1,710** |
| Serial Killer (2001) | 2pc | ★4 | `153096193` | APUpConst | 601 | **9,015** |
| Super Ranger: Red (2003) | 2pc | ★5 | `153358337` | APUpConst | 200 | **3,750** |
| Lumen Hymn (2007) | 3pc | ★6 | `154341378` | APUpConst | 1,370 | **34,250** |
| Cave Chaser (2009) | 3pc | ★6 | `154603522` | APUpConst | 1,460 | **36,500** |
| Material Collector (2010) | 2pc | ★4 | `154669057` | APUpConst | 1,500 | **22,500** |
| Worst Slayer (2114) | 2pc | ★6 | `153096450` | APUpConst | 400 | **10,000** |
| Nephthys Adventurer (2501) | 3pc | ★4 | `153096246` | APUpConst | 350 | **5,250** |
| Tenacious Soldier Combat Equipment (2903) | 2pc | ★3 | `153128965` | APUpConst | 180 | **2,700** |
| Tenacious Soldier Combat Equipment (2903) | 3pc | ★3 | `153128966` | APUpConst | 271 | **4,065** |
| Black Crescent (3001) | 2pc | ★5 | `155193345` | APUpConst | 1,044 | **19,575** |
| Rebel Army Commander (3003) | 3pc | ★6 | `155521025` | APUpConst | 1,185 | **29,625** |
| Royal Family Assassin (3007) | 3pc | ★4 | `156438529` | APUpConst | 1,043 | **15,645** |
| Super Ranger: Pink (3008) | 3pc | ★5 | `156569601` | APUpConst | 782 | **14,662.50** |
| Nephthys Conqueror (3010) | 2pc | ★4 | `156766209` | APUpConst | 3,000 | **45,000** |
| Strategy Support System (3014) | 2pc | ★6 | `154144808` | APUpConst | 1,080 | **27,000** |
| Unbeatable Warlord (3015) | 3pc | ★5 | `154144818` | APUpConst | 3,129 | **58,668.75** |
| Mad Guitarist (3016) | 3pc | ★4 | `154144820` | APUpConst | 400 | **6,000** |
| I Perform the Surgery! (3017) | 3pc | ★6 | `154144853` | APUpConst | 2,568 | **64,200** |
| Death Bringer (3021) | 2pc | ★6 | `154144898` | APUpConst | 1,344 | **33,600** |
| Hail to the Lord! (3107) | 3pc | ★5 | `154145088` | APUpConst | 800 | **15,000** |
| Split Personality Crybaby Maid (3131) | 2pc | ★6 | `154145296` | APUpConst | 1,600 | **40,000** |
| Sweet and Scary Chocolate Warrior (3501) | 3pc | ★5 | `154144822` | APUpConst | 1,154 | **21,637.50** |
| Mad Scientist (3504) | 3pc | ★5 | `154144835` | APUpConst | 700 | **13,125** |
| Loyard's Star (3506) | 2pc | ★5 | `154144838` | APUpConst | 1,564 | **29,325** |
| Token of Return (3508) | 3pc | ★4 | `154144849` | APUpConst | 300 | **4,500** |
| Roar of Madness (3509) | 3pc | ★6 | `154144864` | APUpConst | 2,608 | **65,200** |
| Kneel (3510) | 2pc | ★6 | `154144865` | APUpConst | -1,000 | **-25,000** |
| Wild Lady (3511) | 2pc | ★6 | `154144869` | APUpConst | 2,318 | **57,950** |
| Irresistible Power (3513) | 3pc | ★6 | `154144885` | APUpConst | 2,510 | **62,750** |
| Irresistible Power (3513) | 3pc | ★6 | `154144886` | APUpConst | 1,010 | **25,250** |
| Diligent Secretary (3517) | 3pc | ★5 | `154144905` | APUpConst | 1,126 | **21,112.50** |
| Hero's Armament: Conqueror of Battlefield (3521) | 3pc | ★5 | `154145032` | APUpConst | 400 | **7,500** |
| Hero's Armament: Elf Queen (3523) | 2pc | ★6 | `154145026` | APUpConst | 1,344 | **33,600** |
| Warrior's Mindset (3801) | 3pc | ★5 | `154144822` | APUpConst | 1,154 | **21,637.50** |
| Tenacious Cadet Combat Equipment (3903) | 2pc | ★3 | `154177541` | APUpConst | 312 | **4,680** |
| Tenacious Cadet Combat Equipment (3903) | 3pc | ★3 | `154177542` | APUpConst | 470 | **7,050** |
| New Elian Kingdom Cavalry (4004) | 2pc | ★4 | `157683713` | APUpConst | 1,324 | **19,860** |
| Ancestor's Voice (4006) | 2pc | ★5 | `158339073` | APUpConst | 2,428 | **45,525** |
| Dragon Slayer (4015) | 3pc | ★5 | `155193392` | APUpConst | 2,870 | **53,812.50** |
| Forgotten Hitter No.4 (4017) | 3pc | ★6 | `155193408` | APUpConst | 2,818 | **70,450** |
| Forgotten Hitter No.4 (4017) | 3pc | ★6 | `155193409` | APUpConst | 1,082 | **27,050** |
| Devil Knight (4019) | 2pc | ★6 | `155193413` | APUpConst | 2,918 | **72,950** |
| Elemental Knight (4101) | 2pc | ★6 | `155193430` | APUpConst | 4,200 | **105,000** |
| Wisdom from the East (4102) | 3pc | ★6 | `155193440` | APUpConst | 2,100 | **52,500** |
| Explorer Captain (4105) | 2pc | ★4 | `155193446` | APUpConst | 900 | **13,500** |
| Early Archmage Training (4107) | 2pc | ★5 | `155193459` | APUpConst | 350 | **6,562.50** |
| Pioneer of Power (4114) | 2pc | ★6 | `155193480` | APUpConst | 2,742 | **68,550** |
| Commander of the Central Knights (4501) | 3pc | ★6 | `155193397` | APUpConst | 2,500 | **62,500** |
| Austere Noble (4502) | 3pc | ★5 | `155193399` | APUpConst | 2,400 | **45,000** |
| Winner's Proof (4504) | 3pc | ★5 | `159813664` | APUpConst | 611 | **11,456.25** |
| -1 (4801) | 3pc | ★5 | `159813664` | APUpConst | 611 | **11,456.25** |
| Tenacious Sergeant Combat Equipment (4903) | 2pc | ★3 | `155226117` | APUpConst | 486 | **7,290** |
| Tenacious Sergeant Combat Equipment (4903) | 3pc | ★3 | `155226118` | APUpConst | 728 | **10,920** |
| Legacy of the High Humans (5004) | 2pc | ★5 | `159780865` | APUpConst | 719 | **13,481.25** |
| Revelation of the Great Universe (5008) | 3pc | ★4 | `160763905` | APUpConst | 2,329 | **34,935** |
| God of Massacre (5009) | 2pc | ★6 | `160829441` | APUpConst | 7,190 | **179,750** |
| Mantra of Awakening (5013) | 3pc | ★4 | `156241958` | APUpConst | 900 | **13,500** |
| Klein's Secret Notebook (5014) | 2pc | ★6 | `156241960` | APUpConst | 5,992 | **149,800** |
| Shadow Ruler (5015) | 3pc | ★5 | `156241969` | APUpConst | 2,870 | **53,812.50** |
| Pirate of Pirates (5018) | 3pc | ★5 | `156241987` | APUpConst | 1,494 | **28,012.50** |
| Double Spy (5111) | 3pc | ★6 | `156242070` | APUpConst | 5,992 | **149,800** |
| Noble Kin (5112) | 3pc | ★6 | `156242176` | APUpConst | 4,350 | **108,750** |
| A Dragoon's Legacy (5123) | 2pc | ★6 | `156242176` | APUpConst | 4,350 | **108,750** |
| Lady's Luck (5127) | 2pc | ★6 | `154144898` | APUpConst | 1,344 | **33,600** |
| White Snake Vengeance (5128) | 2pc | ★6 | `156241969` | APUpConst | 2,870 | **71,750** |
| Little Medic (5134) | 3pc | ★6 | `156241969` | APUpConst | 2,870 | **71,750** |
| Alluring Sorceress (5136) | 2pc | ★6 | `154144898` | APUpConst | 1,344 | **33,600** |
| Golem's Core (5139) | 2pc | ★6 | `156242176` | APUpConst | 4,350 | **108,750** |
| Summer Rose (5142) | 3pc | ★6 | `155193397` | APUpConst | 2,500 | **62,500** |
| Short in Height, Tall in Heart (5502) | 3pc | ★5 | `156241976` | APUpConst | 3,210 | **60,187.50** |
| Traveler from the East (5504) | 3pc | ★4 | `156242004` | APUpConst | 1,092 | **16,380** |
| Oblivious Past (5505) | 2pc | ★6 | `156242007` | APUpConst | 3,082 | **77,050** |
| Changing Future (5507) | 3pc | ★6 | `156242017` | APUpConst | 780 | **19,500** |
| Rustic Punisher (5550) | 2pc | ★6 | `156274741` | APUpConst | 2,000 | **50,000** |
| Tenacious Officer Combat Equipment (5903) | 2pc | ★3 | `156274693` | APUpConst | 720 | **10,800** |
| Tenacious Officer Combat Equipment (5903) | 3pc | ★3 | `156274694` | APUpConst | 1,078 | **16,170** |
| Diva on Stage (30004) | 1pc | Soul Gear | `18354280` | APUpConst | 2,400 | **60,000** |
| Fire and Burst (30013) | 1pc | Soul Gear | `18354297` | APUpConst | 2,400 | **60,000** |
| Spooky's Bow-knot (30025) | 1pc | Soul Gear | `18354326` | APUpConst | 2,400 | **60,000** |
| Lynn’s Fan (30027) | 1pc | Soul Gear | `18354328` | APUpConst | 2,400 | **60,000** |
| Rattling Clockwork (30030) | 1pc | Soul Gear | `18354329` | APUpConst | 2,400 | **60,000** |

## Flat HP (×28) — 59 rows, 52 sets

| Set (group) | Piece | Tier | Row | Type | Current | New |
|---|---|---|---|---|---|---|
| Savage Token (1001) | 2pc | ★5 | `150999041` | HPUpConst | 1,573 | **33,033** |
| Crusader's Path (1003) | 2pc | ★6 | `151261185` | HPUpConst | 2,904 | **81,312** |
| Transform! Magic Girl! (1015) | 2pc | ★5 | `152047657` | HPUpConst | 2,270 | **47,670** |
| Thank-you Letter (1506) | 2pc | ★5 | `152080417` | HPUpConst | 1,452 | **30,492** |
| Spirited Recruit's Combat Equipment (1901) | 2pc | ★3 | `152080385` | HPUpConst | 290 | **4,872** |
| Spirited Recruit's Combat Equipment (1901) | 3pc | ★3 | `152080386` | HPUpConst | 436 | **7,324.80** |
| Legion Banner (2006) | 3pc | ★5 | `154210305` | HPUpConst | 1,870 | **39,270** |
| Material Collector (2010) | 3pc | ★4 | `154734593` | HPUpConst | 5,620 | **94,416** |
| Taunting Busybody (2014) | 2pc | ★6 | `153096278` | HPUpConst | 3,510 | **98,280** |
| Coocoo Ranger: Red! (2018) | 3pc | ★5 | `153096263` | HPUpConst | 2,820 | **59,220** |
| Coocoo Ranger: Red! (2018) | 3pc | ★5 | `153096264` | HPUpConst | 687 | **14,427** |
| Worst Slayer (2114) | 3pc | ★6 | `153096451` | HPUpConst | 600 | **16,800** |
| Red-light District Prince (2115) | 3pc | ★6 | `153096454` | HPUpConst | 6,000 | **168,000** |
| Nephthys Adventurer (2501) | 2pc | ★4 | `153096245` | HPUpConst | 1,460 | **24,528** |
| Spirited Soldier Combat Equipment (2901) | 2pc | ★3 | `153128961` | HPUpConst | 702 | **11,793.60** |
| Spirited Soldier Combat Equipment (2901) | 3pc | ★3 | `153128962` | HPUpConst | 1,055 | **17,724** |
| Rebel Army Commander (3003) | 2pc | ★6 | `155455489` | HPUpConst | 4,060 | **113,680** |
| High Human Guardian (3011) | 2pc | ★6 | `154144920` | HPUpConst | 6,040 | **169,120** |
| Guard of Determination (3146) | 2pc | ★6 | `153096456` | HPUpConst | 8,000 | **224,000** |
| God's Judgment (3503) | 3pc | ★5 | `154144833` | HPUpConst | 6,100 | **128,100** |
| Heir of Flesh and Blood (3507) | 3pc | ★5 | `154144841` | HPUpConst | 1,500 | **31,500** |
| Wild Lady (3511) | 3pc | ★6 | `154144870` | HPUpConst | 9,710 | **271,880** |
| Separation Anxiety (3514) | 3pc | ★5 | `155193428` | HPUpConst | 3,824 | **80,304** |
| Hero's Armament: Conqueror of Battlefield (3521) | 2pc | ★5 | `154145031` | HPUpConst | 6,000 | **126,000** |
| Hero's Armament: Dragon Master (3522) | 2pc | ★5 | `154145024` | HPUpConst | 2,030 | **42,630** |
| Magic Knight's Class (3803) | 3pc | ★5 | `154145049` | HPUpConst | 1,500 | **31,500** |
| Spirited Cadet Combat Equipment (3901) | 2pc | ★3 | `154177537` | HPUpConst | 1,225 | **20,580** |
| Spirited Cadet Combat Equipment (3901) | 3pc | ★3 | `154177538` | HPUpConst | 1,838 | **30,878.40** |
| Crusader's Light (4003) | 3pc | ★5 | `157618177` | HPUpConst | 3,100 | **65,100** |
| Pathfinder (4008) | 3pc | ★6 | `158666753` | HPUpConst | 19,040 | **533,120** |
| Undaunted Fighter (4009) | 2pc | ★5 | `158732289` | HPUpConst | 4,758 | **99,918** |
| Dimension Conqueror (4010) | 2pc | ★4 | `158863361` | HPUpConst | 7,137 | **119,901.60** |
| Dimension Conqueror (4010) | 3pc | ★4 | `158928897` | HPUpConst | 4,520 | **75,936** |
| Defender of the Earth (4014) | 2pc | ★6 | `155193383` | HPUpConst | 18,000 | **504,000** |
| Iron Fortress (4020) | 2pc | ★5 | `155193415` | HPUpConst | 7,930 | **166,530** |
| Elemental Knight (4101) | 3pc | ★6 | `155193431` | HPUpConst | 10,150 | **284,200** |
| Defeated Ruler (4506) | 3pc | ★5 | `155193426` | HPUpConst | 7,800 | **163,800** |
| Spirited Sergeant Combat Equipment (4901) | 2pc | ★3 | `155226113` | HPUpConst | 1,904 | **31,987.20** |
| Spirited Sergeant Combat Equipment (4901) | 3pc | ★3 | `155226114` | HPUpConst | 2,854 | **47,947.20** |
| Eldrika's Trinity (5003) | 3pc | ★6 | `159715329` | HPUpConst | 32,056 | **897,568** |
| White Knight's Oath (5005) | 3pc | ★4 | `159977473` | HPUpConst | 4,016 | **67,468.80** |
| Angel Knight (5017) | 2pc | ★6 | `156241977` | HPUpConst | 21,480 | **601,440** |
| Pirate of Pirates (5018) | 3pc | ★5 | `156241986` | HPUpConst | 5,831 | **122,451** |
| Calm Guide (5019) | 2pc | ★5 | `156241988` | HPUpConst | 11,680 | **245,280** |
| Black Dragon's Armament IV (5105) | 2pc | ★5 | `156242037` | HPUpConst | 3,250 | **68,250** |
| Christmas Wonder (5122) | 2pc | ★6 | `156274690` | HPUpConst | 4,226 | **118,328** |
| A Bard's Tale (5132) | 2pc | ★6 | `154144870` | HPUpConst | 9,710 | **271,880** |
| Nature's Wrath (5133) | 2pc | ★6 | `158928897` | HPUpConst | 4,520 | **126,560** |
| Oblivious Past (5505) | 2pc | ★6 | `156242006` | HPUpConst | 15,800 | **442,400** |
| Gentle Gentleman (5552) | 3pc | ★6 | `156274752` | HPUpConst | 8,900 | **249,200** |
| Spirited Officer Combat Equipment (5901) | 2pc | ★3 | `156274689` | HPUpConst | 2,818 | **47,342.40** |
| Spirited Officer Combat Equipment (5901) | 3pc | ★3 | `156274690` | HPUpConst | 4,226 | **70,996.80** |
| Platinum Effect (10107) | 1pc | Platinum | `134221847` | HPUpConst | 484 | **13,552** |
| Platinum Effect (10207) | 1pc | Platinum | `134221863` | HPUpConst | 1,018 | **28,504** |
| Platinum Effect (10307) | 1pc | Platinum | `134221879` | HPUpConst | 1,544 | **43,232** |
| Platinum Effect (10407) | 1pc | Platinum | `134221895` | HPUpConst | 2,085 | **58,380** |
| Platinum Effect (10507) | 1pc | Platinum | `134221911` | HPUpConst | 2,684 | **75,152** |
| Forgotten Hero Eunwol (30020) | 1pc | Soul Gear | `19337255` | HPUpConst | 10,000 | **280,000** |
| Sword Energy (30036) | 1pc | Soul Gear | `19342425` | HPUpConst | 20,000 | **560,000** |

## Flat Defense (×2) — 64 rows, 55 sets

| Set (group) | Piece | Tier | Row | Type | Current | New |
|---|---|---|---|---|---|---|
| Crusader's Path (1003) | 3pc | ★6 | `152047687` | StatUp | 600.00 | **1,200.00** |
| Battlefield Healer (1007) | 2pc | ★4 | `152178689` | StatUp | 1,000.00 | **1,200.00** |
| Slime King's Dignity (1011) | 2pc | ★6 | `152047649` | StatUp | 1,000.00 | **2,000.00** |
| Here comes the gnome! (1013) | 2pc | ★4 | `152047653` | StatUp | 250.00 | **300.00** |
| Spirit of Cold Steel (1018) | 2pc | ★5 | `152047681` | StatUp | 600.00 | **900.00** |
| Survival of the Fittest (1106) | 2pc | ★4 | `152047715` | StatUp | 700.00 | **840.00** |
| Power of the Ancients (1503) | 3pc | ★5 | `152047684` | StatUp | 750.00 | **1,125.00** |
| Here Comes the Super Rookie! (1504) | 2pc | ★4 | `152047685` | StatUp | 700.00 | **840.00** |
| Solid Recruit's Combat Equipment (1904) | 2pc | ★3 | `152080391` | StatUp | 240.00 | **288.00** |
| Solid Recruit's Combat Equipment (1904) | 3pc | ★3 | `152080392` | StatUp | 360.00 | **432.00** |
| The Lab Demon (2011) | 3pc | ★6 | `153096277` | StatUp | 800.00 | **1,600.00** |
| Taunting Busybody (2014) | 3pc | ★6 | `153096233` | StatUp | 400.00 | **800.00** |
| Taunting Busybody (2014) | 3pc | ★6 | `153096279` | StatUp | 800.00 | **1,600.00** |
| Coocoo Ranger: Red! (2018) | 2pc | ★5 | `153096261` | StatUp | 700.00 | **1,050.00** |
| Coocoo Ranger: Red! (2018) | 2pc | ★5 | `153096262` | StatUp | 150.00 | **225.00** |
| Super Ranger: Green (2020) | 2pc | ★5 | `153096265` | StatUp | 1,500.00 | **2,250.00** |
| Skilled Martial Artist (2503) | 2pc | ★5 | `153096249` | StatUp | 1,000.00 | **1,500.00** |
| Pumpkin Ghost Step (2505) | 2pc | ★4 | `153096275` | StatUp | 600.00 | **720.00** |
| Solid Soldier Combat Equipment (2904) | 2pc | ★3 | `153128967` | StatUp | 280.00 | **336.00** |
| Solid Soldier Combat Equipment (2904) | 3pc | ★3 | `153128968` | StatUp | 420.00 | **504.00** |
| Tiger Claw Tribe Guardian (3004) | 2pc | ★4 | `155586561` | StatUp | 1,500.00 | **1,800.00** |
| Strategy Support System (3014) | 3pc | ★6 | `154144921` | StatUp | 1,000.00 | **2,000.00** |
| Coocoo Rangers, Go! (3106) | 2pc | ★6 | `154145077` | StatUp | 1,500.00 | **3,000.00** |
| Endless Training (3113) | 2pc | ★6 | `154145113` | StatUp | 1,100.00 | **2,200.00** |
| Charging Girl in Love (3116) | 3pc | ★6 | `154145141` | StatUp | 2,000.00 | **4,000.00** |
| Fair Play (3120) | 2pc | ★5 | `154145156` | StatUp | 2,000.00 | **3,000.00** |
| Heir of Flesh and Blood (3507) | 2pc | ★5 | `154144840` | StatUp | 450.00 | **675.00** |
| Roar of Madness (3509) | 3pc | ★6 | `154144857` | StatUp | 1,500.00 | **3,000.00** |
| Reluctant Sparring Partner (3518) | 2pc | ★5 | `154144912` | StatUp | 1,100.00 | **1,650.00** |
| Magic Knight's Class (3803) | 2pc | ★5 | `154145048` | StatUp | 450.00 | **675.00** |
| Solid Cadet Combat Equipment (3904) | 2pc | ★3 | `154177543` | StatUp | 320.00 | **384.00** |
| Solid Cadet Combat Equipment (3904) | 3pc | ★3 | `154177544` | StatUp | 480.00 | **576.00** |
| Super Ranger: Black (4002) | 2pc | ★4 | `157421569` | StatUp | 1,200.00 | **1,440.00** |
| Defender of the Earth (4014) | 3pc | ★6 | `155193384` | StatUp | 2,050.00 | **4,100.00** |
| Brushing Wind (4018) | 2pc | ★5 | `155193410` | StatUp | 1,500.00 | **2,250.00** |
| Black Dragon's Armament III (4106) | 2pc | ★3 | `155193448` | StatUp | 350.00 | **420.00** |
| Black Dragon's Armament III (4106) | 3pc | ★3 | `155193449` | StatUp | 450.00 | **540.00** |
| Peace of Mind (4113) | 2pc | ★6 | `155193478` | StatUp | 1,000.00 | **2,000.00** |
| Pioneer of Power (4114) | 2pc | ★6 | `155193481` | StatUp | 1,435.00 | **2,870.00** |
| Commander of the Central Knights (4501) | 2pc | ★6 | `155193396` | StatUp | 1,100.00 | **2,200.00** |
| Phoenix's Apostle (4503) | 2pc | ★4 | `156241992` | StatUp | 700.00 | **840.00** |
| Phoenix's Apostle (4503) | 2pc | ★4 | `156241993` | StatUp | 800.00 | **960.00** |
| Dragon's Collection (4505) | 2pc | ★5 | `155193417` | StatUp | 1,100.00 | **1,650.00** |
| Solid Sergeant Combat Equipment (4904) | 2pc | ★3 | `155226119` | StatUp | 360.00 | **432.00** |
| Solid Sergeant Combat Equipment (4904) | 3pc | ★3 | `155226120` | StatUp | 540.00 | **648.00** |
| Shadow Ruler (5015) | 2pc | ★5 | `156241968` | StatUp | 2,000.00 | **3,000.00** |
| Pirate of Pirates (5018) | 2pc | ★5 | `156241985` | StatUp | 1,200.00 | **1,800.00** |
| Part-time Lifeguard (5107) | 2pc | ★5 | `156242053` | StatUp | 1,000.00 | **1,500.00** |
| Double Spy (5111) | 2pc | ★6 | `156242069` | StatUp | 3,112.00 | **6,224.00** |
| Holiday Miracle (5120) | 3pc | ★6 | `156242008` | StatUp | 2,000.00 | **4,000.00** |
| Nature's Wrath (5133) | 3pc | ★6 | `156241968` | StatUp | 2,000.00 | **4,000.00** |
| Summer Rose (5142) | 2pc | ★6 | `155193396` | StatUp | 1,100.00 | **2,200.00** |
| I'm a Team Player (5503) | 2pc | ★4 | `156274722` | StatUp | 900.00 | **1,080.00** |
| Progressive Present (5506) | 2pc | ★6 | `156242008` | StatUp | 2,000.00 | **4,000.00** |
| Echo Assassin (5551) | 3pc | ★6 | `156274756` | StatUp | 0.15 | **0.30** |
| Gentle Gentleman (5552) | 2pc | ★6 | `156274745` | StatUp | 1,500.00 | **3,000.00** |
| Solid Officer Combat Equipment (5904) | 2pc | ★3 | `156274695` | StatUp | 400.00 | **480.00** |
| Solid Officer Combat Equipment (5904) | 3pc | ★3 | `156274696` | StatUp | 600.00 | **720.00** |
| Platinum Effect (10108) | 1pc | Platinum | `134221848` | StatUp | 180.00 | **360.00** |
| Platinum Effect (10208) | 1pc | Platinum | `134221864` | StatUp | 225.00 | **450.00** |
| Platinum Effect (10308) | 1pc | Platinum | `134221880` | StatUp | 270.00 | **540.00** |
| Platinum Effect (10408) | 1pc | Platinum | `134221896` | StatUp | 315.00 | **630.00** |
| Platinum Effect (10508) | 1pc | Platinum | `134221912` | StatUp | 360.00 | **720.00** |
| Banshee's Bow-knot (30026) | 1pc | Soul Gear | `19140888` | DRUpConst | 2,400.00 | **4,800.00** |

## Flat Crit rate (×2) — 63 rows, 56 sets

| Set (group) | Piece | Tier | Row | Type | Current | New |
|---|---|---|---|---|---|---|
| Born Assassin (1002) | 3pc | ★5 | `151195649` | CRUpConst | 800.00 | **1,200.00** |
| Knight of the Dawn (1017) | 2pc | ★6 | `152047671` | CRUpConst | 800.00 | **1,600.00** |
| Knight of the Dawn (1017) | 2pc | ★6 | `152047672` | CRUpConst | 150.00 | **300.00** |
| Lonesome Sniper (1111) | 3pc | ★6 | `152047746` | CRUpConst | 800.00 | **1,600.00** |
| Keen Recruit's Combat Equipment (1905) | 2pc | ★3 | `152080393` | CRUpConst | 160.00 | **192.00** |
| Keen Recruit's Combat Equipment (1905) | 3pc | ★3 | `152080400` | CRUpConst | 240.00 | **288.00** |
| Serial Killer (2001) | 3pc | ★4 | `153161729` | CRUpConst | 800.00 | **960.00** |
| Time for Your Shot! (2017) | 2pc | ★6 | `153096259` | CRUpConst | 900.00 | **1,800.00** |
| Western Cowboy (2024) | 2pc | ★6 | `153101569` | CRUpConst | 3,000.00 | **6,000.00** |
| Skilled Martial Artist (2503) | 3pc | ★5 | `153096256` | CRUpConst | 1,000.00 | **1,500.00** |
| Keen Soldier Combat Equipment (2905) | 2pc | ★3 | `153128969` | CRUpConst | 200.00 | **240.00** |
| Keen Soldier Combat Equipment (2905) | 3pc | ★3 | `153128976` | CRUpConst | 300.00 | **360.00** |
| Royal Family Assassin (3007) | 2pc | ★4 | `156372993` | CRUpConst | 700.00 | **840.00** |
| Nephthys Conqueror (3010) | 3pc | ★4 | `156831745` | CRUpConst | 2,500 | **3,000** |
| Shadow Corps (3013) | 2pc | ★4 | `154144806` | CRUpConst | 200.00 | **240.00** |
| Mad Guitarist (3016) | 2pc | ★4 | `154144819` | CRUpConst | 250.00 | **300.00** |
| Death Bringer (3021) | 2pc | ★6 | `154144899` | CRUpConst | 600.00 | **1,200.00** |
| White Tiger's Pride (3112) | 3pc | ★6 | `154145112` | CRUpConst | 1,200.00 | **2,400.00** |
| Take Care of Summer (3118) | 2pc | ★5 | `154145145` | CRUpConst | 800.00 | **1,200.00** |
| Ruler's Style (3136) | 2pc | ★6 | `154145328` | CRUpConst | -2,000.00 | **-4,000.00** |
| Sweet and Scary Chocolate Warrior (3501) | 2pc | ★5 | `154144821` | CRUpConst | 760.00 | **1,140.00** |
| Arrogant Pureblood (3502) | 2pc | ★6 | `154144823` | CRUpConst | 1,100.00 | **2,200.00** |
| Vivid Claw Mark (3505) | 2pc | ★5 | `154144836` | CRUpConst | 900.00 | **1,350.00** |
| Token of Return (3508) | 2pc | ★4 | `154144848` | CRUpConst | 200.00 | **240.00** |
| Roar of Madness (3509) | 2pc | ★6 | `154144856` | CRUpConst | 180.00 | **360.00** |
| Song of Death (3515) | 2pc | ★6 | `154144887` | CRUpConst | 230 | **460** |
| Wanted Reaper (3519) | 2pc | ★6 | `154144915` | CRUpConst | 200.00 | **400.00** |
| Hero of Ikaruga (3520) | 2pc | ★6 | `154144917` | CRUpConst | 1,400.00 | **2,800.00** |
| Hero's Armament: A Light in the Darkness (3525) | 2pc | ★6 | `154145033` | CRUpConst | -800.00 | **-1,600.00** |
| Hero's Armament: The Forgotten One (3526) | 3pc | ★6 | `154145044` | CRUpConst | 1,000.00 | **2,000.00** |
| Warrior's Mindset (3801) | 2pc | ★5 | `154144821` | CRUpConst | 760.00 | **1,140.00** |
| Keen Cadet Combat Equipment (3905) | 2pc | ★3 | `154177545` | CRUpConst | 240.00 | **288.00** |
| Keen Cadet Combat Equipment (3905) | 3pc | ★3 | `154177552` | CRUpConst | 360.00 | **432.00** |
| Persona's Trick (4001) | 3pc | ★4 | `157356033` | CRUpConst | 900.00 | **1,080.00** |
| Forgotten Hitter No.4 (4017) | 2pc | ★6 | `155193400` | CRUpConst | 1,000.00 | **2,000.00** |
| Forgotten Hitter No.4 (4017) | 2pc | ★6 | `155193401` | CRUpConst | 300.00 | **600.00** |
| Defeated Ruler (4506) | 2pc | ★5 | `155193425` | CRUpConst | 1,000.00 | **1,500.00** |
| Keen Sergeant Combat Equipment (4905) | 2pc | ★3 | `155226121` | CRUpConst | 280.00 | **336.00** |
| Keen Sergeant Combat Equipment (4905) | 3pc | ★3 | `155226128` | CRUpConst | 420.00 | **504.00** |
| Die to Live (5002) | 3pc | ★5 | `159584257` | CRUpConst | 2,500 | **3,750** |
| Sione's Ominous Prophecy (5006) | 3pc | ★4 | `160501761` | CRUpConst | 1,100.00 | **1,320.00** |
| God of Massacre (5009) | 3pc | ★6 | `160894977` | CRUpConst | 1,300.00 | **2,600.00** |
| Calm Guide (5019) | 3pc | ★5 | `156241989` | CRUpConst | -800.00 | **-1,200.00** |
| Magical Marksman (5020) | 2pc | ★6 | `156241990` | CRUpConst | 1,200.00 | **2,400.00** |
| Black Dragon's Armament IV (5105) | 3pc | ★5 | `156242038` | CRUpConst | 650.00 | **975.00** |
| Anonymous Sniper (5106) | 2pc | ★4 | `156242039` | CRUpConst | 800.00 | **960.00** |
| Christmas Elf on Vacation (5121) | 3pc | ★6 | `156241990` | CRUpConst | 1,200.00 | **2,400.00** |
| Technomagic Gear (5125) | 3pc | ★6 | `160894978` | CRUpConst | 1,300.00 | **2,600.00** |
| Lady's Luck (5127) | 2pc | ★6 | `154144899` | CRUpConst | 600.00 | **1,200.00** |
| Black Magician Girl (5135) | 3pc | ★6 | `160894978` | CRUpConst | 1,300.00 | **2,600.00** |
| Alluring Sorceress (5136) | 2pc | ★6 | `154144899` | CRUpConst | 600.00 | **1,200.00** |
| Savage Roar (5140) | 2pc | ★6 | `156241990` | CRUpConst | 1,200.00 | **2,400.00** |
| Short in Height, Tall in Heart (5502) | 2pc | ★5 | `156241975` | CRUpConst | 1,100.00 | **1,650.00** |
| Firmament (5509) | 2pc | ★6 | `156274728` | CRUpConst | 480.00 | **960.00** |
| Rustic Punisher (5550) | 3pc | ★6 | `156274742` | CRUpConst | 1,500.00 | **3,000.00** |
| Keen Officer Combat Equipment (5905) | 2pc | ★3 | `156274697` | CRUpConst | 320.00 | **384.00** |
| Keen Officer Combat Equipment (5905) | 3pc | ★3 | `156274704` | CRUpConst | 480.00 | **576.00** |
| Platinum Effect (10106) | 1pc | Platinum | `134221846` | CRUpConst | 198.00 | **396.00** |
| Platinum Effect (10206) | 1pc | Platinum | `134221862` | CRUpConst | 217.00 | **434.00** |
| Platinum Effect (10306) | 1pc | Platinum | `134221878` | CRUpConst | 241 | **482** |
| Platinum Effect (10406) | 1pc | Platinum | `134221894` | CRUpConst | 271.00 | **542.00** |
| Platinum Effect (10506) | 1pc | Platinum | `134221910` | CRUpConst | 306.00 | **612.00** |
| Filles Fatales (20006) | 2pc | Soul Gear | `18223174` | CRUpConst | 500.00 | **1,000.00** |

## Flat Dodge (×2) — 40 rows, 31 sets

| Set (group) | Piece | Tier | Row | Type | Current | New |
|---|---|---|---|---|---|---|
| Super Ranger: Yellow (1012) | 2pc | ★5 | `152047651` | DGRUpConst | 700.00 | **1,050.00** |
| Death Blow (1014) | 2pc | ★6 | `152047655` | DGRUpConst | 900.00 | **1,800.00** |
| I'm a Cat (1016) | 3pc | ★4 | `152047666` | DGRUpConst | 600.00 | **720.00** |
| Agile Recruit's Combat Equipment (1906) | 2pc | ★3 | `152080401` | DGRUpConst | 160.00 | **192.00** |
| Agile Recruit's Combat Equipment (1906) | 3pc | ★3 | `152080402` | DGRUpConst | 240.00 | **288.00** |
| Frenzy Token (2004) | 3pc | ★6 | `153554946` | DGRUpConst | 850.00 | **1,700.00** |
| Black Dragon's Armament II (2105) | 2pc | ★4 | `153096308` | DGRUpConst | 900.00 | **1,080.00** |
| Redemption of Darkness (2108) | 2pc | ★5 | `153096324` | DGRUpConst | 1,000.00 | **1,500.00** |
| Agile Soldier Combat Equipment (2906) | 2pc | ★3 | `153128977` | DGRUpConst | 200.00 | **240.00** |
| Agile Soldier Combat Equipment (2906) | 3pc | ★3 | `153128978` | DGRUpConst | 300.00 | **360.00** |
| Wilderness Desperado (3002) | 3pc | ★5 | `155389953` | DGRUpConst | 2,500 | **3,750** |
| Tiger Claw Tribe Guardian (3004) | 3pc | ★4 | `155652097` | DGRUpConst | 1,500.00 | **1,800.00** |
| Unbeatable Warlord (3015) | 2pc | ★5 | `154144817` | DGRUpConst | 1,100.00 | **1,650.00** |
| Legendary Ranger (3018) | 2pc | ★5 | `154144854` | DGRUpConst | 2,000.00 | **3,000.00** |
| Soul of the Wasteland (3119) | 2pc | ★4 | `154145153` | DGRUpConst | 1,600.00 | **1,920.00** |
| Loyard's Star (3506) | 3pc | ★5 | `154144839` | DGRUpConst | 900.00 | **1,350.00** |
| Irresistible Power (3513) | 2pc | ★6 | `154144881` | DGRUpConst | 800.00 | **1,600.00** |
| Irresistible Power (3513) | 2pc | ★6 | `154144882` | DGRUpConst | 800.00 | **1,600.00** |
| Irresistible Power (3513) | 2pc | ★6 | `154144883` | DGRUpConst | 800.00 | **1,600.00** |
| Irresistible Power (3513) | 2pc | ★6 | `154144884` | DGRUpConst | 800.00 | **1,600.00** |
| Cat Sidhe Got You! (3802) | 3pc | ★6 | `154145047` | DGRUpConst | 1,600.00 | **3,200.00** |
| Agile Cadet Combat Equipment (3906) | 2pc | ★3 | `154177553` | DGRUpConst | 240.00 | **288.00** |
| Agile Cadet Combat Equipment (3906) | 3pc | ★3 | `154177554` | DGRUpConst | 360.00 | **432.00** |
| Ghost Step (4007) | 3pc | ★6 | `158535681` | DGRUpConst | 8,000.00 | **16,000.00** |
| Ninja Attack (4013) | 2pc | ★4 | `155193381` | DGRUpConst | 1,000.00 | **1,200.00** |
| Shoes That Escaped the Rack (4117) | 2pc | ★6 | `155193600` | DGRUpConst | 7,000.00 | **14,000.00** |
| Phoenix's Apostle (4503) | 3pc | ★4 | `156242000` | DGRUpConst | 700.00 | **840.00** |
| Phoenix's Apostle (4503) | 3pc | ★4 | `156242001` | DGRUpConst | 1,000.00 | **1,200.00** |
| Winner's Proof (4504) | 2pc | ★5 | `156274713` | DGRUpConst | 1,000.00 | **1,500.00** |
| -1 (4801) | 2pc | ★5 | `156274713` | DGRUpConst | 1,000.00 | **1,500.00** |
| Agile Sergeant Combat Equipment (4906) | 2pc | ★3 | `155226129` | DGRUpConst | 280.00 | **336.00** |
| Agile Sergeant Combat Equipment (4906) | 3pc | ★3 | `155226130` | DGRUpConst | 420.00 | **504.00** |
| Echo Assassin (5551) | 3pc | ★6 | `156274744` | DGRUpConst | 1,300.00 | **2,600.00** |
| Agile Officer Combat Equipment (5906) | 2pc | ★3 | `156274705` | DGRUpConst | 320.00 | **384.00** |
| Agile Officer Combat Equipment (5906) | 3pc | ★3 | `156274706` | DGRUpConst | 480.00 | **576.00** |
| Platinum Effect (10104) | 1pc | Platinum | `134221844` | DGRUpConst | 99 | **198.00** |
| Platinum Effect (10204) | 1pc | Platinum | `134221860` | DGRUpConst | 108.00 | **216.00** |
| Platinum Effect (10304) | 1pc | Platinum | `134221876` | DGRUpConst | 120.00 | **240.00** |
| Platinum Effect (10404) | 1pc | Platinum | `134221892` | DGRUpConst | 135.00 | **270.00** |
| Platinum Effect (10504) | 1pc | Platinum | `134221908` | DGRUpConst | 153 | **306.00** |

## Flat Hit rate (×1.5) — 24 rows, 19 sets

| Set (group) | Piece | Tier | Row | Type | Current | New |
|---|---|---|---|---|---|---|
| Lista Blizzard (1009) | 2pc | ★4 | `152440833` | HRUpConst | 600.00 | **540.00** |
| Girgas Sandstorm (1010) | 2pc | ★4 | `152571905` | HRUpConst | 600.00 | **540.00** |
| Volley of Bullets (1502) | 2pc | ★5 | `152047669` | HRUpConst | 600.00 | **675.00** |
| Clearheaded Recruit's Combat Equipment (1907) | 2pc | ★3 | `152080403` | HRUpConst | 160.00 | **144.00** |
| Clearheaded Recruit's Combat Equipment (1907) | 3pc | ★3 | `152080404` | HRUpConst | 240.00 | **216.00** |
| Dasomier Battle Suit (2002) | 3pc | ★6 | `153292801` | HRUpConst | 2,000.00 | **3,000.00** |
| Dasomier Battle Suit (Mass Production Type) (2504) | 2pc | ★4 | `153096257` | HRUpConst | 1,000.00 | **900.00** |
| Clearheaded Soldier Combat Equipment (2907) | 2pc | ★3 | `153128979` | HRUpConst | 200.00 | **180.00** |
| Clearheaded Soldier Combat Equipment (2907) | 3pc | ★3 | `153128980` | HRUpConst | 300.00 | **270.00** |
| Beast Rain Project Prototype (3005) | 3pc | ★6 | `155783169` | HRUpConst | 1,500.00 | **2,250.00** |
| Super Ranger: Pink (3008) | 2pc | ★5 | `156504065` | HRUpConst | 220.00 | **247.50** |
| Super Ranger: Blue (3020) | 2pc | ★5 | `154144896` | HRUpConst | 700.00 | **787.50** |
| Mad Scientist (3504) | 2pc | ★5 | `154144834` | HRUpConst | 900.00 | **1,012.50** |
| Diligent Secretary (3517) | 2pc | ★5 | `154144904` | HRUpConst | 1,000.00 | **1,125.00** |
| Hero's Armament: Elf Queen (3523) | 2pc | ★6 | `154145027` | HRUpConst | 600.00 | **900.00** |
| Clearheaded Cadet Combat Equipment (3907) | 2pc | ★3 | `154177555` | HRUpConst | 240.00 | **216.00** |
| Clearheaded Cadet Combat Equipment (3907) | 3pc | ★3 | `154177556` | HRUpConst | 360.00 | **324.00** |
| New Elian Kingdom Cavalry (4004) | 3pc | ★4 | `157749249` | HRUpConst | 800.00 | **720.00** |
| Tower of Dawn Guardian (4011) | 2pc | ★6 | `155193377` | HRUpConst | 1,200.00 | **1,800.00** |
| Clearheaded Sergeant Combat Equipment (4907) | 2pc | ★3 | `155226131` | HRUpConst | 280.00 | **252.00** |
| Clearheaded Sergeant Combat Equipment (4907) | 3pc | ★3 | `155226132` | HRUpConst | 420.00 | **378.00** |
| Sione's Ominous Prophecy (5006) | 2pc | ★4 | `160436225` | HRUpConst | 900.00 | **810.00** |
| Clearheaded Officer Combat Equipment (5907) | 2pc | ★3 | `156274707` | HRUpConst | 320.00 | **288.00** |
| Clearheaded Officer Combat Equipment (5907) | 3pc | ★3 | `156274708` | HRUpConst | 480.00 | **432.00** |

## Flat MP (×3) — 27 rows, 22 sets

| Set (group) | Piece | Tier | Row | Type | Current | New |
|---|---|---|---|---|---|---|
| Ketarh Apprentice (1006) | 2pc | ★4 | `152047617` | MPUpConst | 24 | **43.20** |
| Battle Priest (1107) | 3pc | ★5 | `152047718` | MPUpConst | 25 | **56.25** |
| Lucid Recruit's Combat Equipment (1902) | 2pc | ★3 | `152080387` | MPUpConst | 6 | **10.80** |
| Lucid Recruit's Combat Equipment (1902) | 3pc | ★3 | `152080388` | MPUpConst | 9 | **16.20** |
| Ancient Witch's Curse (2005) | 2pc | ★4 | `153620481` | MPUpConst | 23 | **41.40** |
| Lumen Hymn (2007) | 2pc | ★6 | `154275841` | MPUpConst | 32 | **96** |
| Pacifist (2008) | 2pc | ★4 | `154406913` | MPUpConst | 32 | **57.60** |
| Shadow Death Band (2016) | 2pc | ★4 | `153096243` | MPUpConst | 23 | **41.40** |
| Dreamy as Dreams (2103) | 2pc | ★5 | `153096297` | MPUpConst | 35 | **78.75** |
| Lucid Soldier Combat Equipment (2902) | 2pc | ★3 | `153128963` | MPUpConst | 8 | **14.40** |
| Lucid Soldier Combat Equipment (2902) | 3pc | ★3 | `153128964` | MPUpConst | 12 | **21.60** |
| Vulcan Essence (3006) | 2pc | ★4 | `156241921` | MPUpConst | 28 | **50.40** |
| Mysterious Guide (3139) | 2pc | ★6 | `154145346` | MPUpConst | 15 | **45** |
| Lucid Cadet Combat Equipment (3902) | 2pc | ★3 | `154177539` | MPUpConst | 10 | **18** |
| Lucid Cadet Combat Equipment (3902) | 3pc | ★3 | `154177540` | MPUpConst | 15 | **27** |
| Lucid Sergeant Combat Equipment (4902) | 2pc | ★3 | `155226115` | MPUpConst | 12 | **21.60** |
| Lucid Sergeant Combat Equipment (4902) | 3pc | ★3 | `155226116` | MPUpConst | 18 | **32.40** |
| Mantra of Awakening (5013) | 2pc | ★4 | `156241959` | MPUpConst | 5 | **9** |
| Christmas Wonder (5122) | 3pc | ★6 | `156274691` | MPUpConst | 14 | **42** |
| Lucid Officer Combat Equipment (5902) | 2pc | ★3 | `156274691` | MPUpConst | 14 | **25.20** |
| Lucid Officer Combat Equipment (5902) | 3pc | ★3 | `156274692` | MPUpConst | 21 | **37.80** |
| Platinum Effect (10109) | 1pc | Platinum | `134221849` | MPUpConst | 6 | **18** |
| Platinum Effect (10209) | 1pc | Platinum | `134221865` | MPUpConst | 8 | **24** |
| Platinum Effect (10309) | 1pc | Platinum | `134221881` | MPUpConst | 10 | **30** |
| Platinum Effect (10409) | 1pc | Platinum | `134221897` | MPUpConst | 12 | **36** |
| Platinum Effect (10509) | 1pc | Platinum | `134221913` | MPUpConst | 14 | **42** |
| Wisdom (20003) | 2pc | Soul Gear | `25759748` | MPUpConst | 25 | **75** |

## MP regen (×3) — 15 rows, 14 sets

| Set (group) | Piece | Tier | Row | Type | Current | New |
|---|---|---|---|---|---|---|
| Witch's Tool (1005) | 2pc | ★4 | `151523329` | MotRecover | 8 | **14.40** |
| Ketarh Apprentice (1006) | 3pc | ★4 | `152113153` | MotRecover | 8 | **14.40** |
| Break The Rules (3022) | 2pc | ★6 | `160703575` | MotRecover | 70 | **210** |
| Take Care of Summer (3118) | 3pc | ★5 | `154145152` | MotRecover | 9 | **20.25** |
| Mana Storage (3121) | 2pc | ★6 | `154145159` | MotRecover | 15 | **45** |
| Mysterious Guide (3139) | 2pc | ★6 | `154145347` | MotRecover | 10 | **30** |
| Separation Anxiety (3514) | 2pc | ★5 | `155193427` | MotRecover | 6 | **13.50** |
| Wanted Reaper (3519) | 2pc | ★6 | `154144914` | MotRecover | 10 | **30** |
| Ketarh's Secret (4005) | 2pc | ★4 | `157814785` | MotRecover | 8 | **14.40** |
| Star Song (4016) | 2pc | ★4 | `155193393` | MotRecover | 9 | **16.20** |
| Hellish Flame's Guide (5007) | 2pc | ★4 | `160567297` | MotRecover | 12 | **21.60** |
| Revelation of the Great Universe (5008) | 2pc | ★4 | `160698369` | MotRecover | 7 | **12.60** |
| Secret Experiment (5109) | 2pc | ★5 | `156242065` | MotRecover | 10 | **22.50** |
| Yeka Here, Yeka There (30007) | 1pc | Soul Gear | `21499912` | MotRecover | 15 | **45** |
| Yeka Here, Yeka There (30007) | 1pc | Soul Gear | `21499913` | MotRecover | 15 | **45** |

## Flat Final Power (×50) — 18 rows, 18 sets

| Set (group) | Piece | Tier | Row | Type | Current | New |
|---|---|---|---|---|---|---|
| Witch's Tool (1005) | 3pc | ★4 | `151588865` | FinalDamageUpBuff | 950 | **28,500** |
| Battlefield Healer (1007) | 3pc | ★4 | `152244225` | FinalDamageUpBuff | 820 | **24,600** |
| Transform! Magic Girl! (1015) | 3pc | ★5 | `152047664` | FinalDamageUpBuff | 1,460 | **54,750** |
| Super Ranger: Red (2003) | 3pc | ★5 | `153423873` | FinalDamageUpBuff | 550 | **20,625** |
| Ancient Witch's Curse (2005) | 3pc | ★4 | `153686017` | FinalDamageUpBuff | 1,780 | **53,400** |
| Pacifist (2008) | 3pc | ★4 | `154472449` | FinalDamageUpBuff | 1,550 | **46,500** |
| Shadow Death Band (2016) | 3pc | ★4 | `153096244` | FinalDamageUpBuff | 1,300 | **39,000** |
| Vulcan Essence (3006) | 3pc | ★4 | `156307457` | FinalDamageUpBuff | 2,610 | **78,300** |
| Super Ranger: Black (4002) | 3pc | ★4 | `157487105` | FinalDamageUpBuff | 3,580 | **107,400** |
| Ketarh's Secret (4005) | 3pc | ★4 | `157880321` | FinalDamageUpBuff | 3,820 | **114,600** |
| Ancestor's Voice (4006) | 3pc | ★5 | `158404609` | FinalDamageUpBuff | 5,010 | **187,875** |
| Legacy of the High Humans (5004) | 3pc | ★5 | `159846401` | FinalDamageUpBuff | 1,055 | **39,562.50** |
| Hellish Flame's Guide (5007) | 3pc | ★4 | `160632833` | FinalDamageUpBuff | 5,823 | **174,690** |
| Platinum Effect (10103) | 1pc | Platinum | `134221843` | FinalDamageUpBuff | 45 | **2,250** |
| Platinum Effect (10203) | 1pc | Platinum | `134221859` | FinalDamageUpBuff | 90 | **4,500** |
| Platinum Effect (10303) | 1pc | Platinum | `134221875` | FinalDamageUpBuff | 157 | **7,850** |
| Platinum Effect (10403) | 1pc | Platinum | `134221891` | FinalDamageUpBuff | 247 | **12,350** |
| Platinum Effect (10503) | 1pc | Platinum | `134221907` | FinalDamageUpBuff | 360 | **18,000** |

## Not included (separate decision)

- Equipment base stats (`equiptable*` `_baseAp` / `_baseHp` / `_baseDr` / `_baseCr` / `_baseDgr` / `_baseHr`): slot/quality values, unchanged by the set bonus rule (e.g. slot 5 weapon quality 5 = 1,045 base Attack).
- Equipment random options (`randoptiontable.unity3d`, 596 flat rows at `_valueType` 1/4) — out of scope by decision.
- 60 set-effect skill variants that no `setitemtable` row points at (44 alternate skill ids of existing set groups, 16 groups absent from the table; 15 flat rows) — legacy/unreferenced.
- Percentage set rows (`_effectValueType` 2): `APUpRate` (58) ×112, `HPUpRate` (87) ×35, `FinalDamageUpByRateBuff` (68) ×29, etc.

