"""Equipment set flat-attribute rebalance (Feature 03.18).

Issue #21: every equipment set whose set effect carries a flat (fixed-number) bonus is
rescaled with the rule agreed for the flat-attribute rebalance:

* Flat Attack x25, Flat HP x28, Flat Defense/Crit rate/Dodge x2, Flat Hit rate x1.5,
  Flat MP and MP regen x3, Flat Final Power x50;
* the star factor measured for issue #15: 3-star and 4-star 0.60, 5-star 0.75, 6-star 1.00,
  Platinum and Soul Gear 1.00 (they carry no star tier);
* percentage rows are out of scope, including ``FinalDamageUpByRateBuff`` (68).

Scope: 378 effect rows in 266 sets across the eight localized ``skilleffecttable*``
bundles, plus the 32 stacking caps (``_maxParameterValue``, the "(up to ...)" text) which
scale with the row.  Five rows are shared by sets of different star tiers: the stock row
keeps the 6-star value and the lower-tier set is repointed to a clone
(``161026100``-``161026104``) in the eight ``skilldata*`` bundles, so each tier keeps its
own factor.  Two set tooltips hardcode the cap as text (``Primitive Vital Force``
"up to 1,000/2500" and ``Irresistible Power`` "up to 3,200"): those literals follow the
patched caps (46,875 and 2,000).  Every other set tooltip reads the value through the
``{0}`` placeholder and needs no text edit.

Left untouched: ``156274756`` (Echo Assassin 2pc, the localized copies disagree -- 0.1515
in base/chinese/english/japanese/vietnamese vs 1500 in german/spanish/thai -- and the
tooltip hardcodes 1500), and the percentage rows.

German, Spanish and Thai ship without three of the rows and Vietnamese without eight of
them; those absences are asserted instead of required.

Every stock value is asserted before the edit and the patched bundle is re-read to prove
``decoded == expected`` (``core.alex_rebalance._save_and_verify_bundle``).
"""
from __future__ import annotations

import copy
import re
import struct
import zipfile
from typing import Any

SKILLEFFECT_PATH_RE = re.compile(
    r"files/Resources/datatable/skilleffecttable([a-z]*)\.unity3d"
)
SKILLDATA_PATH_RE = re.compile(r"files/Resources/datatable/skilldata([a-z]*)\.unity3d")
EXPECTED_BUNDLES = 8

SUPPORTED_LOCALES: frozenset[str] = frozenset(
    {"", "chinese", "english", "german", "japanese", "spanish", "thai", "vietnamese"}
)

#: Rows of the Hail to the Lord! / Peace of Mind sets: feature 03.17 owns them with its own
#: hand-tuned targets (Hail 3pc Attack 800 -> 8,000; Peace 2pc becomes an ignore-defense
#: row), so the flat-attribute rule does not touch them.
EXCLUDED_ROWS: frozenset[int] = frozenset({154145088, 155193478})

