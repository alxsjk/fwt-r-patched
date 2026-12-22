# Set selection ticket completion inventory (issue #19)

Measured on the reference build (`0.682` offline v1574): `setitemtableenglish.unity3d`, `equiptableenglish.unity3d`, `specialgachalist.unity3d`, `equipselectlist.unity3d`, `equipreward.unity3d`, and the embedded server rotation catalog `fwt_six_star_rotation_pairs` (58 pairs / 116 ★6 sets).

- **Set-ticket code namespace**: the set-ticket lists (`10001`-`10006`, `10010`, `10011`, `10013`) store **BCD-hex set group ids** (group `5005` is `0x5005` = 20485). The piece lists (`10007`-`10009`, `10012`) use direct `equiptable._equipId` codes.
- **Remaining sets with no known acquisition source**: 12 ★4, 24 ★5 and 69 ★6 = **105 sets** (105 set groups). 45 of the 114 ★6 groups that had no client-side source are already in the server six-star rotation. `Sacred Lands` (4028) is covered by feature `03.10` and the rotation and is not listed.
- **Event shops and achievements are still unmapped**, so this list is a floor for those sources. Out of scope: the one ★3 set with no known source and the no-tier (Platinum / Soul Gear) groups.
- **Applied scope for 2.5.73**: the maintainer chose the datatable-only ticket path. Each missing group is added to the matching event and regular set-selection ticket lists (`10001`/`10004` for ★4, `10002`/`10005` for ★5, `10003`/`10006` for ★6) as `(1000x, BCD code)` rows. Existing rows are preserved; the added rows are appended in group-id order. The server-side summon pool (144/84 hardcoded rows) and six-star rotation (58 hardcoded pairs) are deferred to a follow-up.
- **Equipment Book**: visibility is handled separately by feature `03.21` (`equiphidetable.unity3d`, clearing the collection-hide flag); see [EQUIPMENT_BOOK_HIDDEN_SETS.md](EQUIPMENT_BOOK_HIDDEN_SETS.md). The server `equip_books` list is only the per-player ownership history, not the book catalogue.
- **Implementation**: feature `03.20` (`--set-ticket-completion`, included in `--all`), `core/set_ticket_completion.py`; `equipselectlist.unity3d` stays in the DEX critical-hash contract.

## Missing ★4 sets (12)

| Group | Set |
|---|---|
| `1106` | Survival of the Fittest |
| `1504` | Here Comes the Super Rookie! |
| `2105` | Black Dragon's Armament II |
| `2107` | Archangel's Light |
| `2501` | Nephthys Adventurer |
| `2504` | Dasomier Battle Suit (Mass Production Type) |
| `2505` | Pumpkin Ghost Step |
| `3119` | Soul of the Wasteland |
| `3508` | Token of Return |
| `4503` | Phoenix's Apostle |
| `5503` | I'm a Team Player |
| `5504` | Traveler from the East |

## Missing ★5 sets (24)

| Group | Set |
|---|---|
| `1503` | Power of the Ancients |
| `1505` | Blue Moonlight Season |
| `1506` | Thank-you Letter |
| `1507` | Girl Who Dreamed of Freedom |
| `2106` | Hot Hot Summer |
| `3118` | Take Care of Summer |
| `3501` | Sweet and Scary Chocolate Warrior |
| `3506` | Loyard's Star |
| `3514` | Separation Anxiety |
| `3517` | Diligent Secretary |
| `3518` | Reluctant Sparring Partner |
| `3521` | Hero's Armament: Conqueror of Battlefield |
| `3522` | Hero's Armament: Dragon Master |
| `3801` | Warrior's Mindset |
| `3803` | Magic Knight's Class |
| `4009` | Undaunted Fighter |
| `4107` | Early Archmage Training |
| `4108` | Essentials of Rest |
| `4504` | Winner's Proof |
| `4505` | Dragon's Collection |
| `4506` | Defeated Ruler |
| `4801` | (unnamed in the English table) |
| `5105` | Black Dragon's Armament IV |
| `5107` | Part-time Lifeguard |

## Missing ★6 sets (69)

| Group | Set |
|---|---|
| `3101` | Defender's Burden |
| `3102` | Finishing Touch |
| `3103` | Fiery Dancer |
| `3104` | Doom Bringer |
| `3109` | Young, But Not to Be Underestimated |
| `3110` | Arrogant Calculation |
| `3111` | Gold Dragon's Protection |
| `3112` | White Tiger's Pride |
| `3113` | Endless Training |
| `3114` | Flames of Corruption |
| `3115` | Silvery Trust |
| `3116` | Charging Girl in Love |
| `3117` | Future Resister |
| `3124` | Bird Out of Its Nest |
| `3126` | Cold Haze |
| `3127` | Black Snake's Hunting |
| `3128` | Ancient Vampire |
| `3131` | Split Personality Crybaby Maid |
| `3132` | Conqueror of the North Sea |
| `3133` | Pink Pink Pink Bean |
| `3134` | Annihilating Darkness |
| `3141` | Nomadic Wind |
| `3145` | Tiny Tinder |
| `3146` | Guard of Determination |
| `3147` | Love in the Shadow |
| `3148` | Black Snake's Hunting |
| `3509` | Roar of Madness |
| `3510` | Kneel |
| `3511` | Wild Lady |
| `3512` | Dragon Incarnate |
| `3513` | Irresistible Power |
| `3515` | Song of Death |
| `3516` | I Like Living Things |
| `3519` | Wanted Reaper |
| `3520` | Hero of Ikaruga |
| `3523` | Hero's Armament: Elf Queen |
| `3524` | Hero's Armament: Legendary Thief |
| `3525` | Hero's Armament: A Light in the Darkness |
| `3526` | Hero's Armament: The Forgotten One |
| `3802` | Cat Sidhe Got You!   |
| `4121` | Volcanic Eruption |
| `5120` | Holiday Miracle |
| `5121` | Christmas Elf on Vacation |
| `5123` | A Dragoon's Legacy |
| `5124` | Golden Dragoon Guidance |
| `5125` | Technomagic Gear |
| `5126` | White Knight's Vow |
| `5127` | Lady's Luck |
| `5128` | White Snake Vengeance |
| `5129` | Ingenious |
| `5130` | Grand Magi |
| `5131` | Deadeye |
| `5132` | A Bard's Tale |
| `5133` | Nature's Wrath |
| `5134` | Little Medic |
| `5135` | Black Magician Girl |
| `5136` | Alluring Sorceress |
| `5137` | Strange Vagabond |
| `5138` | Mischievous Rabbit |
| `5139` | Golem's Core |
| `5140` | Savage Roar |
| `5141` | Silver Glowing |
| `5142` | Summer Rose |
| `5550` | Rustic Punisher |
| `5551` | Echo Assassin |
| `5552` | Gentle Gentleman |
| `5553` | Lightning Assassin |
| `5556` | Clean Sweep |
| `5557` | Thousand Swords of Light |
