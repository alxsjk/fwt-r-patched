# Equipment Book hidden-set inventory (issues #19 / #26)

The Equipment Book (Equipment Dictionary) is populated from the client tables; `GameRule.isHideEquipmentSet` hides a set when its row in `equiphidetable.unity3d` carries `_collection = 1`. The reference table has **74 set rows** (BCD-encoded set group ids in `_equipId`, `_type = 1`), all with `_loading = 1`, and **10 rows with `_collection = 1`**. Those ten sets are absent from the book even though their `equiptable` and `setitemtable` rows exist.

The two reported examples, **Peace of Mind** (`4113`) and **Raboff's Great Strategy** (`5010`), are in this list.

Issue #26 established the cut-content rule: a set without icon art is never exposed. Five hidden sets have **no** icon bundle for any item (`1106`, `2107`, `3119`, `3148`, `4801`); their `_collection` flag must stay `1` so the book never renders empty cells. The other five hidden sets have icon art and are cleared.

| `_equipId` (BCD) | Set group | Set | Icon art | `_collection` |
|---|---|---|---|---|
| `4358` | `1106` | Survival of the Fittest | no | **1** (kept hidden) |
| `8455` | `2107` | Archangel's Light | no | **1** (kept hidden) |
| `12569` | `3119` | Soul of the Wasteland | no | **1** (kept hidden) |
| `12616` | `3148` | Black Snake's Hunting | no | **1** (kept hidden) |
| `14337` | `3801` | Warrior's Mindset | yes | 1 -> **0** |
| `16393` | `4009` | Undaunted Fighter | yes | 1 -> **0** |
| `16648` | `4108` | Essentials of Rest | yes | 1 -> **0** |
| `16659` | `4113` | Peace of Mind | yes | 1 -> **0** |
| `18433` | `4801` | (unnamed in the English table) | no | **1** (kept hidden) |
| `20496` | `5010` | Raboff's Great Strategy | yes | 1 -> **0** |

- **Fix (feature `03.21`, `--equipment-book-all-sets`, included in `--all`)**: clear `_collection` to 0 only on the five icon-bearing hidden sets, leaving the five icon-less cut-content sets at `_collection = 1`. `_type`, `_loading`, row order and every other row are preserved. `isHideEquipmentSet` then lists the five visible sets in the Equipment Book.
- **No server change**: the server `equip_books` list remains the per-player ownership history and is not used as the master catalogue. The client `EquipmentDictionaryManager` owns the book list.
- **Implementation**: `core/equipment_book_visibility.py`; `equiphidetable.unity3d` is not one of the three DEX critical-hash files, so the normal resource-contract update is sufficient.
- **Verification**: `tests/test_equipment_book_visibility.py` (unit + reference-APK round-trip) and the icon-art test in `tests/test_set_ticket_completion.py` (every set that 03.20/03.22 expose and every set that 03.21 un-hides has its icon bundles; the icon-less groups do not). Device validation is still required to confirm the five visible sets render correctly in the in-game book.