#: effect_id -> (stock value, patched value, stock cap, patched cap).  Cap -1.0 = none.
FLAT_TARGETS: dict[int, tuple[float, float, float, float]] = {
    # Flat Attack (x25) -- 85 rows
    18354280: (2400.0, 60000.0, -1.0, -1.0),  # Diva on Stage 1pc no tier Atk
    18354297: (2400.0, 60000.0, -1.0, -1.0),  # Fire and Burst 1pc no tier Atk
    18354326: (2400.0, 60000.0, -1.0, -1.0),  # Spooky's Bow-knot 1pc no tier Atk
    18354328: (2400.0, 60000.0, -1.0, -1.0),  # Lynn’s Fan 1pc no tier Atk
    18354329: (2400.0, 60000.0, -1.0, -1.0),  # Rattling Clockwork 1pc no tier Atk
    151130113: (634.0, 11887.5, -1.0, -1.0),  # Born Assassin 2pc 5* Atk
    152047665: (340.0, 5100.0, -1.0, -1.0),  # I'm a Cat 2pc 4* Atk
    152047673: (760.0, 19000.0, -1.0, -1.0),  # Knight of the Dawn 3pc 6* Atk
    152047680: (300.0, 7500.0, -1.0, -1.0),  # Knight of the Dawn 3pc 6* Atk
    152047683: (320.0, 6000.0, -1.0, -1.0),  # Power of the Ancients 2pc 5* Atk
    152047686: (370.0, 5550.0, -1.0, -1.0),  # Here Comes the Super Rookie! 3pc 4* Atk
    152047703: (250.0, 4687.5, 2500.0, 46875.0),  # Primitive Vital Force 2pc 5* Atk
    152047705: (450.0, 6750.0, -1.0, -1.0),  # Toxicologist 2pc 4* Atk
    152047762: (1000.0, 25000.0, 12000.0, 300000.0),  # Torn Throne 3pc 6* Atk
    152080389: (76.0, 1140.0, -1.0, -1.0),  # Tenacious Recruit's Combat Equipment 2pc 3* Atk
    152080390: (114.0, 1710.0, -1.0, -1.0),  # Tenacious Recruit's Combat Equipment 3pc 3* Atk
    152080416: (317.0, 5943.75, -1.0, -1.0),  # Blue Moonlight Season 3pc 5* Atk
    152309761: (440.0, 8250.0, -1.0, -1.0),  # Cold-Hearted Sniper 2pc 5* Atk
    153096193: (601.0, 9015.0, -1.0, -1.0),  # Serial Killer 2pc 4* Atk
    153096246: (350.0, 5250.0, -1.0, -1.0),  # Nephthys Adventurer 3pc 4* Atk
    153096450: (400.0, 10000.0, 6000.0, 150000.0),  # Worst Slayer 2pc 6* Atk
    153128965: (180.0, 2700.0, -1.0, -1.0),  # Tenacious Soldier Combat Equipment 2pc 3* Atk
    153128966: (271.0, 4065.0, -1.0, -1.0),  # Tenacious Soldier Combat Equipment 3pc 3* Atk
    153358337: (200.0, 3750.0, 1200.0, 22500.0),  # Super Ranger: Red 2pc 5* Atk
    154144808: (1080.0, 27000.0, -1.0, -1.0),  # Strategy Support System 2pc 6* Atk
    154144818: (3129.0, 58668.75, -1.0, -1.0),  # Unbeatable Warlord 3pc 5* Atk
    154144820: (400.0, 6000.0, 1600.0, 24000.0),  # Mad Guitarist 3pc 4* Atk
    154144822: (1154.0, 21637.5, -1.0, -1.0),  # Sweet and Scary Chocolate Warrior 3pc 5* Atk
    154144835: (700.0, 13125.0, 2100.0, 39375.0),  # Mad Scientist 3pc 5* Atk
    154144838: (1564.0, 29325.0, -1.0, -1.0),  # Loyard's Star 2pc 5* Atk
    154144849: (300.0, 4500.0, 1800.0, 27000.0),  # Token of Return 3pc 4* Atk
    154144853: (2568.0, 64200.0, -1.0, -1.0),  # I Perform the Surgery! 3pc 6* Atk
    154144864: (2608.0, 65200.0, -1.0, -1.0),  # Roar of Madness 3pc 6* Atk
    154144865: (-1000.0, -25000.0, -1.0, -1.0),  # Kneel 2pc 6* Atk
    154144869: (2318.0, 57950.0, -1.0, -1.0),  # Wild Lady 2pc 6* Atk
    154144885: (2510.0, 62750.0, -1.0, -1.0),  # Irresistible Power 3pc 6* Atk
    154144886: (1010.0, 25250.0, -1.0, -1.0),  # Irresistible Power 3pc 6* Atk
    154144898: (1344.0, 33600.0, -1.0, -1.0),  # Death Bringer 2pc 6* Atk
    154144905: (1126.0, 21112.5, -1.0, -1.0),  # Diligent Secretary 3pc 5* Atk
    154145026: (1344.0, 33600.0, -1.0, -1.0),  # Hero's Armament: Elf Queen 2pc 6* Atk
    154145032: (400.0, 7500.0, 2400.0, 45000.0),  # Hero's Armament: Conqueror of Battlefield 3pc 5* Atk
    154145296: (1600.0, 40000.0, -1.0, -1.0),  # Split Personality Crybaby Maid 2pc 6* Atk
    154177541: (312.0, 4680.0, -1.0, -1.0),  # Tenacious Cadet Combat Equipment 2pc 3* Atk
    154177542: (470.0, 7050.0, -1.0, -1.0),  # Tenacious Cadet Combat Equipment 3pc 3* Atk
    154341378: (1370.0, 34250.0, -1.0, -1.0),  # Lumen Hymn 3pc 6* Atk
    154603522: (1460.0, 36500.0, -1.0, -1.0),  # Cave Chaser 3pc 6* Atk
    154669057: (1500.0, 22500.0, -1.0, -1.0),  # Material Collector 2pc 4* Atk
    155193345: (1044.0, 19575.0, -1.0, -1.0),  # Black Crescent 2pc 5* Atk
    155193392: (2870.0, 53812.5, -1.0, -1.0),  # Dragon Slayer 3pc 5* Atk
    155193397: (2500.0, 62500.0, -1.0, -1.0),  # Commander of the Central Knights 3pc 6* Atk
    155193399: (2400.0, 45000.0, -1.0, -1.0),  # Austere Noble 3pc 5* Atk
    155193408: (2818.0, 70450.0, -1.0, -1.0),  # Forgotten Hitter No.4 3pc 6* Atk
    155193409: (1082.0, 27050.0, -1.0, -1.0),  # Forgotten Hitter No.4 3pc 6* Atk
    155193413: (2918.0, 72950.0, -1.0, -1.0),  # Devil Knight 2pc 6* Atk
    155193430: (4200.0, 105000.0, -1.0, -1.0),  # Elemental Knight 2pc 6* Atk
    155193440: (2100.0, 52500.0, -1.0, -1.0),  # Wisdom from the East 3pc 6* Atk
    155193446: (900.0, 13500.0, -1.0, -1.0),  # Explorer Captain 2pc 4* Atk
    155193459: (350.0, 6562.5, 2800.0, 52500.0),  # Early Archmage Training 2pc 5* Atk
    155193480: (2742.0, 68550.0, -1.0, -1.0),  # Pioneer of Power 2pc 6* Atk
    155226117: (486.0, 7290.0, -1.0, -1.0),  # Tenacious Sergeant Combat Equipment 2pc 3* Atk
    155226118: (728.0, 10920.0, -1.0, -1.0),  # Tenacious Sergeant Combat Equipment 3pc 3* Atk
    155521025: (1185.0, 29625.0, -1.0, -1.0),  # Rebel Army Commander 3pc 6* Atk
    156241958: (900.0, 13500.0, 9000.0, 135000.0),  # Mantra of Awakening 3pc 4* Atk
    156241960: (5992.0, 149800.0, -1.0, -1.0),  # Klein's Secret Notebook 2pc 6* Atk
    156241969: (2870.0, 71750.0, -1.0, -1.0),  # White Snake Vengeance 2pc 6* Atk
    156241976: (3210.0, 60187.5, -1.0, -1.0),  # Short in Height, Tall in Heart 3pc 5* Atk
    156241987: (1494.0, 28012.5, -1.0, -1.0),  # Pirate of Pirates 3pc 5* Atk
    156242004: (1092.0, 16380.0, -1.0, -1.0),  # Traveler from the East 3pc 4* Atk
    156242007: (3082.0, 77050.0, -1.0, -1.0),  # Oblivious Past 2pc 6* Atk
    156242017: (780.0, 19500.0, 7020.0, 175500.0),  # Changing Future 3pc 6* Atk
    156242070: (5992.0, 149800.0, -1.0, -1.0),  # Double Spy 3pc 6* Atk
    156242176: (4350.0, 108750.0, -1.0, -1.0),  # Noble Kin 3pc 6* Atk
    156274693: (720.0, 10800.0, -1.0, -1.0),  # Tenacious Officer Combat Equipment 2pc 3* Atk
    156274694: (1078.0, 16170.0, -1.0, -1.0),  # Tenacious Officer Combat Equipment 3pc 3* Atk
    156274741: (2000.0, 50000.0, -1.0, -1.0),  # Rustic Punisher 2pc 6* Atk
    156438529: (1043.0, 15645.0, -1.0, -1.0),  # Royal Family Assassin 3pc 4* Atk
    156569601: (782.0, 14662.5, 3910.0, 73312.5),  # Super Ranger: Pink 3pc 5* Atk
    156766209: (3000.0, 45000.0, -1.0, -1.0),  # Nephthys Conqueror 2pc 4* Atk
    157683713: (1324.0, 19860.0, -1.0, -1.0),  # New Elian Kingdom Cavalry 2pc 4* Atk
    158339073: (2428.0, 45525.0, -1.0, -1.0),  # Ancestor's Voice 2pc 5* Atk
    159780865: (719.0, 13481.25, 5033.0, 94368.75),  # Legacy of the High Humans 2pc 5* Atk
    159813664: (611.0, 11456.25, 1833.0, 34368.75),  # Winner's Proof 3pc 5* Atk
    160763905: (2329.0, 34935.0, -1.0, -1.0),  # Revelation of the Great Universe 3pc 4* Atk
    160829441: (7190.0, 179750.0, -1.0, -1.0),  # God of Massacre 2pc 6* Atk
    # Flat HP (x28) -- 56 rows
    19337255: (10000.0, 280000.0, -1.0, -1.0),  # Forgotten Hero Eunwol 1pc no tier HP
    19342425: (20000.0, 560000.0, -1.0, -1.0),  # Sword Energy 1pc no tier HP
    134221847: (484.0, 13552.0, -1.0, -1.0),  # Platinum Effect 1pc no tier HP
    134221863: (1018.0, 28504.0, -1.0, -1.0),  # Platinum Effect 1pc no tier HP
    134221879: (1544.0, 43232.0, -1.0, -1.0),  # Platinum Effect 1pc no tier HP
    134221895: (2085.0, 58380.0, -1.0, -1.0),  # Platinum Effect 1pc no tier HP
    134221911: (2684.0, 75152.0, -1.0, -1.0),  # Platinum Effect 1pc no tier HP
    150999041: (1573.0, 33033.0, -1.0, -1.0),  # Savage Token 2pc 5* HP
    151261185: (2904.0, 81312.0, -1.0, -1.0),  # Crusader's Path 2pc 6* HP
    152047657: (2270.0, 47670.0, -1.0, -1.0),  # Transform! Magic Girl! 2pc 5* HP
    152080385: (290.0, 4872.0, -1.0, -1.0),  # Spirited Recruit's Combat Equipment 2pc 3* HP
    152080386: (436.0, 7324.8, -1.0, -1.0),  # Spirited Recruit's Combat Equipment 3pc 3* HP
    152080417: (1452.0, 30492.0, -1.0, -1.0),  # Thank-you Letter 2pc 5* HP
    153096245: (1460.0, 24528.0, -1.0, -1.0),  # Nephthys Adventurer 2pc 4* HP
    153096263: (2820.0, 59220.0, -1.0, -1.0),  # Coocoo Ranger: Red! 3pc 5* HP
    153096264: (687.0, 14427.0, -1.0, -1.0),  # Coocoo Ranger: Red! 3pc 5* HP
    153096278: (3510.0, 98280.0, -1.0, -1.0),  # Taunting Busybody 2pc 6* HP
    153096451: (600.0, 16800.0, 9000.0, 252000.0),  # Worst Slayer 3pc 6* HP
    153096454: (6000.0, 168000.0, -1.0, -1.0),  # Red-light District Prince 3pc 6* HP
    153096456: (8000.0, 224000.0, -1.0, -1.0),  # Guard of Determination 2pc 6* HP
    153128961: (702.0, 11793.6, -1.0, -1.0),  # Spirited Soldier Combat Equipment 2pc 3* HP
    153128962: (1055.0, 17724.0, -1.0, -1.0),  # Spirited Soldier Combat Equipment 3pc 3* HP
    154144833: (6100.0, 128100.0, -1.0, -1.0),  # God's Judgment 3pc 5* HP
    154144841: (1500.0, 31500.0, -1.0, -1.0),  # Heir of Flesh and Blood 3pc 5* HP
    154144870: (9710.0, 271880.0, -1.0, -1.0),  # Wild Lady 3pc 6* HP
    154144920: (6040.0, 169120.0, -1.0, -1.0),  # High Human Guardian 2pc 6* HP
    154145024: (2030.0, 42630.0, -1.0, -1.0),  # Hero's Armament: Dragon Master 2pc 5* HP
    154145031: (6000.0, 126000.0, -1.0, -1.0),  # Hero's Armament: Conqueror of Battlefield 2pc 5* HP
    154145049: (1500.0, 31500.0, -1.0, -1.0),  # Magic Knight's Class 3pc 5* HP
    154177537: (1225.0, 20580.0, -1.0, -1.0),  # Spirited Cadet Combat Equipment 2pc 3* HP
    154177538: (1838.0, 30878.399999999998, -1.0, -1.0),  # Spirited Cadet Combat Equipment 3pc 3* HP
    154210305: (1870.0, 39270.0, -1.0, -1.0),  # Legion Banner 3pc 5* HP
    154734593: (5620.0, 94416.0, -1.0, -1.0),  # Material Collector 3pc 4* HP
    155193383: (18000.0, 504000.0, -1.0, -1.0),  # Defender of the Earth 2pc 6* HP
    155193415: (7930.0, 166530.0, -1.0, -1.0),  # Iron Fortress 2pc 5* HP
    155193426: (7800.0, 163800.0, -1.0, -1.0),  # Defeated Ruler 3pc 5* HP
    155193428: (3824.0, 80304.0, -1.0, -1.0),  # Separation Anxiety 3pc 5* HP
    155193431: (10150.0, 284200.0, -1.0, -1.0),  # Elemental Knight 3pc 6* HP
    155226113: (1904.0, 31987.199999999997, -1.0, -1.0),  # Spirited Sergeant Combat Equipment 2pc 3* HP
    155226114: (2854.0, 47947.2, -1.0, -1.0),  # Spirited Sergeant Combat Equipment 3pc 3* HP
    155455489: (4060.0, 113680.0, -1.0, -1.0),  # Rebel Army Commander 2pc 6* HP
    156241977: (21480.0, 601440.0, -1.0, -1.0),  # Angel Knight 2pc 6* HP
    156241986: (5831.0, 122451.0, -1.0, -1.0),  # Pirate of Pirates 3pc 5* HP
    156241988: (11680.0, 245280.0, -1.0, -1.0),  # Calm Guide 2pc 5* HP
    156242006: (15800.0, 442400.0, -1.0, -1.0),  # Oblivious Past 2pc 6* HP
    156242037: (3250.0, 68250.0, -1.0, -1.0),  # Black Dragon's Armament IV 2pc 5* HP
    156274689: (2818.0, 47342.4, -1.0, -1.0),  # Spirited Officer Combat Equipment 2pc 3* HP
    156274690: (4226.0, 118328.0, -1.0, -1.0),  # Christmas Wonder 2pc 6* HP
    156274752: (8900.0, 249200.0, -1.0, -1.0),  # Gentle Gentleman 3pc 6* HP
    157618177: (3100.0, 65100.0, -1.0, -1.0),  # Crusader's Light 3pc 5* HP
    158666753: (19040.0, 533120.0, -1.0, -1.0),  # Pathfinder 3pc 6* HP
    158732289: (4758.0, 99918.0, -1.0, -1.0),  # Undaunted Fighter 2pc 5* HP
    158863361: (7137.0, 119901.59999999999, -1.0, -1.0),  # Dimension Conqueror 2pc 4* HP
    158928897: (4520.0, 126560.0, -1.0, -1.0),  # Nature's Wrath 2pc 6* HP
    159715329: (32056.0, 897568.0, -1.0, -1.0),  # Eldrika's Trinity 3pc 6* HP
    159977473: (4016.0, 67468.8, -1.0, -1.0),  # White Knight's Oath 3pc 4* HP
    # Flat Defense (x2) -- 60 rows
    19140888: (0.23999999463558197, 0.47999998927116394, 0.20000000298023224, 0.4000000059604645),  # Banshee's Bow-knot 1pc no tier Def
    134221848: (0.017999999225139618, 0.035999998450279236, -1.0, -1.0),  # Platinum Effect 1pc no tier Def
    134221864: (0.02250000089406967, 0.04500000178813934, -1.0, -1.0),  # Platinum Effect 1pc no tier Def
    134221880: (0.027000000700354576, 0.05400000140070915, -1.0, -1.0),  # Platinum Effect 1pc no tier Def
    134221896: (0.03150000050663948, 0.06300000101327896, -1.0, -1.0),  # Platinum Effect 1pc no tier Def
    134221912: (0.035999998450279236, 0.07199999690055847, -1.0, -1.0),  # Platinum Effect 1pc no tier Def
    152047649: (0.10000000149011612, 0.20000000298023224, -1.0, -1.0),  # Slime King's Dignity 2pc 6* Def
    152047653: (0.02500000037252903, 0.030000000447034835, -1.0, -1.0),  # Here comes the gnome! 2pc 4* Def
    152047681: (0.05999999865889549, 0.08999999798834324, -1.0, -1.0),  # Spirit of Cold Steel 2pc 5* Def
    152047684: (0.07500000298023224, 0.11250000447034836, -1.0, -1.0),  # Power of the Ancients 3pc 5* Def
    152047685: (0.07000000029802322, 0.08400000035762786, -1.0, -1.0),  # Here Comes the Super Rookie! 2pc 4* Def
    152047687: (0.05999999865889549, 0.11999999731779099, -1.0, -1.0),  # Crusader's Path 3pc 6* Def
    152047715: (0.07000000029802322, 0.08400000035762786, -1.0, -1.0),  # Survival of the Fittest 2pc 4* Def
    152080391: (0.024000000208616257, 0.028800000250339505, -1.0, -1.0),  # Solid Recruit's Combat Equipment 2pc 3* Def
    152080392: (0.035999998450279236, 0.04319999814033508, -1.0, -1.0),  # Solid Recruit's Combat Equipment 3pc 3* Def
    152178689: (0.10000000149011612, 0.12000000178813934, -1.0, -1.0),  # Battlefield Healer 2pc 4* Def
    153096233: (0.03999999910593033, 0.07999999821186066, 0.1599999964237213, 0.3199999928474426),  # Taunting Busybody 3pc 6* Def
    153096249: (0.10000000149011612, 0.15000000223517418, -1.0, -1.0),  # Skilled Martial Artist 2pc 5* Def
    153096261: (0.07000000029802322, 0.10500000044703484, -1.0, -1.0),  # Coocoo Ranger: Red! 2pc 5* Def
    153096262: (0.014999999664723873, 0.02249999949708581, -1.0, -1.0),  # Coocoo Ranger: Red! 2pc 5* Def
    153096265: (0.15000000596046448, 0.22500000894069672, -1.0, -1.0),  # Super Ranger: Green 2pc 5* Def
    153096275: (0.05999999865889549, 0.07199999839067459, -1.0, -1.0),  # Pumpkin Ghost Step 2pc 4* Def
    153096277: (0.07999999821186066, 0.1599999964237213, -1.0, -1.0),  # The Lab Demon 3pc 6* Def
    153096279: (0.07999999821186066, 0.1599999964237213, -1.0, -1.0),  # Taunting Busybody 3pc 6* Def
    153128967: (0.02800000086426735, 0.03360000103712082, -1.0, -1.0),  # Solid Soldier Combat Equipment 2pc 3* Def
    153128968: (0.041999999433755875, 0.050399999320507045, -1.0, -1.0),  # Solid Soldier Combat Equipment 3pc 3* Def
    154144840: (0.04500000178813934, 0.06750000268220901, -1.0, -1.0),  # Heir of Flesh and Blood 2pc 5* Def
    154144857: (0.15000000596046448, 0.30000001192092896, -1.0, -1.0),  # Roar of Madness 3pc 6* Def
    154144912: (0.10999999940395355, 0.16499999910593033, -1.0, -1.0),  # Reluctant Sparring Partner 2pc 5* Def
    154144921: (0.10000000149011612, 0.20000000298023224, -1.0, -1.0),  # Strategy Support System 3pc 6* Def
    154145048: (0.04500000178813934, 0.06750000268220901, -1.0, -1.0),  # Magic Knight's Class 2pc 5* Def
    154145077: (0.15000000596046448, 0.30000001192092896, -1.0, -1.0),  # Coocoo Rangers, Go! 2pc 6* Def
    154145113: (0.10999999940395355, 0.2199999988079071, -1.0, -1.0),  # Endless Training 2pc 6* Def
    154145141: (0.20000000298023224, 0.4000000059604645, -1.0, -1.0),  # Charging Girl in Love 3pc 6* Def
    154145156: (0.20000000298023224, 0.30000000447034836, -1.0, -1.0),  # Fair Play 2pc 5* Def
    154177543: (0.03200000151991844, 0.03840000182390213, -1.0, -1.0),  # Solid Cadet Combat Equipment 2pc 3* Def
    154177544: (0.04800000041723251, 0.05760000050067901, -1.0, -1.0),  # Solid Cadet Combat Equipment 3pc 3* Def
    155193384: (0.20499999821186066, 0.4099999964237213, -1.0, -1.0),  # Defender of the Earth 3pc 6* Def
    155193396: (0.10999999940395355, 0.2199999988079071, -1.0, -1.0),  # Commander of the Central Knights 2pc 6* Def
    155193410: (0.15000000596046448, 0.22500000894069672, -1.0, -1.0),  # Brushing Wind 2pc 5* Def
    155193417: (0.10999999940395355, 0.16499999910593033, -1.0, -1.0),  # Dragon's Collection 2pc 5* Def
    155193448: (0.03500000014901161, 0.04200000017881393, -1.0, -1.0),  # Black Dragon's Armament III 2pc 3* Def
    155193449: (0.04500000178813934, 0.05400000214576721, -1.0, -1.0),  # Black Dragon's Armament III 3pc 3* Def
    155193481: (0.14350000023841858, 0.28700000047683716, -1.0, -1.0),  # Pioneer of Power 2pc 6* Def
    155226119: (0.035999998450279236, 0.04319999814033508, -1.0, -1.0),  # Solid Sergeant Combat Equipment 2pc 3* Def
    155226120: (0.05400000140070915, 0.06480000168085098, -1.0, -1.0),  # Solid Sergeant Combat Equipment 3pc 3* Def
    155586561: (0.15000000596046448, 0.18000000715255737, -1.0, -1.0),  # Tiger Claw Tribe Guardian 2pc 4* Def
    156241968: (0.20000000298023224, 0.4000000059604645, -1.0, -1.0),  # Nature's Wrath 3pc 6* Def
    156241985: (0.11999999731779099, 0.17999999597668648, -1.0, -1.0),  # Pirate of Pirates 2pc 5* Def
    156241992: (0.07000000029802322, 0.08400000035762786, -1.0, -1.0),  # Phoenix's Apostle 2pc 4* Def
    156241993: (0.07999999821186066, 0.09599999785423279, -1.0, -1.0),  # Phoenix's Apostle 2pc 4* Def
    156242008: (0.20000000298023224, 0.4000000059604645, -1.0, -1.0),  # Holiday Miracle 3pc 6* Def
    156242053: (0.10000000149011612, 0.15000000223517418, -1.0, -1.0),  # Part-time Lifeguard 2pc 5* Def
    156242069: (0.31119999289512634, 0.6223999857902527, -1.0, -1.0),  # Double Spy 2pc 6* Def
    156274695: (0.03999999910593033, 0.04799999892711639, -1.0, -1.0),  # Solid Officer Combat Equipment 2pc 3* Def
    156274696: (0.05999999865889549, 0.07199999839067459, -1.0, -1.0),  # Solid Officer Combat Equipment 3pc 3* Def
    156274722: (0.09000000357627869, 0.10800000429153442, -1.0, -1.0),  # I'm a Team Player 2pc 4* Def
    156274745: (0.15000000596046448, 0.30000001192092896, -1.0, -1.0),  # Gentle Gentleman 2pc 6* Def
    157421569: (0.11999999731779099, 0.14399999678134917, -1.0, -1.0),  # Super Ranger: Black 2pc 4* Def
    # Flat Crit rate (x2) -- 57 rows
    18223174: (0.05000000074505806, 0.10000000149011612, -1.0, -1.0),  # Filles Fatales 2pc no tier Crit
    134221846: (0.01979999989271164, 0.03959999978542328, -1.0, -1.0),  # Platinum Effect 1pc no tier Crit
    134221862: (0.021700000390410423, 0.04340000078082085, -1.0, -1.0),  # Platinum Effect 1pc no tier Crit
    134221878: (0.02410000003874302, 0.04820000007748604, -1.0, -1.0),  # Platinum Effect 1pc no tier Crit
    134221894: (0.02710000053048134, 0.05420000106096268, -1.0, -1.0),  # Platinum Effect 1pc no tier Crit
    134221910: (0.03060000017285347, 0.06120000034570694, -1.0, -1.0),  # Platinum Effect 1pc no tier Crit
    151195649: (0.07999999821186066, 0.11999999731779099, -1.0, -1.0),  # Born Assassin 3pc 5* Crit
    152047671: (0.07999999821186066, 0.1599999964237213, -1.0, -1.0),  # Knight of the Dawn 2pc 6* Crit
    152047672: (0.014999999664723873, 0.029999999329447746, -1.0, -1.0),  # Knight of the Dawn 2pc 6* Crit
    152047746: (0.07999999821186066, 0.1599999964237213, -1.0, -1.0),  # Lonesome Sniper 3pc 6* Crit
    152080393: (0.01600000075995922, 0.019200000911951065, -1.0, -1.0),  # Keen Recruit's Combat Equipment 2pc 3* Crit
    152080400: (0.024000000208616257, 0.028800000250339505, -1.0, -1.0),  # Keen Recruit's Combat Equipment 3pc 3* Crit
    153096256: (0.10000000149011612, 0.15000000223517418, -1.0, -1.0),  # Skilled Martial Artist 3pc 5* Crit
    153096259: (0.09000000357627869, 0.18000000715255737, -1.0, -1.0),  # Time for Your Shot! 2pc 6* Crit
    153101569: (0.30000001192092896, 0.6000000238418579, -1.0, -1.0),  # Western Cowboy 2pc 6* Crit
    153128969: (0.019999999552965164, 0.023999999463558196, -1.0, -1.0),  # Keen Soldier Combat Equipment 2pc 3* Crit
    153128976: (0.029999999329447746, 0.03599999919533729, -1.0, -1.0),  # Keen Soldier Combat Equipment 3pc 3* Crit
    153161729: (0.07999999821186066, 0.09599999785423279, -1.0, -1.0),  # Serial Killer 3pc 4* Crit
    154144806: (0.019999999552965164, 0.023999999463558196, -1.0, -1.0),  # Shadow Corps 2pc 4* Crit
    154144819: (0.02500000037252903, 0.030000000447034835, 0.10000000149011612, 0.12000000178813934),  # Mad Guitarist 2pc 4* Crit
    154144821: (0.07599999755620956, 0.11399999633431435, -1.0, -1.0),  # Sweet and Scary Chocolate Warrior 2pc 5* Crit
    154144823: (0.10999999940395355, 0.2199999988079071, -1.0, -1.0),  # Arrogant Pureblood 2pc 6* Crit
    154144836: (0.09000000357627869, 0.13500000536441803, -1.0, -1.0),  # Vivid Claw Mark 2pc 5* Crit
    154144848: (0.019999999552965164, 0.023999999463558196, 0.11999999731779099, 0.14399999678134917),  # Token of Return 2pc 4* Crit
    154144856: (0.017999999225139618, 0.035999998450279236, 0.16200000047683716, 0.3240000009536743),  # Roar of Madness 2pc 6* Crit
    154144887: (0.023000000044703484, 0.04600000008940697, 0.2070000022649765, 0.414000004529953),  # Song of Death 2pc 6* Crit
    154144899: (0.05999999865889549, 0.11999999731779099, -1.0, -1.0),  # Death Bringer 2pc 6* Crit
    154144915: (0.019999999552965164, 0.03999999910593033, 0.07999999821186066, 0.1599999964237213),  # Wanted Reaper 2pc 6* Crit
    154144917: (0.14000000059604645, 0.2800000011920929, -1.0, -1.0),  # Hero of Ikaruga 2pc 6* Crit
    154145033: (-0.07999999821186066, -0.1599999964237213, -1.0, -1.0),  # Hero's Armament: A Light in the Darkness 2pc 6* Crit
    154145044: (0.10000000149011612, 0.20000000298023224, -1.0, -1.0),  # Hero's Armament: The Forgotten One 3pc 6* Crit
    154145112: (0.11999999731779099, 0.23999999463558197, -1.0, -1.0),  # White Tiger's Pride 3pc 6* Crit
    154145145: (0.07999999821186066, 0.11999999731779099, -1.0, -1.0),  # Take Care of Summer 2pc 5* Crit
    154145328: (-0.20000000298023224, -0.4000000059604645, -1.0, -1.0),  # Ruler's Style 2pc 6* Crit
    154177545: (0.024000000208616257, 0.028800000250339505, -1.0, -1.0),  # Keen Cadet Combat Equipment 2pc 3* Crit
    154177552: (0.035999998450279236, 0.04319999814033508, -1.0, -1.0),  # Keen Cadet Combat Equipment 3pc 3* Crit
    155193400: (0.10000000149011612, 0.20000000298023224, -1.0, -1.0),  # Forgotten Hitter No.4 2pc 6* Crit
    155193401: (0.029999999329447746, 0.05999999865889549, 0.15000000596046448, 0.30000001192092896),  # Forgotten Hitter No.4 2pc 6* Crit
    155193425: (0.10000000149011612, 0.15000000223517418, -1.0, -1.0),  # Defeated Ruler 2pc 5* Crit
    155226121: (0.02800000086426735, 0.03360000103712082, -1.0, -1.0),  # Keen Sergeant Combat Equipment 2pc 3* Crit
    155226128: (0.041999999433755875, 0.050399999320507045, -1.0, -1.0),  # Keen Sergeant Combat Equipment 3pc 3* Crit
    156241975: (0.10999999940395355, 0.16499999910593033, -1.0, -1.0),  # Short in Height, Tall in Heart 2pc 5* Crit
    156241989: (-0.07999999821186066, -0.11999999731779099, -1.0, -1.0),  # Calm Guide 3pc 5* Crit
    156241990: (0.11999999731779099, 0.23999999463558197, -1.0, -1.0),  # Magical Marksman 2pc 6* Crit
    156242038: (0.06499999761581421, 0.09749999642372131, -1.0, -1.0),  # Black Dragon's Armament IV 3pc 5* Crit
    156242039: (0.07999999821186066, 0.09599999785423279, -1.0, -1.0),  # Anonymous Sniper 2pc 4* Crit
    156274697: (0.03200000151991844, 0.03840000182390213, -1.0, -1.0),  # Keen Officer Combat Equipment 2pc 3* Crit
    156274704: (0.04800000041723251, 0.05760000050067901, -1.0, -1.0),  # Keen Officer Combat Equipment 3pc 3* Crit
    156274728: (0.04800000041723251, 0.09600000083446503, -1.0, -1.0),  # Firmament 2pc 6* Crit
    156274742: (0.15000000596046448, 0.30000001192092896, -1.0, -1.0),  # Rustic Punisher 3pc 6* Crit
    156372993: (0.07000000029802322, 0.08400000035762786, -1.0, -1.0),  # Royal Family Assassin 2pc 4* Crit
    156831745: (0.25, 0.3, -1.0, -1.0),  # Nephthys Conqueror 3pc 4* Crit
    157356033: (0.09000000357627869, 0.10800000429153442, -1.0, -1.0),  # Persona's Trick 3pc 4* Crit
    159584257: (0.25, 0.375, -1.0, -1.0),  # Die to Live 3pc 5* Crit
    160501761: (0.10999999940395355, 0.13199999928474426, -1.0, -1.0),  # Sione's Ominous Prophecy 3pc 4* Crit
    160894977: (0.12999999523162842, 0.25999999046325684, -1.0, -1.0),  # God of Massacre 3pc 6* Crit
    160894978: (0.12999999523162842, 0.25999999046325684, -1.0, -1.0),  # Technomagic Gear 3pc 6* Crit
    # Flat Dodge (x2) -- 39 rows
    134221844: (0.00989999994635582, 0.01979999989271164, -1.0, -1.0),  # Platinum Effect 1pc no tier Dodge
    134221860: (0.01080000028014183, 0.02160000056028366, -1.0, -1.0),  # Platinum Effect 1pc no tier Dodge
    134221876: (0.012000000104308128, 0.024000000208616257, -1.0, -1.0),  # Platinum Effect 1pc no tier Dodge
    134221892: (0.013500000350177288, 0.027000000700354576, -1.0, -1.0),  # Platinum Effect 1pc no tier Dodge
    134221908: (0.015300000086426735, 0.03060000017285347, -1.0, -1.0),  # Platinum Effect 1pc no tier Dodge
    152047651: (0.07000000029802322, 0.10500000044703484, 0.07000000029802322, 0.10500000044703484),  # Super Ranger: Yellow 2pc 5* Dodge
    152047655: (0.09000000357627869, 0.18000000715255737, -1.0, -1.0),  # Death Blow 2pc 6* Dodge
    152047666: (0.05999999865889549, 0.07199999839067459, -1.0, -1.0),  # I'm a Cat 3pc 4* Dodge
    152080401: (0.01600000075995922, 0.019200000911951065, -1.0, -1.0),  # Agile Recruit's Combat Equipment 2pc 3* Dodge
    152080402: (0.024000000208616257, 0.028800000250339505, -1.0, -1.0),  # Agile Recruit's Combat Equipment 3pc 3* Dodge
    153096308: (0.09000000357627869, 0.10800000429153442, -1.0, -1.0),  # Black Dragon's Armament II 2pc 4* Dodge
    153096324: (0.10000000149011612, 0.15000000223517418, -1.0, -1.0),  # Redemption of Darkness 2pc 5* Dodge
    153128977: (0.019999999552965164, 0.023999999463558196, -1.0, -1.0),  # Agile Soldier Combat Equipment 2pc 3* Dodge
    153128978: (0.029999999329447746, 0.03599999919533729, -1.0, -1.0),  # Agile Soldier Combat Equipment 3pc 3* Dodge
    153554946: (0.08500000089406967, 0.17000000178813934, -1.0, -1.0),  # Frenzy Token 3pc 6* Dodge
    154144817: (0.10999999940395355, 0.16499999910593033, -1.0, -1.0),  # Unbeatable Warlord 2pc 5* Dodge
    154144839: (0.09000000357627869, 0.13500000536441803, -1.0, -1.0),  # Loyard's Star 3pc 5* Dodge
    154144854: (0.20000000298023224, 0.30000000447034836, -1.0, -1.0),  # Legendary Ranger 2pc 5* Dodge
    154144881: (0.07999999821186066, 0.1599999964237213, 0.10000000149011612, 0.20000000298023224),  # Irresistible Power 2pc 6* Dodge
    154144882: (0.07999999821186066, 0.1599999964237213, 0.10000000149011612, 0.20000000298023224),  # Irresistible Power 2pc 6* Dodge
    154144883: (0.07999999821186066, 0.1599999964237213, 0.10000000149011612, 0.20000000298023224),  # Irresistible Power 2pc 6* Dodge
    154144884: (0.07999999821186066, 0.1599999964237213, 0.10000000149011612, 0.20000000298023224),  # Irresistible Power 2pc 6* Dodge
    154145047: (0.1599999964237213, 0.3199999928474426, -1.0, -1.0),  # Cat Sidhe Got You! 3pc 6* Dodge
    154145153: (0.1599999964237213, 0.19199999570846557, -1.0, -1.0),  # Soul of the Wasteland 2pc 4* Dodge
    154177553: (0.024000000208616257, 0.028800000250339505, -1.0, -1.0),  # Agile Cadet Combat Equipment 2pc 3* Dodge
    154177554: (0.035999998450279236, 0.04319999814033508, -1.0, -1.0),  # Agile Cadet Combat Equipment 3pc 3* Dodge
    155193381: (0.10000000149011612, 0.12000000178813934, -1.0, -1.0),  # Ninja Attack 2pc 4* Dodge
    155193600: (0.699999988079071, 1.399999976158142, -1.0, -1.0),  # Shoes That Escaped the Rack 2pc 6* Dodge
    155226129: (0.02800000086426735, 0.03360000103712082, -1.0, -1.0),  # Agile Sergeant Combat Equipment 2pc 3* Dodge
    155226130: (0.041999999433755875, 0.050399999320507045, -1.0, -1.0),  # Agile Sergeant Combat Equipment 3pc 3* Dodge
    155389953: (0.25, 0.375, -1.0, -1.0),  # Wilderness Desperado 3pc 5* Dodge
    155652097: (0.15000000596046448, 0.18000000715255737, -1.0, -1.0),  # Tiger Claw Tribe Guardian 3pc 4* Dodge
    156242000: (0.07000000029802322, 0.08400000035762786, -1.0, -1.0),  # Phoenix's Apostle 3pc 4* Dodge
    156242001: (0.10000000149011612, 0.12000000178813934, -1.0, -1.0),  # Phoenix's Apostle 3pc 4* Dodge
    156274705: (0.03200000151991844, 0.03840000182390213, -1.0, -1.0),  # Agile Officer Combat Equipment 2pc 3* Dodge
    156274706: (0.04800000041723251, 0.05760000050067901, -1.0, -1.0),  # Agile Officer Combat Equipment 3pc 3* Dodge
    156274713: (0.10000000149011612, 0.15000000223517418, -1.0, -1.0),  # Winner's Proof 2pc 5* Dodge
    156274744: (0.12999999523162842, 0.25999999046325684, -1.0, -1.0),  # Echo Assassin 3pc 6* Dodge
    158535681: (0.800000011920929, 1.600000023841858, -1.0, -1.0),  # Ghost Step 3pc 6* Dodge
    # Flat Hit rate (x1.5) -- 24 rows
    152047669: (0.05999999865889549, 0.06749999849125743, -1.0, -1.0),  # Volley of Bullets 2pc 5* Hit
    152080403: (0.01600000075995922, 0.014400000683963299, -1.0, -1.0),  # Clearheaded Recruit's Combat Equipment 2pc 3* Hit
    152080404: (0.024000000208616257, 0.02160000018775463, -1.0, -1.0),  # Clearheaded Recruit's Combat Equipment 3pc 3* Hit
    152440833: (0.05999999865889549, 0.05399999879300594, -1.0, -1.0),  # Lista Blizzard 2pc 4* Hit
    152571905: (0.05999999865889549, 0.05399999879300594, -1.0, -1.0),  # Girgas Sandstorm 2pc 4* Hit
    153096257: (0.10000000149011612, 0.0900000013411045, -1.0, -1.0),  # Dasomier Battle Suit (Mass Production Type) 2pc 4* Hit
    153128979: (0.019999999552965164, 0.017999999597668646, -1.0, -1.0),  # Clearheaded Soldier Combat Equipment 2pc 3* Hit
    153128980: (0.029999999329447746, 0.02699999939650297, -1.0, -1.0),  # Clearheaded Soldier Combat Equipment 3pc 3* Hit
    153292801: (0.20000000298023224, 0.30000000447034836, -1.0, -1.0),  # Dasomier Battle Suit 3pc 6* Hit
    154144834: (0.09000000357627869, 0.10125000402331352, -1.0, -1.0),  # Mad Scientist 2pc 5* Hit
    154144896: (0.07000000029802322, 0.07875000033527613, -1.0, -1.0),  # Super Ranger: Blue 2pc 5* Hit
    154144904: (0.10000000149011612, 0.11250000167638063, -1.0, -1.0),  # Diligent Secretary 2pc 5* Hit
    154145027: (0.05999999865889549, 0.08999999798834324, -1.0, -1.0),  # Hero's Armament: Elf Queen 2pc 6* Hit
    154177555: (0.024000000208616257, 0.02160000018775463, -1.0, -1.0),  # Clearheaded Cadet Combat Equipment 2pc 3* Hit
    154177556: (0.035999998450279236, 0.032399998605251314, -1.0, -1.0),  # Clearheaded Cadet Combat Equipment 3pc 3* Hit
    155193377: (0.11999999731779099, 0.17999999597668648, -1.0, -1.0),  # Tower of Dawn Guardian 2pc 6* Hit
    155226131: (0.02800000086426735, 0.025200000777840615, -1.0, -1.0),  # Clearheaded Sergeant Combat Equipment 2pc 3* Hit
    155226132: (0.041999999433755875, 0.037799999490380286, -1.0, -1.0),  # Clearheaded Sergeant Combat Equipment 3pc 3* Hit
    155783169: (0.15000000596046448, 0.22500000894069672, -1.0, -1.0),  # Beast Rain Project Prototype 3pc 6* Hit
    156274707: (0.03200000151991844, 0.028800001367926598, -1.0, -1.0),  # Clearheaded Officer Combat Equipment 2pc 3* Hit
    156274708: (0.04800000041723251, 0.04320000037550926, -1.0, -1.0),  # Clearheaded Officer Combat Equipment 3pc 3* Hit
    156504065: (0.02199999988079071, 0.02474999986588955, 0.10999999940395355, 0.12374999932944775),  # Super Ranger: Pink 2pc 5* Hit
    157749249: (0.07999999821186066, 0.07199999839067459, -1.0, -1.0),  # New Elian Kingdom Cavalry 3pc 4* Hit
    160436225: (0.09000000357627869, 0.08100000321865082, -1.0, -1.0),  # Sione's Ominous Prophecy 2pc 4* Hit
    # Flat MP (x3) -- 26 rows
    25759748: (25.0, 75.0, -1.0, -1.0),  # Wisdom 2pc no tier MP
    134221849: (6.0, 18.0, -1.0, -1.0),  # Platinum Effect 1pc no tier MP
    134221865: (8.0, 24.0, -1.0, -1.0),  # Platinum Effect 1pc no tier MP
    134221881: (10.0, 30.0, -1.0, -1.0),  # Platinum Effect 1pc no tier MP
    134221897: (12.0, 36.0, -1.0, -1.0),  # Platinum Effect 1pc no tier MP
    134221913: (14.0, 42.0, -1.0, -1.0),  # Platinum Effect 1pc no tier MP
    152047617: (24.0, 43.199999999999996, -1.0, -1.0),  # Ketarh Apprentice 2pc 4* MP
    152047718: (25.0, 56.25, -1.0, -1.0),  # Battle Priest 3pc 5* MP
    152080387: (6.0, 10.799999999999999, -1.0, -1.0),  # Lucid Recruit's Combat Equipment 2pc 3* MP
    152080388: (9.0, 16.2, -1.0, -1.0),  # Lucid Recruit's Combat Equipment 3pc 3* MP
    153096243: (23.0, 41.4, -1.0, -1.0),  # Shadow Death Band 2pc 4* MP
    153096297: (35.0, 78.75, -1.0, -1.0),  # Dreamy as Dreams 2pc 5* MP
    153128963: (8.0, 14.399999999999999, -1.0, -1.0),  # Lucid Soldier Combat Equipment 2pc 3* MP
    153128964: (12.0, 21.599999999999998, -1.0, -1.0),  # Lucid Soldier Combat Equipment 3pc 3* MP
    153620481: (23.0, 41.4, -1.0, -1.0),  # Ancient Witch's Curse 2pc 4* MP
    154145346: (15.0, 45.0, -1.0, -1.0),  # Mysterious Guide 2pc 6* MP
    154177539: (10.0, 18.0, -1.0, -1.0),  # Lucid Cadet Combat Equipment 2pc 3* MP
    154177540: (15.0, 27.0, -1.0, -1.0),  # Lucid Cadet Combat Equipment 3pc 3* MP
    154275841: (32.0, 96.0, -1.0, -1.0),  # Lumen Hymn 2pc 6* MP
    154406913: (32.0, 57.599999999999994, -1.0, -1.0),  # Pacifist 2pc 4* MP
    155226115: (12.0, 21.599999999999998, -1.0, -1.0),  # Lucid Sergeant Combat Equipment 2pc 3* MP
    155226116: (18.0, 32.4, -1.0, -1.0),  # Lucid Sergeant Combat Equipment 3pc 3* MP
    156241921: (28.0, 50.4, -1.0, -1.0),  # Vulcan Essence 2pc 4* MP
    156241959: (5.0, 9.0, 50.0, 90.0),  # Mantra of Awakening 2pc 4* MP
    156274691: (14.0, 42.0, -1.0, -1.0),  # Christmas Wonder 3pc 6* MP
    156274692: (21.0, 37.8, -1.0, -1.0),  # Lucid Officer Combat Equipment 3pc 3* MP
    # MP regen (x3) -- 15 rows
    21499912: (15.0, 45.0, -1.0, -1.0),  # Yeka Here, Yeka There 1pc no tier MPRegen
    21499913: (15.0, 45.0, -1.0, -1.0),  # Yeka Here, Yeka There 1pc no tier MPRegen
    151523329: (8.0, 14.399999999999999, -1.0, -1.0),  # Witch's Tool 2pc 4* MPRegen
    152113153: (8.0, 14.399999999999999, -1.0, -1.0),  # Ketarh Apprentice 3pc 4* MPRegen
    154144914: (10.0, 30.0, -1.0, -1.0),  # Wanted Reaper 2pc 6* MPRegen
    154145152: (9.0, 20.25, -1.0, -1.0),  # Take Care of Summer 3pc 5* MPRegen
    154145159: (15.0, 45.0, -1.0, -1.0),  # Mana Storage 2pc 6* MPRegen
    154145347: (10.0, 30.0, -1.0, -1.0),  # Mysterious Guide 2pc 6* MPRegen
    155193393: (9.0, 16.2, -1.0, -1.0),  # Star Song 2pc 4* MPRegen
    155193427: (6.0, 13.5, -1.0, -1.0),  # Separation Anxiety 2pc 5* MPRegen
    156242065: (10.0, 22.5, -1.0, -1.0),  # Secret Experiment 2pc 5* MPRegen
    157814785: (8.0, 14.399999999999999, -1.0, -1.0),  # Ketarh's Secret 2pc 4* MPRegen
    160567297: (12.0, 21.599999999999998, -1.0, -1.0),  # Hellish Flame's Guide 2pc 4* MPRegen
    160698369: (7.0, 12.6, -1.0, -1.0),  # Revelation of the Great Universe 2pc 4* MPRegen
    160703575: (70.0, 210.0, -1.0, -1.0),  # Break The Rules 2pc 6* MPRegen
    # Flat Final Power (x50) -- 18 rows
    134221843: (45.0, 2250.0, -1.0, -1.0),  # Platinum Effect 1pc no tier FinalPowerFlat
    134221859: (90.0, 4500.0, -1.0, -1.0),  # Platinum Effect 1pc no tier FinalPowerFlat
    134221875: (157.0, 7850.0, -1.0, -1.0),  # Platinum Effect 1pc no tier FinalPowerFlat
    134221891: (247.0, 12350.0, -1.0, -1.0),  # Platinum Effect 1pc no tier FinalPowerFlat
    134221907: (360.0, 18000.0, -1.0, -1.0),  # Platinum Effect 1pc no tier FinalPowerFlat
    151588865: (950.0, 28500.0, -1.0, -1.0),  # Witch's Tool 3pc 4* FinalPowerFlat
    152047664: (1460.0, 54750.0, -1.0, -1.0),  # Transform! Magic Girl! 3pc 5* FinalPowerFlat
    152244225: (820.0, 24600.0, -1.0, -1.0),  # Battlefield Healer 3pc 4* FinalPowerFlat
    153096244: (1300.0, 39000.0, -1.0, -1.0),  # Shadow Death Band 3pc 4* FinalPowerFlat
    153423873: (550.0, 20625.0, 3300.0, 123750.0),  # Super Ranger: Red 3pc 5* FinalPowerFlat
    153686017: (1780.0, 53400.0, -1.0, -1.0),  # Ancient Witch's Curse 3pc 4* FinalPowerFlat
    154472449: (1550.0, 46500.0, -1.0, -1.0),  # Pacifist 3pc 4* FinalPowerFlat
    156307457: (2610.0, 78300.0, -1.0, -1.0),  # Vulcan Essence 3pc 4* FinalPowerFlat
    157487105: (3580.0, 107400.0, -1.0, -1.0),  # Super Ranger: Black 3pc 4* FinalPowerFlat
    157880321: (3820.0, 114600.0, -1.0, -1.0),  # Ketarh's Secret 3pc 4* FinalPowerFlat
    158404609: (5010.0, 187875.0, -1.0, -1.0),  # Ancestor's Voice 3pc 5* FinalPowerFlat
    159846401: (1055.0, 39562.5, 7385.0, 276937.5),  # Legacy of the High Humans 3pc 5* FinalPowerFlat
    160632833: (5823.0, 174690.0, -1.0, -1.0),  # Hellish Flame's Guide 3pc 4* FinalPowerFlat
}

