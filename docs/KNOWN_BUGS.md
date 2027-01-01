# Known Bugs

This document tracks reproducible, unresolved issues in FWT Reborn Patch
builds. Each entry lists the affected versions, the observed behavior, the
evidence gathered so far, and the recommended workaround until a fix ships.

## KB-001 — Mythical Stones do not reappear after restarting the game

- **Status:** Resolved in `2.5.55` (fixed by `convert_hex_guard`, Feature `08.07`)
- **Affected versions:** `2.5.51` – `2.5.54`
- **Resolution:** `OnGetMyItemInfo` iterates `Result_GET_MY_ITEM_INFO.items` without an inner `try/catch` and calls `UtilFunc$$ConvertHexU32(item_code)`. Corrupted non-hex starter template rows (`13000K` at `item_idx 65` and `13000Y` at `item_idx 66`) caused `ConvertHexU32` to throw `FormatException`, aborting the loop before reaching later items such as `200002` (Green Gem) and `2040031` (Mythical Stone). Feature `08.07` (`convert_hex_guard`, `0xAB3370` -> `0xB2B098` -> `0x0181178C`) validates hex digits and length before calling `Convert.ToInt32(..., 16)`, returning `-1` cleanly on non-hex strings so all subsequent inventory items load on every restart.
- **Feature:** [02.07 Mythical Stone in Event Shop](FEATURE_CATALOG.md)
  (`--mythical-stone-shop`, included in `--all`)
- **Summary:** Mythical Stones (`item_code 2040031`) purchased from the
  Special Product offer (`2330278`) are charged, delivered, and fully usable
  in the same session, but the general inventory screen and the costume
  enchant screen show **zero** after closing and reopening the game.

### Historical Investigation (pre-`2.5.55`, archived)

The notes below document the workaround and investigation steps recorded before `convert_hex_guard` (`08.07`) resolved KB-001 in `2.5.55` (note that the earlier manual test removed `13000Y` but still left `13000K` in the inventory, which continued triggering the `FormatException`).

#### Historical Workaround (2.5.51–2.5.54)

Use the stones in the same session in which you buy them. Within one session
the client tracks them correctly: costume enchant consumes five stones plus
manastone, advances `enchant_cnt`, and the running count is visible on both
screens. When you want to enchant in a later session, buy at least five
stones first — the server stacks the new purchase onto the persisted total,
and the display picks the count back up from the purchase response.

Nothing is lost across restarts: the server keeps every purchased stone in
the save file and serves it at every login; only the client display resets
to zero until the next in-session purchase or enchant.

### Evidence (device validation on the `2.5.53` build)

- **Server persistence works.** The save contains
  `{"item_idx": 68, "item_code": "2040031", "item_count": N}`;
  `shop_buy_counts["2330278"]` grows with each purchase, the same slot
  stacks across sessions, and event coins are charged correctly.
- **The login sync serves the item.** `GET_MY_ITEM_INFO` returns all
  inventory rows — including the stone row with the correct count — in every
  captured restart.
- **In-session responses update the client.** `SHOP_BUY_CONTENTS` returns the
  full updated slot (`items`) and `COSTUME_ENCHANT` returns the deducted slot
  (`item_list`) plus the updated costume record; the inventory and the
  enchant counter reflect both immediately.
- **The original game ships the stone as a server inventory item.** The
  default inventory template embedded in `libfwt_local_server.so` grants
  `2040031 x200000` at an early slot.

### Ruled out

- **Server load/persistence/stacking:** verified with save diffs and login
  captures across three restarts.
- **Served payload omission:** the stone row is present in every login
  response payload.
- **Client item registry membership:** rewriting the slot to the registered
  costume material `33816625` (present in `item.unity3d` and
  `itemtype.unity3d` with icon, names, and type) still displays zero, so the
  client drops the served row regardless of registry membership.
- **Slot position and corrupted template rows:** moving the stone to an
  early `item_idx` and removing the corrupted hex-written template rows
  (`1D4C3`, `C`, `13000Y`) from the inventory did not restore the display.

#### Historical Lead (resolved by `08.07`)

The client's `GET_MY_ITEM_INFO` ingestion path was confirmed to abort inside `UtilFunc$$ConvertHexU32` on non-hex starter template rows (`13000K` / `13000Y`), fixed permanently in `2.5.55` by always-on Feature `08.07` (`convert_hex_guard`).

## KB-002 — Unchecking one Multi Extraction row also unchecks Select All

- **Status:** Known limitation since `2.5.78` (Feature `03.32`)
- **Affected versions:** 2.5.78 and later
- **Summary:** In the Multi Extraction popup the runtime's row handler is
  position-keyed: pressing the last array row sets the whole column (and
  Select All), while pressing any other row toggles that row and — when the
  result is unchecked — also unchecks the row at index 5, which is now the
  Select All row. Unchecking an individual quality/grade row therefore clears
  the Select All checkbox even though other rows stay checked. Pressing
  Select All itself works as expected (toggles the whole column).
