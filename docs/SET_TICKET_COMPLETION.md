# Set selection ticket completion inventory (issues #19 / #26)

Measured on the reference build (`0.682` offline v1574): `setitemtableenglish.unity3d`, `equiptableenglish.unity3d`, `specialgachalist.unity3d`, `equipselectlist.unity3d`, `equipreward.unity3d`, and the embedded server rotation catalog `fwt_six_star_rotation_pairs` (58 pairs / 116 ★6 sets).

- **Set-ticket code namespace**: the set-ticket lists (`10001`-`10006`, `10010`, `10011`, `10013`) store **BCD-hex set group ids** (group `5005` is `0x5005` = 20485). The piece lists (`10007`-`10009`, `10012`) use direct `equiptable._equipId` codes.
- **Icon-art rule (issue #26)**: a set group is exposed only when every one of its 15 items has its icon bundle in the client: `files/Resources/illust/item/<_itemImage.lower()>.unity3d`. Five of the original 105-set audit have no icon bundle for any item and are cut content: `1106` Survival of the Fittest, `2107` Archangel's Light, `3119` Soul of the Wasteland, `3148` Black Snake's Hunting and `4801` (unnamed in the English table). They stay out of the tickets, out of the Equipment Book and out of the summon pools.
- **Hero-exclusive rule**: `setitemtable._setPreconditionid == 101` identifies single-hero requirements such as "Ildo only" or "Taehwa only". The stock selection-ticket lists contain **zero** precondition-101 rows; `03.22` is the only opt-in exception and is excluded from `--all`.
- **All-shop rule (issues #24 / #26)**: a hero-exclusive set is added to the discovery tickets only when it has icon art and is not sold in the Premium Shop, the Gemstone Shop or any other shop catalog (pack contents, `shop_list`, `shop_contents_list`). Likewise, a non-hero set already sold in a shop does not need ticket or pool coverage: `1504` Here Comes the Super Rookie! is sold in the Gemstone Shop and is removed from both. `3118` Take Care of Summer keeps ticket/pool coverage because the stock Event Shop summer rows (`2236278`/`2237278`/`2238278`) are replaced by feature `02.12` Gemstones in every `--all` build.
- **Original audit (105 sets)**: 24 standard sets (11 ★4, 13 ★5) and 81 hero-exclusive sets (1 ★4, 11 ★5, 69 ★6). Issue #26's icon rule removes the five icon-less groups (`1106`, `2107`, `3119`, `3148`, `4801`); the all-shop rule removes `1504` and adds the three outside-audit hero-exclusive sets without a shop source (`3504`, `3505`, `3507`).

## Applied ticket scope

| Feature | Scope | Ticket rows |
|---|---|---:|
| `03.20` `--set-ticket-completion` (default, in `--all`) | 19 standard sets: 7 ★4 + 12 ★5 | 38 |
| `03.22` `--hero-exclusive-set-tickets` (opt-in, not in `--all`) | 9 hero-exclusive sets: 1 ★4 + 6 ★5 + 2 ★6 | 18 |
| **Combined** | **28 sets** | **56** |

Rows are appended as `(1000x, BCD code)` in group-id order; existing rows are preserved. `equipselectlist.unity3d` stays in the DEX critical-hash contract. `03.10` (Sacred Lands `4028`) and all existing rows are untouched.

### ★4 — 8 included sets

| Group | Set | Scope |
|---|---|---|
| `2105` | Black Dragon's Armament II | Hero-exclusive (03.22) |
| `2501` | Nephthys Adventurer | Standard (03.20) |
| `2504` | Dasomier Battle Suit (Mass Production Type) | Standard (03.20) |
| `2505` | Pumpkin Ghost Step | Standard (03.20) |
| `3508` | Token of Return | Standard (03.20) |
| `4503` | Phoenix's Apostle | Standard (03.20) |
| `5503` | I'm a Team Player | Standard (03.20) |
| `5504` | Traveler from the East | Standard (03.20) |

### ★5 — 18 included sets

| Group | Set | Scope |
|---|---|---|
| `1503` | Power of the Ancients | Standard (03.20) |
| `1505` | Blue Moonlight Season | Standard (03.20) |
| `1506` | Thank-you Letter | Standard (03.20) |
| `1507` | Girl Who Dreamed of Freedom | Standard (03.20) |
| `2106` | Hot Hot Summer | Standard (03.20) |
| `3118` | Take Care of Summer | Standard (03.20; stock Event Shop rows replaced by 02.12 Gemstones) |
| `3501` | Sweet and Scary Chocolate Warrior | Standard (03.20) |
| `3504` | Mad Scientist | Hero-exclusive (03.22; outside audit, no shop source) |
| `3505` | Vivid Claw Mark | Hero-exclusive (03.22; outside audit, no shop source) |
| `3507` | Heir of Flesh and Blood | Hero-exclusive (03.22; outside audit, no shop source) |
| `3521` | Hero's Armament: Conqueror of Battlefield | Hero-exclusive (03.22) |
| `3522` | Hero's Armament: Dragon Master | Hero-exclusive (03.22) |
| `3801` | Warrior's Mindset | Standard (03.20) |
| `4009` | Undaunted Fighter | Standard (03.20) |
| `4107` | Early Archmage Training | Hero-exclusive (03.22) |
| `4108` | Essentials of Rest | Standard (03.20) |
| `4504` | Winner's Proof | Standard (03.20) |
| `5107` | Part-time Lifeguard | Standard (03.20) |

### ★6 — 2 included sets

| Group | Set | Scope |
|---|---|---|
| `5141` | Silver Glowing | Hero-exclusive (03.22) |
| `5142` | Summer Rose | Hero-exclusive (03.22) |

## Hero-exclusive acquisition audit (issue #26)

The reference offline-server `GET_SHOP_LIST` catalog (2.25 MB, captured from the device) was
searched through pack pieces (`item_category 14` -> `equiptable._equipName` ->
`_setgroupid`, Roman numerals I-V folded and whitespace stripped; `item_category 16` is a
costume and gives false set matches, so it was excluded). Result for the 85
`_setPreconditionid == 101` groups:

- **71** are inside at least one Premium Shop pack (for example `71122` Baeksa Premium Special
  Box -> `5128` White Snake Vengeance; `70751` Lucas Special Box -> `3516`).
- **3** are obtainable outside packs: `3104` Doom Bringer (ancient-coin tab, 250 coins per
  piece), `4505` Dragon's Collection and `4506` Defeated Ruler (`shop_contents` 5202-5208).
- **11 have no shop acquisition in the catalog**: `2105` (Thanatos), `3148` (Baeksa),
  `3521` (Aran), `3522` (Evan), `4107` (Yeka), `5141` (Nana), `5142` (Camilla), plus
  `3504`, `3505`, `3507` and `4106` (outside the 105-set audit; issue #19 records another
  source for those four: `3504`/`3505`/`3507` are in `equipreward`, while `4106` is a
  ★3 set). Of these 11, only `3148` lacks icon art.
- No hero-exclusive set appears in the six-star summon rotation.

`03.22` therefore contains the six icon-bearing no-source audit groups (`2105`, `3521`, `3522`, `4107`, `5141`, `5142`) plus the three outside-audit groups with icon art and no shop entry (`3504`, `3505`, `3507`). The latter have `equipreward` rows, so they were already obtainable as drops, but the all-shop rule adds ticket access because they are absent from every shop. `3148` is cut content; `4106` is ★3 and has no ★3 ticket tier; `4505`/`4506` are in the Gemstone Shop and `3104` is in the ancient-coin shop, so all three keep their shop source and stay out.

## Excluded from the tickets

- **Icon-less cut content (5):** `1106`, `2107`, `3119`, `4801` from the standard audit and `3148` from the hero-exclusive audit. `03.21` also keeps their Equipment Book rows hidden.
- **Gemstone Shop standard set (1):** `1504` Here Comes the Super Rookie! — available in the Gemstone Shop (`tab_id 1304`, rows `5209`–`5211`), so it is excluded from both tickets and summon pools.
- **Hero-exclusive sets with a Premium Shop or coin-shop source (74):** the other precondition-101 audit groups with packs or shop entries, including the Celestial/Deimos Gemstone Shop sets `4505` Dragon's Collection and `4506` Defeated Ruler and the ancient-coin set `3104` Doom Bringer. They keep their existing shop acquisition paths and stay out of the tickets.
- **`4106` Black Dragon's Armament III:** hero-exclusive, outside the 105-set audit and with no shop entry, but its pieces are ★3 and the stock ticket lists cover only ★4/★5/★6. Since the 2.5.75 re-cut it is covered by the new ★3 ticket tier (`03.26`, list `10014`) — see the last section.
- **`Sacred Lands` (`4028`)**: covered by feature `03.10` and the six-star rotation.
- **Out of scope:** the one ★3 set with no known source and the no-tier (Platinum / Soul Gear) groups. Event shops and achievements are still unmapped, so this inventory is a floor for those sources.

## Equipment Book

Visibility remains feature `03.21` (`equiphidetable.unity3d`). It clears `_collection` only for the five hidden sets that have icon art (`3801`, `4009`, `4108`, `4113`, `5010`); the five icon-less hidden sets stay hidden. See [EQUIPMENT_BOOK_HIDDEN_SETS.md](EQUIPMENT_BOOK_HIDDEN_SETS.md).

## Summon pools (follow-up #24)

Feature `03.23` (`summon_pool_completion`) appends the missing **non-hero-exclusive icon-bearing** 4★/5★ sets to both the normal and bonus server summon pools. Its scope is the 7 standard ★4 and 12 standard ★5 ticket sets plus five ★5 sets that have another client source but were still absent from the summon pools (`1502`, `2503`, `3503`, `4502`, `5502`), for **24 sets** total. `1504` is excluded because the Gemstone Shop sells it. It also adds the three remaining non-hero ★6 sets missing from the rotation (`5505`, `5506`, `5507`) as two new pairs; the pair-based catalog grows from 58 to 60 pairs with all existing pairs preserved and 5505 occupying one extra slot. No hero-exclusive set (precondition 101) and no icon-less cut set is added. Implementation and cave details are in [PATCH_SPEC.md](PATCH_SPEC.md) §82.

## Implementation and verification

- Features `03.20`/`03.22`: `core/set_ticket_completion.py` and `core/hero_exclusive_set_tickets.py`; `03.21`: `core/equipment_book_visibility.py`; `03.23`: `core/summon_pool_completion.py` and `core/core_patches.py`.
- `tests/test_set_ticket_completion.py`, `tests/test_hero_exclusive_set_tickets.py`, `tests/test_equipment_book_visibility.py` and `tests/test_summon_pool_completion.py` cover unit, reference-APK round-trip, icon existence, composition and idempotence.
- Device validation is still pending.


## 2.5.75 — slot-block ordering and the 27-set scope

`equipselectlist` keeps the six ticket lists ordered in **descending equipment-slot
blocks** (`_equipGrade` V -> I, i.e. `[5,4,3,2,1]`); the ticket window pages through
those blocks and only renders the sets that have a piece in the selected slot, so
rows appended at the end of the table produced empty rows and a blank scroll area.
`_insert_ticket_row` now places every new row at the end of its own slot block, using
the group -> slot map that `load_set_slot_map` reads from `equiptable.unity3d`.
`slot_blocks_are_descending` guards the invariant in both `prepare` functions and in
both asset inspectors.

Current scope of `03.20`/`03.22` (2.5.75):

| feature | star 4 | star 5 | star 6 | sets | rows | in `--all` |
| --- | --- | --- | --- | --- | --- | --- |
| `03.20` | 7 | 18 | 2 | 27 | 54 | yes |
| `03.22` | 1 | 5 | 0 | 6 | 12 | no (opt-in) |

`03.20` star 5 gained the sets that only existed in the Noblesse list `10011`
(`1502`, `2503`, `3503`, `4502`, `5502`); `4107` (Yeka), `5141` (Nana) and `5142`
(Camilla) moved from `03.22` to `03.20` because no shop row sells them and the
duplicate-pack swap could not be applied (the embedded shop catalog only holds two
unused seven-digit equipment rows).


## 2.5.75 — the ★3 tier (`03.26`)

`equipselectdata` now carries list **`10014`** and `equipselectlist` holds its **47**
rows: every ★3 group (`equiptable._secretegrade == 0`), all of them with icon art,
stored in descending slot blocks like the stock ticket lists (V 9, IV 10, III 9, II 9,
I 10). The list description is added to both `equipselectdata.unity3d`
(`★3 세트 선택권`) and `equipselectdataenglish.unity3d` (`★3 Set Selection Ticket`,
the table the `--english` build reads), sharing the ★4 ticket icon
`15#UI_75_5000_4`. Scope includes the hero-exclusive `4106` Black Dragon's Armament
III (Thanatos only), which had no acquisition path before.

The ticket is **sold**: the embedded shop catalog has no live ticket product (every
`item_category` 50 row lives inside a package with all prices `-1`), so the duplicate
copy of the Slot III Equipment Summon Scroll offer `41302` (idx `267010`, 60 crystals,
`limit_type`/`limit_max` 255 = unlimited) is rewritten into the ★3 ticket offer
(`shop_kind` 6, `item_category` 50, `item_code` `"10014"`, English name and
description, icon `15#UI_75_5000_4`) and moved into the **Conversion Ticket Shop**
tab (`tab_id` 1204, `tab_pos` `"4"`, `display_order` `"6"`), because the stock
scroll rows carry `tab_id` `-1` and rows without a tab are never listed. The
identical twin `40302` stays on sale, so the scroll does not become unobtainable,
and package `100018` (the only pack that listed `41302`, used by the inactive
Christmas package 3 offer) is repointed to `40302` in the same pass.

| feature | list | star 3 | sets | rows | in `--all` |
| --- | --- | --- | --- | --- | --- |
| `03.26` | `10014` | 47 | 47 | 47 | yes |

Implementation and the byte budget of the shop row are in
[PATCH_SPEC.md](PATCH_SPEC.md) §83; tests in `tests/test_three_star_set_ticket.py`.
Device validation is still pending (shop offer visible, purchase delivers the ticket,
ticket window lists the 47 sets with working paging).