#: clone effect_id -> (source effect_id, patched value, patched cap, set group, skill).
FLAT_CLONES: dict[int, tuple[int, float, float]] = {
    161026100: (156241968, 0.30000000447034836, -1.0),  # group 5015, skill 12603440
    161026101: (156241969, 53812.5, -1.0),  # group 5015, skill 12603441
    161026102: (156274690, 70996.8, -1.0),  # group 5901, skill 12605698
    161026103: (156274691, 25.2, -1.0),  # group 5902, skill 12605699
    161026104: (158928897, 75936.0, -1.0),  # group 4010, skill 12583040
}

#: skillId -> {effect field: (stock effect id, clone effect id)} (lower-tier sets).
SKILL_REPOINTS: dict[int, dict[str, tuple[int, int]]] = {
    12583040: {"_effect01": (158928897, 161026104)},
    12603440: {"_effect01": (156241968, 161026100)},
    12603441: {"_effect01": (156241969, 161026101)},
    12605698: {"_effect01": (156274690, 161026102)},
    12605699: {"_effect01": (156274691, 161026103)},
}

#: 6-star skills that must keep pointing at the stock row of a cloned effect.
STOCK_BOUND_SKILLS: dict[int, dict[str, int]] = {
    12603525: {"_effect01": 156274690},
    12603526: {"_effect01": 156274691},
    12603543: {"_effect01": 156241969},
    12603657: {"_effect01": 158928897},
    12603664: {"_effect01": 156241968},
    12603666: {"_effect01": 156241969},
}