- **Evidence:** controlled tap experiments on device (2026-12-28) with
  screenshot diffs: press i toggles i and, when the new state is unchecked,
  index 5; press 5 sets all rows and Select All. Stock four-row popups have
  no index 5, so the propagation is invisible there.
- **Workaround:** press Select All to re-check the whole column after
  unchecking individual rows.

## KB-003 — "Alchemy gauge is full" after Cancel / Multi Extraction rejection

- **Status:** Resolved in `2.5.80` (Feature `03.33`, permanent built-in fix)
- **Affected versions:** `2.5.78` – `2.5.79` (stock behaviour exposed by the 4★/5★ Multi Extraction expansion and cap 99)
- **Summary:** Pressing Cancel/close during equipment extraction cleared the inventory grid checkboxes but left the extraction popup's `selectedEquipments` list and the Alchemy Expect gauge's `materialEquipList` populated. The next selection re-counted the old batch's points and could immediately exceed the five-reward guard, showing "Your Alchemy gauge is full. Cannot extract anymore. Only up to 5 Alchemy rewards can be claimed at a time." for every item of that slot. The stock `BlockSelect` loop also ignored `AddSelectEquipment` rejections, so a multi-extraction larger than the remaining gauge could mark rejected items selected and keep scanning up to 99 entries while the notice was open.
- **Resolution:** `core/alchemy_extract_reset.py` chains a post-Covault installer from the always-on ConvertHex guard (`0xB2B104` → `0xB31D20`) and hooks `EquipmentMenuGUI.OnDisassemblySelectCancel` (RVA `0x1CE7A90`) to clear both the popup list and the gauge material list, and `BlockSelect`'s `AddSelectEquipment` call (RVA `0x1CE95D4`) to stop at the first rejection, skip `AddSelectItem`, refresh the accepted items and return without auto-extracting. The fix is documented in [PATCH_SPEC.md](PATCH_SPEC.md) and `docs/CODE_CAVES.md`.
- **Evidence:** Client/IL2CPP v0.682 analysis (`EquipmentAlchemyExpectGUI.OnDisassemblySelectCancel` at `0x1FF8B40` has no callers/metadata usage; `EquipmentMenuGUI.OnDisassemblySelectCancel` at `0x1CE7A90` clears only `InventoryEquipGUI`), plus Unicorn simulations of the installer and both client payloads and reference-ELF apply/idempotence/corruption checks.
- **Workaround (for 2.5.79):** close and reopen the extraction screen (or restart the game) to reset the gauge selection; avoid pressing Extract after a full-gauge notice until the extraction batch is reopened.

## KB-004 — Battle-start crash with Lucas Rebalance and Guild Raid

- **Status:** Resolved in `2.5.81` (`lucas_rebalance_native` installer stub-buffer fix)
- **Affected versions:** `2.5.80` and early `2.5.81` test builds (feature `12.14` active)
- **Summary:** Entering a stage (for example Moonlit Lake 1 / Sunlight Ferry) or starting a Guild Raid battle closed the app. Both reproductions produced the same native crash: `SIGSEGV` in `UnityMain`, `fault addr 0xdead1007`, with `#01 0x19851b0` (`StatusEffect::finalEffectValue` at its `bl 0x1984D20` call site) and the same 41-frame backtrace through `GameStage::StartGame` → `Camp::LateStartGame` → `SkillContainer::ApplyPassiveSkill` → `StatusEffect::UpdateInvocation` → `StatContainer::RefreshMaxHpBySkill` → `StatusEffect::finalEffectValue`. The `StatusEffect.finalEffectValueRatio` hook installer built a 16-byte stub at `sp+0x60` but stored the payload address at `sp+0x70`; the third and fourth stub words therefore contained the payload's first two instructions. On the first hook call (battle start), `ldr x16,#8; br x16` branched to those instruction bytes as an address and crashed. Disabling the hook or replacing the payload with a pure trampoline removed the crash. The payload correctly reads `StatusEffect.statusEffectData` at `+0x38` (confirmed by the client's `get_statusEffectData` getter) and `SkillEffectTable._skillEffectId` at `+0x10`.
- **Resolution:** `core/lucas_rebalance_native.py` stores the payload address at `sp+0x68` (the literal slot right after `[ldr x16,#8; br x16]`). `tests/test_lucas_features.py` disassembles the installer and asserts `str x8, [sp, #0x68]` (not `sp+0x70`) and emulates the payload with poison in the unrelated `+0x10` field. Verified on the MuMu emulator: the installed stub reads `[0x58000050, 0xd61f0200, payload_addr_lo, payload_addr_hi]`, and resuming an unfinished stage enters Turn 1/30 with the hook active.
- **Feature:** [12.14 Lucas Skills 1-3 & Passive Rebalance](FEATURE_CATALOG.md), [12.15 Lucas's Hero's Mark](FEATURE_CATALOG.md)
