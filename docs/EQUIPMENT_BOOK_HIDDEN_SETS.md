# Equipment Book hidden-set inventory (issue #19)

The Equipment Book (Equipment Dictionary) is populated from the client tables; `GameRule.isHideEquipmentSet` hides a set when its row in `equiphidetable.unity3d` carries `_collection = 1`. The reference table has **74 set rows** (BCD-encoded set group ids in `_equipId`, `_type = 1`), all with `_loading = 1`, and **10 rows with `_collection = 1`**. Those ten sets are absent from the book even though their `equiptable` and `setitemtable` rows exist.

The two reported examples, **Peace of Mind** (`4113`) and **Raboff's Great Strategy** (`5010`), are in this list.

| `_equipId` (BCD) | Set group | Set | `_collection` | `_loading` |
|---|---|---|---|---|
| `4358` | `1106` | Survival of the Fittest | 1 -> **0** | 1 (unchanged) |
| `8455` | `2107` | Archangel's Light | 1 -> **0** | 1 (unchanged) |
| `12569` | `3119` | Soul of the Wasteland | 1 -> **0** | 1 (unchanged) |
| `12616` | `3148` | Black Snake's Hunting | 1 -> **0** | 1 (unchanged) |
| `14337` | `3801` | Warrior's Mindset | 1 -> **0** | 1 (unchanged) |
| `16393` | `4009` | Undaunted Fighter | 1 -> **0** | 1 (unchanged) |
| `16648` | `4108` | Essentials of Rest | 1 -> **0** | 1 (unchanged) |
| `16659` | `4113` | Peace of Mind | 1 -> **0** | 1 (unchanged) |
| `18433` | `4801` | (unnamed in the English table) | 1 -> **0** | 1 (unchanged) |
| `20496` | `5010` | Raboff's Great Strategy | 1 -> **0** | 1 (unchanged) |

- **Fix (feature `03.21`, `--equipment-book-all-sets`, included in `--all`)**: clear `_collection` to 0 on every `equiphidetable` row while preserving `_type`, `_loading`, row order and every other row. `isHideEquipmentSet` then returns false for all sets, so the Equipment Book lists every set.
- **No server change**: the server `equip_books` list remains the per-player ownership history and is not used as the master catalogue. The client `EquipmentDictionaryManager` owns the book list.
- **Implementation**: `core/equipment_book_visibility.py`; `equiphidetable.unity3d` is not one of the three DEX critical-hash files, so the normal resource-contract update is sufficient.
- **Verification**: `tests/test_equipment_book_visibility.py` (unit + reference-APK round-trip). Device validation is still required to confirm the ten sets render as dim/bright entries in the in-game book.