#: rows the localized tables do not ship at all (keyed by bundle suffix).
ABSENT_ROWS: dict[str, frozenset[int]] = {
    "german": frozenset({19342425, 153101569, 160703575}),
    "spanish": frozenset({19342425, 153101569, 160703575}),
    "thai": frozenset({19342425, 153101569, 160703575}),
    "vietnamese": frozenset({19342425, 153101569, 156274741, 156274742, 156274744, 156274745, 156274752, 160703575}),
}

#: skillId -> ((stock literal, patched literal), ...) for tooltips that hardcode the cap.
TOOLTIP_LITERALS: dict[int, tuple[tuple[int, int], ...]] = {
    12587074: ((2500, 46875), (1000, 46875)),  # Primitive Vital Force: cap 2,500 x25 x0.75
    12597286: ((3200, 2000),),  # Irresistible Power: stale 3,200 -> cap 0.10 x2 = 2,000
}

PLACEHOLDER_TOOLTIP = "-1"


#: effect_id -> (_skillEffectType, _parameterKind, _effectValueType).
EXPECTED_ROW_SPEC: dict[int, tuple[int, int, int]] = {
    18223174: (15, 4, 4),
    18354280: (17, 0, 1),
    18354297: (17, 0, 1),
    18354326: (17, 0, 1),
    18354328: (17, 0, 1),
    18354329: (17, 0, 1),
    19140888: (23, 3, 4),
    19337255: (26, 7, 1),
    19342425: (26, 7, 1),
    21499912: (47, 255, 1),
    21499913: (47, 255, 1),
    25759748: (88, 255, 1),
    134221843: (69, 255, 1),
    134221844: (29, 5, 4),
    134221846: (15, 4, 4),
    134221847: (26, 7, 1),
    134221848: (56, 3, 4),
    134221849: (88, 255, 1),
    134221859: (69, 255, 1),
    134221860: (29, 5, 4),
    134221862: (15, 4, 4),
    134221863: (26, 7, 1),
    134221864: (56, 3, 4),
    134221865: (88, 255, 1),
    134221875: (69, 255, 1),
    134221876: (29, 5, 4),
    134221878: (15, 4, 4),
    134221879: (26, 7, 1),
    134221880: (56, 3, 4),
    134221881: (88, 255, 1),
    134221891: (69, 255, 1),
    134221892: (29, 5, 4),
    134221894: (15, 4, 4),
    134221895: (26, 7, 1),
    134221896: (56, 3, 4),
    134221897: (88, 255, 1),
    134221907: (69, 255, 1),
    134221908: (29, 5, 4),
    134221910: (15, 4, 4),
    134221911: (26, 7, 1),
    134221912: (56, 3, 4),
    134221913: (88, 255, 1),
    150999041: (26, 7, 1),
    151130113: (17, 0, 1),
    151195649: (15, 4, 4),
    151261185: (26, 7, 1),
    151523329: (47, 255, 1),
    151588865: (69, 255, 1),
    152047617: (88, 255, 1),
    152047649: (56, 3, 4),
    152047651: (29, 5, 4),
    152047653: (56, 3, 4),
    152047655: (29, 5, 4),
    152047657: (26, 7, 1),
    152047664: (69, 255, 1),
    152047665: (17, 0, 1),
    152047666: (29, 5, 4),
    152047669: (80, 255, 4),
    152047671: (15, 4, 4),
    152047672: (15, 4, 4),
    152047673: (17, 0, 1),
    152047680: (17, 0, 1),
    152047681: (56, 3, 4),
    152047683: (17, 0, 1),
    152047684: (56, 3, 4),
    152047685: (56, 3, 4),
    152047686: (17, 0, 1),
    152047687: (56, 3, 4),
    152047703: (43, 255, 1),
    152047705: (17, 0, 1),
    152047715: (56, 3, 4),
    152047718: (88, 255, 1),
    152047746: (15, 4, 4),
    152047762: (17, 0, 1),
    152080385: (26, 7, 1),
    152080386: (26, 7, 1),
    152080387: (88, 255, 1),
    152080388: (88, 255, 1),
    152080389: (17, 0, 1),
    152080390: (17, 0, 1),
    152080391: (56, 3, 4),
    152080392: (56, 3, 4),
    152080393: (15, 4, 4),
    152080400: (15, 4, 4),
    152080401: (29, 5, 4),
    152080402: (29, 5, 4),
    152080403: (80, 255, 4),
    152080404: (80, 255, 4),
    152080416: (17, 0, 1),
    152080417: (26, 7, 1),
    152113153: (47, 255, 1),
    152178689: (56, 3, 4),
    152244225: (69, 255, 1),
    152309761: (17, 0, 1),
    152440833: (80, 255, 4),
    152571905: (80, 255, 4),
    153096193: (17, 0, 1),
    153096233: (56, 3, 4),
    153096243: (88, 255, 1),
    153096244: (69, 255, 1),
    153096245: (26, 7, 1),
    153096246: (17, 0, 1),
    153096249: (56, 3, 4),
    153096256: (15, 4, 4),
    153096257: (80, 255, 4),
    153096259: (15, 4, 4),
    153096261: (56, 3, 4),
    153096262: (56, 3, 4),
    153096263: (26, 7, 1),
    153096264: (26, 7, 1),
    153096265: (56, 3, 4),
    153096275: (56, 3, 4),
    153096277: (56, 3, 4),
    153096278: (26, 7, 1),
    153096279: (56, 3, 4),
    153096297: (88, 255, 1),
    153096308: (29, 5, 4),
    153096324: (29, 5, 4),
    153096450: (17, 0, 1),
    153096451: (26, 7, 1),
    153096454: (26, 7, 1),
    153096456: (26, 7, 1),
    153101569: (15, 4, 4),
    153128961: (26, 7, 1),
    153128962: (26, 7, 1),
    153128963: (88, 255, 1),
    153128964: (88, 255, 1),
    153128965: (17, 0, 1),
    153128966: (17, 0, 1),
    153128967: (56, 3, 4),
    153128968: (56, 3, 4),
    153128969: (15, 4, 4),
    153128976: (15, 4, 4),
    153128977: (29, 5, 4),
    153128978: (29, 5, 4),
    153128979: (80, 255, 4),
    153128980: (80, 255, 4),
    153161729: (15, 4, 4),
    153292801: (80, 255, 4),
    153358337: (17, 0, 1),
    153423873: (69, 255, 1),
    153554946: (29, 5, 4),
    153620481: (88, 255, 1),
    153686017: (69, 255, 1),
    154144806: (15, 4, 4),
    154144808: (17, 0, 1),
    154144817: (29, 5, 4),
    154144818: (17, 0, 1),
    154144819: (15, 4, 4),
    154144820: (17, 0, 1),
    154144821: (15, 4, 4),
    154144822: (17, 0, 1),
    154144823: (15, 4, 4),
    154144833: (26, 7, 1),
    154144834: (80, 255, 4),
    154144835: (17, 0, 1),
    154144836: (15, 4, 4),
    154144838: (17, 0, 1),
    154144839: (29, 5, 4),
    154144840: (56, 3, 4),
    154144841: (26, 7, 1),
    154144848: (15, 4, 4),
    154144849: (17, 0, 1),
    154144853: (17, 0, 1),
    154144854: (29, 5, 4),
    154144856: (15, 4, 4),
    154144857: (56, 3, 4),
    154144864: (17, 0, 1),
    154144865: (17, 0, 1),
    154144869: (17, 0, 1),
    154144870: (26, 7, 1),
    154144881: (29, 5, 4),
    154144882: (29, 5, 4),
    154144883: (29, 5, 4),
    154144884: (29, 5, 4),
    154144885: (17, 0, 1),
    154144886: (17, 0, 1),
    154144887: (15, 4, 4),
    154144896: (80, 255, 4),
    154144898: (17, 0, 1),
    154144899: (15, 4, 4),
    154144904: (80, 255, 4),
    154144905: (17, 0, 1),
    154144912: (56, 3, 4),
    154144914: (47, 255, 1),
    154144915: (15, 4, 4),
    154144917: (15, 4, 4),
    154144920: (26, 7, 1),
    154144921: (56, 3, 4),
    154145024: (26, 7, 1),
    154145026: (17, 0, 1),
    154145027: (80, 255, 4),
    154145031: (26, 7, 1),
    154145032: (17, 0, 1),
    154145033: (15, 4, 4),
    154145044: (15, 4, 4),
    154145047: (29, 5, 4),
    154145048: (56, 3, 4),
    154145049: (26, 7, 1),
    154145077: (56, 3, 4),
    154145112: (15, 4, 4),
    154145113: (56, 3, 4),
    154145141: (56, 3, 4),
    154145145: (15, 4, 4),
    154145152: (47, 255, 1),
    154145153: (29, 5, 4),
    154145156: (56, 3, 4),
    154145159: (47, 255, 1),
    154145296: (17, 0, 1),
    154145328: (15, 4, 4),
    154145346: (88, 255, 1),
    154145347: (47, 255, 1),
    154177537: (26, 7, 1),
    154177538: (26, 7, 1),
    154177539: (88, 255, 1),
    154177540: (88, 255, 1),
    154177541: (17, 0, 1),
    154177542: (17, 0, 1),
    154177543: (56, 3, 4),
    154177544: (56, 3, 4),
    154177545: (15, 4, 4),
    154177552: (15, 4, 4),
    154177553: (29, 5, 4),
    154177554: (29, 5, 4),
    154177555: (80, 255, 4),
    154177556: (80, 255, 4),
    154210305: (26, 7, 1),
    154275841: (88, 255, 1),
    154341378: (17, 0, 1),
    154406913: (88, 255, 1),
    154472449: (69, 255, 1),
    154603522: (17, 0, 1),
    154669057: (17, 0, 1),
    154734593: (26, 7, 1),
    155193345: (17, 0, 1),
    155193377: (80, 255, 4),
    155193381: (29, 5, 4),
    155193383: (26, 7, 1),
    155193384: (56, 3, 4),
    155193392: (17, 0, 1),
    155193393: (47, 255, 1),
    155193396: (56, 3, 4),
    155193397: (17, 0, 1),
    155193399: (17, 0, 1),
    155193400: (15, 4, 4),
    155193401: (15, 4, 4),
    155193408: (17, 0, 1),
    155193409: (17, 0, 1),
    155193410: (56, 3, 4),
    155193413: (17, 0, 1),
    155193415: (26, 7, 1),
    155193417: (56, 3, 4),
    155193425: (15, 4, 4),
    155193426: (26, 7, 1),
    155193427: (47, 255, 1),
    155193428: (26, 7, 1),
    155193430: (17, 0, 1),
    155193431: (26, 7, 1),
    155193440: (17, 0, 1),
    155193446: (17, 0, 1),
    155193448: (56, 3, 4),
    155193449: (56, 3, 4),
    155193459: (17, 0, 1),
    155193480: (17, 0, 1),
    155193481: (56, 3, 4),
    155193600: (29, 5, 4),
    155226113: (26, 7, 1),
    155226114: (26, 7, 1),
    155226115: (88, 255, 1),
    155226116: (88, 255, 1),
    155226117: (17, 0, 1),
    155226118: (17, 0, 1),
    155226119: (56, 3, 4),
    155226120: (56, 3, 4),
    155226121: (15, 4, 4),
    155226128: (15, 4, 4),
    155226129: (29, 5, 4),
    155226130: (29, 5, 4),
    155226131: (80, 255, 4),
    155226132: (80, 255, 4),
    155389953: (29, 5, 4),
    155455489: (26, 7, 1),
    155521025: (17, 0, 1),
    155586561: (56, 3, 4),
    155652097: (29, 5, 4),
    155783169: (80, 255, 4),
    156241921: (88, 255, 1),
    156241958: (17, 0, 1),
    156241959: (88, 255, 1),
    156241960: (17, 0, 1),
    156241968: (56, 3, 4),
    156241969: (17, 0, 1),
    156241975: (15, 4, 4),
    156241976: (17, 0, 1),
    156241977: (26, 7, 1),
    156241985: (56, 3, 4),
    156241986: (26, 7, 1),
    156241987: (17, 0, 1),
    156241988: (26, 7, 1),
    156241989: (15, 4, 4),
    156241990: (15, 4, 4),
    156241992: (56, 3, 4),
    156241993: (56, 3, 4),
    156242000: (29, 5, 4),
    156242001: (29, 5, 4),
    156242004: (17, 0, 1),
    156242006: (26, 7, 1),
    156242007: (17, 0, 1),
    156242008: (56, 3, 4),
    156242017: (17, 0, 1),
    156242037: (26, 7, 1),
    156242038: (15, 4, 4),
    156242039: (15, 4, 4),
    156242053: (56, 3, 4),
    156242065: (47, 255, 1),
    156242069: (56, 3, 4),
    156242070: (17, 0, 1),
    156242176: (17, 0, 1),
    156274689: (26, 7, 1),
    156274690: (26, 7, 1),
    156274691: (88, 255, 1),
    156274692: (88, 255, 1),
    156274693: (17, 0, 1),
    156274694: (17, 0, 1),
    156274695: (56, 3, 4),
    156274696: (56, 3, 4),
    156274697: (15, 4, 4),
    156274704: (15, 4, 4),
    156274705: (29, 5, 4),
    156274706: (29, 5, 4),
    156274707: (80, 255, 4),
    156274708: (80, 255, 4),
    156274713: (29, 5, 4),
    156274722: (56, 3, 4),
    156274728: (15, 4, 4),
    156274741: (17, 0, 1),
    156274742: (15, 4, 4),
    156274744: (29, 5, 4),
    156274745: (56, 3, 4),
    156274752: (26, 7, 1),
    156307457: (69, 255, 1),
    156372993: (15, 4, 4),
    156438529: (17, 0, 1),
    156504065: (80, 255, 4),
    156569601: (17, 0, 1),
    156766209: (17, 0, 1),
    156831745: (15, 4, 4),
    157356033: (15, 4, 4),
    157421569: (56, 3, 4),
    157487105: (69, 255, 1),
    157618177: (26, 7, 1),
    157683713: (17, 0, 1),
    157749249: (80, 255, 4),
    157814785: (47, 255, 1),
    157880321: (69, 255, 1),
    158339073: (17, 0, 1),
    158404609: (69, 255, 1),
    158535681: (29, 5, 4),
    158666753: (26, 7, 1),
    158732289: (26, 7, 1),
    158863361: (26, 7, 1),
    158928897: (26, 7, 1),
    159584257: (15, 4, 4),
    159715329: (26, 7, 1),
    159780865: (17, 0, 1),
    159813664: (17, 0, 1),
    159846401: (69, 255, 1),
    159977473: (26, 7, 1),
    160436225: (80, 255, 4),
    160501761: (15, 4, 4),
    160567297: (47, 255, 1),
    160632833: (69, 255, 1),
    160698369: (47, 255, 1),
    160703575: (47, 255, 1),
    160763905: (17, 0, 1),
    160829441: (17, 0, 1),
    160894977: (15, 4, 4),
    160894978: (15, 4, 4),
}

