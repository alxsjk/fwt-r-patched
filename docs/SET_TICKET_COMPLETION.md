# Set selection ticket completion inventory (issue #19)

Measured on the reference build (`0.682` offline v1574): `setitemtableenglish.unity3d`, `equiptableenglish.unity3d`, `specialgachalist.unity3d`, `equipselectlist.unity3d`, `equipreward.unity3d`, and the embedded server rotation catalog `fwt_six_star_rotation_pairs` (58 pairs / 116 ★6 sets).

- **Set-ticket code namespace**: the set-ticket lists (`10001`-`10006`, `10010`, `10011`, `10013`) store **BCD-hex set group ids** (group `5005` is `0x5005` = 20485). The piece lists (`10007`-`10009`, `10012`) use direct `equiptable._equipId` codes.
- **Audit split (105 sets)**: `setitemtable._setPreconditionid == 101` identifies hero-exclusive sets (single-hero requirements such as "Ildo only" or "Taehwa only"). The audit contains **24 standard sets** (11 ★4, 13 ★5, 0 ★6) and **81 hero-exclusive sets** (1 ★4, 11 ★5, all 69 missing ★6 sets). By star: ★4 = 11 standard + 1 hero-exclusive; ★5 = 13 standard + 11 hero-exclusive; ★6 = 0 standard + 69 hero-exclusive.
- **Stock ticket behavior**: the stock selection-ticket lists contain **zero** precondition-101 rows. The first 2.5.73 implementation added all 105 sets to the tickets, which reintroduced the 81 hero-exclusive sets; that regression is corrected by the default/opt-in split below.
- **Applied scope for 2.5.73**: feature `03.20` (`--set-ticket-completion`, included in `--all`) adds only the **24 standard** sets to the matching event and regular ticket lists (`10001`/`10004` for ★4, `10002`/`10005` for ★5) as `(1000x, BCD code)` rows: 48 rows. Feature `03.22` (`--hero-exclusive-set-tickets`, opt-in, **not** included in `--all`) restores the **81 hero-exclusive** sets (`10001`/`10004` for ★4, `10002`/`10005` for ★5, `10003`/`10006` for ★6): 162 rows. Both features together produce the full 105-set audit (210 rows). Existing rows are preserved; added rows append in group-id order.
- **Other hero-exclusive sets**: four additional precondition-101 groups (3504 Mad Scientist, 3505 Vivid Claw Mark, 3507 Heir of Flesh and Blood, 4106 Black Dragon's Armament III) are outside the 105-set audit because they already have another acquisition source; they remain unchanged and are not added to the tickets.
- **Event shops and achievements are still unmapped**, so the audit is a floor for those sources. Out of scope: the one ★3 set with no known source and the no-tier (Platinum / Soul Gear) groups. `Sacred Lands` (4028) is covered by feature `03.10` and the rotation and is not listed.
- **Equipment Book**: visibility is handled separately by feature `03.21` (`equiphidetable.unity3d`, clearing the collection-hide flag); see [EQUIPMENT_BOOK_HIDDEN_SETS.md](EQUIPMENT_BOOK_HIDDEN_SETS.md). The server `equip_books` list is only the per-player ownership history, not the book catalogue.
- **Implementation**: features `03.20` and `03.22`, `core/set_ticket_completion.py` and `core/hero_exclusive_set_tickets.py`; `equipselectlist.unity3d` stays in the DEX critical-hash contract.
- **Verification**: `tests/test_set_ticket_completion.py` and `tests/test_hero_exclusive_set_tickets.py` (unit + reference-APK round-trip and composition). Device validation is still pending.

## Missing ★4 sets (12)

| Group | Set | Scope |
|---|---|---|
| `1106` | Survival of the Fittest | Standard (03.20) |
| `1504` | Here Comes the Super Rookie! | Standard (03.20) |
| `2105` | Black Dragon's Armament II | Hero-exclusive (03.22) |
| `2107` | Archangel's Light | Standard (03.20) |
| `2501` | Nephthys Adventurer | Standard (03.20) |
| `2504` | Dasomier Battle Suit (Mass Production Type) | Standard (03.20) |
| `2505` | Pumpkin Ghost Step | Standard (03.20) |
| `3119` | Soul of the Wasteland | Standard (03.20) |
| `3508` | Token of Return | Standard (03.20) |
| `4503` | Phoenix's Apostle | Standard (03.20) |
| `5503` | I'm a Team Player | Standard (03.20) |
| `5504` | Traveler from the East | Standard (03.20) |

## Missing ★5 sets (24)

| Group | Set | Scope |
|---|---|---|
| `1503` | Power of the Ancients | Standard (03.20) |
| `1505` | Blue Moonlight Season | Standard (03.20) |
| `1506` | Thank-you Letter | Standard (03.20) |
| `1507` | Girl Who Dreamed of Freedom | Standard (03.20) |
| `2106` | Hot Hot Summer | Standard (03.20) |
| `3118` | Take Care of Summer | Standard (03.20) |
| `3501` | Sweet and Scary Chocolate Warrior | Standard (03.20) |
| `3506` | Loyard's Star | Hero-exclusive (03.22) |
| `3514` | Separation Anxiety | Hero-exclusive (03.22) |
| `3517` | Diligent Secretary | Hero-exclusive (03.22) |
| `3518` | Reluctant Sparring Partner | Hero-exclusive (03.22) |
| `3521` | Hero's Armament: Conqueror of Battlefield | Hero-exclusive (03.22) |
| `3522` | Hero's Armament: Dragon Master | Hero-exclusive (03.22) |
| `3801` | Warrior's Mindset | Standard (03.20) |
| `3803` | Magic Knight's Class | Hero-exclusive (03.22) |
| `4009` | Undaunted Fighter | Standard (03.20) |
| `4107` | Early Archmage Training | Hero-exclusive (03.22) |
| `4108` | Essentials of Rest | Standard (03.20) |
| `4504` | Winner's Proof | Standard (03.20) |
| `4505` | Dragon's Collection | Hero-exclusive (03.22) |
| `4506` | Defeated Ruler | Hero-exclusive (03.22) |
| `4801` | (unnamed in the English table) | Standard (03.20) |
| `5105` | Black Dragon's Armament IV | Hero-exclusive (03.22) |
| `5107` | Part-time Lifeguard | Standard (03.20) |

## Missing ★6 sets (69)

| Group | Set | Scope |
|---|---|---|
| `3101` | Defender's Burden | Hero-exclusive (03.22) |
| `3102` | Finishing Touch | Hero-exclusive (03.22) |
| `3103` | Fiery Dancer | Hero-exclusive (03.22) |
| `3104` | Doom Bringer | Hero-exclusive (03.22) |
| `3109` | Young, But Not to Be Underestimated | Hero-exclusive (03.22) |
| `3110` | Arrogant Calculation | Hero-exclusive (03.22) |
| `3111` | Gold Dragon's Protection | Hero-exclusive (03.22) |
| `3112` | White Tiger's Pride | Hero-exclusive (03.22) |
| `3113` | Endless Training | Hero-exclusive (03.22) |
| `3114` | Flames of Corruption | Hero-exclusive (03.22) |
| `3115` | Silvery Trust | Hero-exclusive (03.22) |
| `3116` | Charging Girl in Love | Hero-exclusive (03.22) |
| `3117` | Future Resister | Hero-exclusive (03.22) |
| `3124` | Bird Out of Its Nest | Hero-exclusive (03.22) |
| `3126` | Cold Haze | Hero-exclusive (03.22) |
| `3127` | Black Snake's Hunting | Hero-exclusive (03.22) |
| `3128` | Ancient Vampire | Hero-exclusive (03.22) |
| `3131` | Split Personality Crybaby Maid | Hero-exclusive (03.22) |
| `3132` | Conqueror of the North Sea | Hero-exclusive (03.22) |
| `3133` | Pink Pink Pink Bean | Hero-exclusive (03.22) |
| `3134` | Annihilating Darkness | Hero-exclusive (03.22) |
| `3141` | Nomadic Wind | Hero-exclusive (03.22) |
| `3145` | Tiny Tinder | Hero-exclusive (03.22) |
| `3146` | Guard of Determination | Hero-exclusive (03.22) |
| `3147` | Love in the Shadow | Hero-exclusive (03.22) |
| `3148` | Black Snake's Hunting | Hero-exclusive (03.22) |
| `3509` | Roar of Madness | Hero-exclusive (03.22) |
| `3510` | Kneel | Hero-exclusive (03.22) |
| `3511` | Wild Lady | Hero-exclusive (03.22) |
| `3512` | Dragon Incarnate | Hero-exclusive (03.22) |
| `3513` | Irresistible Power | Hero-exclusive (03.22) |
| `3515` | Song of Death | Hero-exclusive (03.22) |
| `3516` | I Like Living Things | Hero-exclusive (03.22) |
| `3519` | Wanted Reaper | Hero-exclusive (03.22) |
| `3520` | Hero of Ikaruga | Hero-exclusive (03.22) |
| `3523` | Hero's Armament: Elf Queen | Hero-exclusive (03.22) |
| `3524` | Hero's Armament: Legendary Thief | Hero-exclusive (03.22) |
| `3525` | Hero's Armament: A Light in the Darkness | Hero-exclusive (03.22) |
| `3526` | Hero's Armament: The Forgotten One | Hero-exclusive (03.22) |
| `3802` | Cat Sidhe Got You! | Hero-exclusive (03.22) |
| `4121` | Volcanic Eruption | Hero-exclusive (03.22) |
| `5120` | Holiday Miracle | Hero-exclusive (03.22) |
| `5121` | Christmas Elf on Vacation | Hero-exclusive (03.22) |
| `5123` | A Dragoon's Legacy | Hero-exclusive (03.22) |
| `5124` | Golden Dragoon Guidance | Hero-exclusive (03.22) |
| `5125` | Technomagic Gear | Hero-exclusive (03.22) |
| `5126` | White Knight's Vow | Hero-exclusive (03.22) |
| `5127` | Lady's Luck | Hero-exclusive (03.22) |
| `5128` | White Snake Vengeance | Hero-exclusive (03.22) |
| `5129` | Ingenious | Hero-exclusive (03.22) |
| `5130` | Grand Magi | Hero-exclusive (03.22) |
| `5131` | Deadeye | Hero-exclusive (03.22) |
| `5132` | A Bard's Tale | Hero-exclusive (03.22) |
| `5133` | Nature's Wrath | Hero-exclusive (03.22) |
| `5134` | Little Medic | Hero-exclusive (03.22) |
| `5135` | Black Magician Girl | Hero-exclusive (03.22) |
| `5136` | Alluring Sorceress | Hero-exclusive (03.22) |
| `5137` | Strange Vagabond | Hero-exclusive (03.22) |
| `5138` | Mischievous Rabbit | Hero-exclusive (03.22) |
| `5139` | Golem's Core | Hero-exclusive (03.22) |
| `5140` | Savage Roar | Hero-exclusive (03.22) |
| `5141` | Silver Glowing | Hero-exclusive (03.22) |
| `5142` | Summer Rose | Hero-exclusive (03.22) |
| `5550` | Rustic Punisher | Hero-exclusive (03.22) |
| `5551` | Echo Assassin | Hero-exclusive (03.22) |
| `5552` | Gentle Gentleman | Hero-exclusive (03.22) |
| `5553` | Lightning Assassin | Hero-exclusive (03.22) |
| `5556` | Clean Sweep | Hero-exclusive (03.22) |
| `5557` | Thousand Swords of Light | Hero-exclusive (03.22) |