#: ``SkillEffectTable._parameterKind`` -> family for ``StatUp`` (56) rows.
_PARAM_FAMILY: dict[int, str] = {0: "Atk", 7: "HP", 3: "Def", 4: "Crit", 5: "Dodge", 1: "MPRegen"}

#: ``SkillEffectTable._skillEffectType`` -> family for the dedicated flat rows.
_TYPE_FAMILY: dict[int, str] = {
    17: "Atk", 43: "Atk", 74: "Atk", 26: "HP", 23: "Def", 15: "Crit", 70: "Crit",
    114: "Crit", 29: "Dodge", 80: "Hit", 81: "Hit", 88: "MP", 47: "MPRegen",
    69: "FinalPowerFlat",
}



def _f32(value: float) -> float:
    return float(struct.unpack("<f", struct.pack("<f", value))[0])


def _close(actual: Any, expected: float) -> bool:
    try:
        value = float(actual)
    except (TypeError, ValueError):
        return False
    return abs(value - expected) <= max(1e-6, abs(expected) * 1e-6)


def _locale_suffix(path: str, pattern: re.Pattern[str]) -> str:
    match = pattern.fullmatch(path)
    if match is None or match.group(1) not in SUPPORTED_LOCALES:
        raise ValueError(f"Unsupported bundle path: {path}")
    return match.group(1)


def _unique_row(rows: list[dict[str, Any]], effect_id: int, path: str) -> dict[str, Any]:
    matches = [row for row in rows if row.get("_skillEffectId") == effect_id]
    if len(matches) != 1:
        raise ValueError(
            f"flat effect {effect_id} appears {len(matches)} times in {path}"
        )
    return matches[0]


def _row_family(effect_type: Any, kind: Any) -> str | None:
    if not isinstance(effect_type, int):
        return None
    if effect_type == 56:
        return _PARAM_FAMILY.get(int(kind)) if isinstance(kind, int) else None
    return _TYPE_FAMILY.get(effect_type)


def _assert_supported_row(row: dict[str, Any], effect_id: int, path: str) -> None:
    """Assert the row is still the exact flat row this feature expects."""
    effect_type = row.get("_skillEffectType")
    kind = row.get("_parameterKind")
    value_type = row.get("_effectValueType")
    family = _row_family(effect_type, kind)
    allowed = (1,) if family == "FinalPowerFlat" else (1, 4)
    if family is None or value_type not in allowed:
        raise ValueError(
            f"flat effect {effect_id} in {path} is no longer a supported flat row "
            f"(type={effect_type!r}, kind={kind!r}, value_type={value_type!r})"
        )
    expected = EXPECTED_ROW_SPEC.get(effect_id)
    if expected is not None and (effect_type, kind, value_type) != expected:
        raise ValueError(
            f"flat effect {effect_id} in {path} changed its row shape: "
            f"{(effect_type, kind, value_type)!r} (expected {expected!r})"
        )


def _mutate_effect_rows(rows: list[dict[str, Any]], path: str) -> int:
    """Scale the flat set rows and caps, clone the five shared rows."""
    locale = _locale_suffix(path, SKILLEFFECT_PATH_RE)
    absent = ABSENT_ROWS.get(locale, frozenset())
    changed = 0

    for effect_id, (stock, target, stock_cap, target_cap) in FLAT_TARGETS.items():
        matches = [row for row in rows if row.get("_skillEffectId") == effect_id]
        if not matches:
            if effect_id in absent:
                continue
            raise ValueError(f"flat effect {effect_id} missing in {path}")
        if len(matches) != 1:
            raise ValueError(
                f"flat effect {effect_id} appears {len(matches)} times in {path}"
            )
        row = matches[0]
        _assert_supported_row(row, effect_id, path)
        current = row.get("_effectValue")
        if not _close(current, target):
            if not _close(current, stock):
                raise ValueError(
                    f"unexpected stock value for flat effect {effect_id} in {path}: "
                    f"{current!r}"
                )
            row["_effectValue"] = _f32(target)
            changed += 1
        cap = row.get("_maxParameterValue")
        if stock_cap >= 0:
            if not _close(cap, target_cap):
                if not _close(cap, stock_cap):
                    raise ValueError(
                        f"unexpected stock cap for flat effect {effect_id} in {path}: "
                        f"{cap!r}"
                    )
                row["_maxParameterValue"] = _f32(target_cap)
                changed += 1
        elif not _close(cap, -1.0):
            raise ValueError(
                f"flat effect {effect_id} in {path} grew a cap: {cap!r}"
            )

    for clone_id, (source_id, target, target_cap) in FLAT_CLONES.items():
        existing = [row for row in rows if row.get("_skillEffectId") == clone_id]
        if existing:
            if len(existing) != 1:
                raise ValueError(
                    f"clone effect {clone_id} appears {len(existing)} times in {path}"
                )
            if not _close(existing[0].get("_effectValue"), target):
                raise ValueError(
                    f"clone effect {clone_id} in {path} has value "
                    f"{existing[0].get('_effectValue')!r} (expected {target})"
                )
            continue
        source = _unique_row(rows, source_id, path)
        _assert_supported_row(source, source_id, path)
        clone = copy.deepcopy(source)
        clone["_skillEffectId"] = clone_id
        clone["_effectValue"] = _f32(target)
        if target_cap >= 0:
            clone["_maxParameterValue"] = _f32(target_cap)
        rows.append(clone)
        changed += 1

    return changed


def _literal_pattern(value: int) -> re.Pattern[str]:
    plain = str(value)
    grouped = f"{value:,}"
    alternatives = (
        re.escape(plain) if grouped == plain
        else f"{re.escape(grouped)}|{re.escape(plain)}"
    )
    return re.compile(rf"(?<![\d,])(?:{alternatives})(?!\d)")


def _rewrite_tooltip(tooltip: str, pairs: tuple[tuple[int, int], ...]) -> str:
    text = tooltip
    for stock, target in pairs:
        pattern = _literal_pattern(stock)

        def _replace(match: re.Match[str], _target: int = target) -> str:
            return f"{_target:,}" if "," in match.group(0) else str(_target)

        text = pattern.sub(_replace, text)
    return text


def _mutate_skill_rows(rows: list[dict[str, Any]], path: str) -> int:
    """Repoint the lower-tier set skills to the clones and fix the literal caps."""
    changed = 0

    for skill_id, repoints in SKILL_REPOINTS.items():
        row = _unique_row_skill(rows, skill_id, path)
        for field, (stock, clone) in repoints.items():
            current = row.get(field)
            if current == clone:
                continue
            if current != stock:
                raise ValueError(
                    f"skill {skill_id} in {path} binds {field}={current!r} "
                    f"(expected {stock} or {clone})"
                )
            row[field] = clone
            changed += 1

    for skill_id, stock_fields in STOCK_BOUND_SKILLS.items():
        row = _unique_row_skill(rows, skill_id, path)
        for field, expected in stock_fields.items():
            if row.get(field) != expected:
                raise ValueError(
                    f"skill {skill_id} in {path} binds {field}={row.get(field)!r} "
                    f"(expected stock {expected})"
                )

    for skill_id, pairs in TOOLTIP_LITERALS.items():
        matches = [row for row in rows if row.get("_skillId") == skill_id]
        if not matches:
            continue
        row = matches[0]
        tooltip = row.get("_tooltip")
        if tooltip is None or str(tooltip) == PLACEHOLDER_TOOLTIP:
            continue
        text = str(tooltip)
        rewritten = _rewrite_tooltip(text, pairs)
        if rewritten != text:
            row["_tooltip"] = rewritten
            changed += 1

    return changed


def _unique_row_skill(
    rows: list[dict[str, Any]], skill_id: int, path: str
) -> dict[str, Any]:
    matches = [row for row in rows if row.get("_skillId") == skill_id]
    if len(matches) != 1:
        raise ValueError(f"skill {skill_id} appears {len(matches)} times in {path}")
    return matches[0]


def prepare_equipment_flat_rebalance_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare the eight localized effect and skill tables for feature 03.18."""
    from core.alex_rebalance import _save_and_verify_bundle

    names = archive.namelist()
    effect_paths = sorted(p for p in names if SKILLEFFECT_PATH_RE.fullmatch(p))
    skill_paths = sorted(p for p in names if SKILLDATA_PATH_RE.fullmatch(p))
    if len(effect_paths) != EXPECTED_BUNDLES:
        raise ValueError(
            f"Expected {EXPECTED_BUNDLES} localized skilleffecttable bundles, "
            f"found {len(effect_paths)}"
        )
    if len(skill_paths) != EXPECTED_BUNDLES:
        raise ValueError(
            f"Expected {EXPECTED_BUNDLES} localized skilldata bundles, "
            f"found {len(skill_paths)}"
        )

    def read_source(path: str) -> bytes:
        if existing_replacements and path in existing_replacements:
            return existing_replacements[path]
        return archive.read(path)

    replacements: dict[str, bytes] = {}

    for path in effect_paths:
        def mutate_effects(
            rows: list[dict[str, Any]], _path: str = path
        ) -> tuple[bool, list[dict[str, Any]]]:
            return _mutate_effect_rows(rows, _path) > 0, rows

        patched = _save_and_verify_bundle(path, read_source(path), mutate_effects)
        if patched is not None:
            replacements[path] = patched

    for path in skill_paths:
        def mutate_skills(
            rows: list[dict[str, Any]], _path: str = path
        ) -> tuple[bool, list[dict[str, Any]]]:
            return _mutate_skill_rows(rows, _path) > 0, rows

        patched = _save_and_verify_bundle(path, read_source(path), mutate_skills)
        if patched is not None:
            replacements[path] = patched

    return replacements


def _load_rows(source: bytes) -> list[dict[str, Any]]:
    import UnityPy

    from core.apk_tooling import _decrypt_datatable

    clear, _key, _iv = _decrypt_datatable(source)
    objects = [o for o in UnityPy.load(clear).objects if o.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count: {len(objects)}")
    return objects[0].read_typetree().get("_data") or []


def inspect_equipment_flat_rebalance_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verify feature 03.18 across the sixteen localized bundles."""
    try:
        names = archive.namelist()
        effect_paths = sorted(p for p in names if SKILLEFFECT_PATH_RE.fullmatch(p))
        skill_paths = sorted(p for p in names if SKILLDATA_PATH_RE.fullmatch(p))
        if len(effect_paths) != EXPECTED_BUNDLES:
            return False, (
                f"expected {EXPECTED_BUNDLES} skilleffecttable bundles, "
                f"found {len(effect_paths)}"
            )
        if len(skill_paths) != EXPECTED_BUNDLES:
            return False, (
                f"expected {EXPECTED_BUNDLES} skilldata bundles, found {len(skill_paths)}"
            )

        for path in effect_paths:
            locale = _locale_suffix(path, SKILLEFFECT_PATH_RE)
            absent = ABSENT_ROWS.get(locale, frozenset())
            rows = _load_rows(archive.read(path))
            by_id: dict[int, dict[str, Any]] = {
                int(row["_skillEffectId"]): row
                for row in rows
                if row.get("_skillEffectId") is not None
            }
            for effect_id, (_stock, target, stock_cap, target_cap) in FLAT_TARGETS.items():
                row = by_id.get(effect_id)
                if row is None:
                    if effect_id in absent:
                        continue
                    return False, f"flat effect {effect_id} missing in {path}"
                if not _close(row.get("_effectValue"), target):
                    return False, (
                        f"flat effect {effect_id} is {row.get('_effectValue')!r} in {path}"
                    )
                expected_cap = target_cap if stock_cap >= 0 else -1.0
                if not _close(row.get("_maxParameterValue"), expected_cap):
                    return False, (
                        f"flat effect {effect_id} cap is "
                        f"{row.get('_maxParameterValue')!r} in {path}"
                    )
            for clone_id, (source_id, target, target_cap) in FLAT_CLONES.items():
                row = by_id.get(clone_id)
                if row is None:
                    return False, f"clone effect {clone_id} missing in {path}"
                if not _close(row.get("_effectValue"), target):
                    return False, (
                        f"clone effect {clone_id} is {row.get('_effectValue')!r} in {path}"
                    )
                if not _close(row.get("_maxParameterValue"), target_cap):
                    return False, f"clone effect {clone_id} cap moved in {path}"
                if row.get("_skillEffectType") != by_id[source_id].get("_skillEffectType"):
                    return False, f"clone effect {clone_id} has wrong type in {path}"

        for path in skill_paths:
            rows = _load_rows(archive.read(path))
            by_skill: dict[int, dict[str, Any]] = {
                int(row["_skillId"]): row
                for row in rows
                if row.get("_skillId") is not None
            }
            for skill_id, repoints in SKILL_REPOINTS.items():
                row = by_skill.get(skill_id)
                if row is None:
                    return False, f"lower-tier skill {skill_id} missing in {path}"
                for field, (_stock, clone) in repoints.items():
                    if row.get(field) != clone:
                        return False, f"skill {skill_id} does not bind {clone} in {path}"
            for skill_id, stock_fields in STOCK_BOUND_SKILLS.items():
                row = by_skill.get(skill_id)
                if row is None:
                    return False, f"stock-bound skill {skill_id} missing in {path}"
                for field, expected in stock_fields.items():
                    if row.get(field) != expected:
                        return False, f"skill {skill_id} lost stock binding in {path}"
            for skill_id, pairs in TOOLTIP_LITERALS.items():
                row = by_skill.get(skill_id)
                if row is None:
                    continue
                tooltip = row.get("_tooltip")
                if tooltip is None or str(tooltip) == PLACEHOLDER_TOOLTIP:
                    continue
                text = str(tooltip)
                for stock, target in pairs:
                    if _literal_pattern(stock).search(text):
                        return False, (
                            f"stock literal {stock} still in skill {skill_id} of {path}"
                        )
                    if not _literal_pattern(target).search(text):
                        return False, (
                            f"patched literal {target} missing in skill {skill_id} of {path}"
                        )

        return True, (
            "16 bundles verified: 378 flat set rows + 32 caps rescaled, 5 clones, literals"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"Equipment flat-attribute rebalance check failed: {exc}"
