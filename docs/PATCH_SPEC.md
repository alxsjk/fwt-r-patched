# FWT Reborn Patch — Technical Specification of Patches & Tooling

> Living document. Last updated: 2026-12-24.
>
> Scope: Korean offline APK of Fantasy War Tactics **0.682 v1574**, embedded local
> server (`libfwt_local_server.so`), IL2CPP client (`libil2cpp.so`), and DEX
> (`classes8.dex`).

---

## 0. 2.5.35 Catalog Delta

The 2.5.35 release removed the demoted catalog rows and completed the
event/campaign shop fixes. Rows marked with a dash in Section 3 are historical
and are no longer selectable in the CLI or GUI.

- Removed: `select_all_4_5`, `equipment_option_factor`,
  `limit_break_cost_half`, `limit_break_gold_half`, `flask_3h`,
  `stamina_cashback`, and the recycling-ticket path.
- Added/changed: `gold_cylinder_x10`, `mana_cylinder_x10`; the client hooks for
  `single_gem_fang` (RVA `0x1DCACEC`) and the campaign/event shop client tables;
  `no_win_box` is now an unconditional bug fix.
- The release line is still `--all` plus the numeric factors; at `2.5.35`, `--all` covered 50 active features. The authoritative `--all` set is every row marked `Yes` in [FEATURE_CATALOG.md](FEATURE_CATALOG.md) (plus default 16 KB alignment and the 10 always-on baseline fixes listed in `BASELINE_BUGFIX_KEYS`). The December 2026 additions are the technical entries `66`–`91` at the end of this document.

## Original hero modifications (12.01–12.12)

Feature `12.01` (`--alex-awakening`, `PatchOptions.alex_awakening`) adds Alex's
5★→6★ Awakening and Destiny Lance in 2.5.45. The implementation updates the
client evolution and 26 localized/shared skill tables, server evolution and
skill rules, and reference-specific client hooks. `--all` includes it; `--force`
is incompatible because the implementation requires the exact reference ELF.
Release builds suppress DEV skill telemetry. Native fingerprints and
the resource inspector must both pass before the feature is reported active.

Both the diagnostic prototype and the integrated release variant (without DEV
skill telemetry) were exercised on device in Guild Raid (Auto boss targeting,
manual boss-only selection, and boss position exchange), alongside Pit tests
covering target selection and no-boss availability. Its native code occupies
demangler routines: trap testing covered startup and battle on representative
paths, not every error or unwind path. See [HERO_AWAKENING_GUIDE.md](HERO_AWAKENING_GUIDE.md).

Feature `12.02` (`--alex-rebalance`, `PatchOptions.alex_rebalance`) rebalances Alex's
Skills 1–3 (`1048961`, `1048962`, `1048964`), Passive (*Knighthood*, `1048963`), and
— when `alex_awakening` (`12.01`) is also active — Awakening (*Destiny Lance*, `0x100185`)
via deterministic Unity asset-bundle patches in `core/alex_rebalance.py` across all 8
locales:
- Skill 1 uses Skill 2 (Valiant Charge) geometry `(5, 13, 5, 19)` and adds Ian Skill 1 co-op
  damage (`23531665`).
- Skill 2 keeps Sehee Skill 2 geometry `(5, 13, 5, 19)`, replaces flat Atk reduction with
  `-10%..-30%` percentage **Defense** reduction (`0x10018107`, DRDownRate type 132), and adds `+10%..+25%` co-op
  Final Skill Power (`0x10018102`).
- Skill 3 uses the cast range `(3, 13)` from Jakyak's *Do not Chase me*
  (`1056868`), retains Alex's AoE `(3, 8)`, and adds `+10%..+25%` co-op
  Final Skill Power (`0x10018102`).
- Passive keeps `+10%` damage vs. debuffed targets natively on `1048963` (`0x10018105`),
  replacing incoming crit damage reduction (`26742786`) with `+20%` co-op damage
  (`0x10018103`) and `-5%..-25%` incoming hit damage reduction while `>= 2` allies are
  alive (`0x10018104`).
- Terrain advantage: adds `MovingType.Thornbush = 5` as Alex's second advantage tile
  (`_moveType1 = 5`, alongside `_moveType0 = 1` Field) across all 7 Alex creature rows
  (`1245569..1245574`, `3342725`) in all 8 localized `creaturedata*.unity3d` bundles
  (while preserving `_skill4` when `alex_awakening` is also active).
- Awakening adds a permanent 1-cell Thornbush terrain conversion centered on the
  Boss's post-swap destination cell (`MovingType.Thornbush = 5`, `_turnStart = 0`,
  `_turnEnd = 99`), keeping single-target Boss selection/swap (`_skillEffectRange = 0`,
  `_skillEffectRangeType = 0`, `_effect01 = 0x10018501`, `_effect02 = 21172225`) while
  Hook 5b in `core/alex_awakening_client.py` invokes `GameStage$$ChangeTileType` at the
  Boss's destination tile (`target._orgPositionTile`) with a temporary 1-cell Square range.

See [SKILL_REBALANCE_GUIDE.md](SKILL_REBALANCE_GUIDE.md) for the verified client/server
architecture, float32 serialization rules, and future hero rebalancing workflow.

Feature `12.03` (`--alex-heros-mark`, `PatchOptions.alex_heros_mark`) gives Alex
the Hero's Mark *The Unbroken Lance* (`soulgearId 318865680`, `partsType 3`,
`number 10`, choiceType 8, skill group `20490`, set group `30051`) in all 8
locales, plus a set passives and a per-level Destiny Lance boost (`+25%` per
mark level, cumulative, `+250%` at Lv10 with cooltime `0`). It rewrites 36
resource tables and appends one archive member cloned from Thanatos's mark for
the icon. The per-level list text is written literally per row (like stock
group `4146`), and the Lv10 row adds the first-turn/cooldown line; the set
group id must stay clear of stock ids (`30048` is Camilla's "Vampire" set, which
the client showed as Alex's mark until the collision was fixed). Native side:
`fwt_valid_soulgear_idx::kIds` accepts the new id at all five inlined call
sites (`0x7EBDEC`, `0x7EC814`, `0x8B08A4`, `0x9A027C`, `0xA1B42C`) via 28-byte
stubs at `0xB2AFDC`, and the post-Covault installer at `0xAB3304` patches the
client `Skill::GetCurrentCoolTime` prologue (RVA `0x16064B4`, four words)
through `PATCH_IL2CPP_HELPER` into the cave payload at `0xB2FAA0`. The
installer resolves the payload address at runtime before building the
trampoline, preserving relocation under ASLR. A level-10 device test confirmed
first-turn availability and that battle starts without the previous crash;
the level-10 equipment description now uses the stock cooldown-reduction
wording. The set uses Lily's team-wide +20% Final Skill Power pattern
(type 68, `_effectTarget=2`, `_precondition=255`) alongside the +10% Attack
effect (`_effectTarget=2`, `_precondition=72`). The
installer deliberately does not use `0xAB337C`: that word belongs to
`battle_arena_save_fix` (25b) and a combined build must keep both. `0xAB3304`
is the `cbz w19` that splits the covault exit path, so every boot runs it; the
cave returns to `0xAB3308` when `w19 != 0` and branches to `0xAB335C` when
`w19 == 0`. Cave layout and site rationale: [CODE_CAVES.md](CODE_CAVES.md).

## 1. Target Architecture

| Component | File | Role | Notes |
|---|---|---|---|
| Local server | `lib/arm64-v8a/libfwt_local_server.so` | Embedded C++ (NDK) HTTP/JSON server listening on `127.0.0.1:8010` | ~13.38 MB, **unstripped**, ~701 `fwt::` symbols; per-PT_LOAD offsets (see Section 1.1) |
| IL2CPP client | `lib/arm64-v8a/libil2cpp.so` | C# game logic (Unity IL2CPP) | ~63.7 MB; protected by **AppSealing**: code pages are zeroed/encrypted at rest |
| IL2CPP metadata | `assets/bin/Data/Managed/Metadata/global-metadata.dat` | Types, methods, fields, strings, and RVAs | ~14.35 MB, metadata **v24**, statically readable |
| DEX | `classes8.dex` | Java/Unity bootstrap, localization and resource contract | apktool/smali rebuild + bytecode patches; SHA-1/Adler32 recalculated |
| Datatables | `assets/bin/Data/data.unity3d`, `datapack.unity3d` | Game tables (items, lab, stages, etc.) | Packed/encrypted; datatable/cache cipher keys configured in `.env` |
| Offline state | `fwt_server_state_v1.json` | Local server save/state | Stored under `files/fwt/` on the device; holds `LaboratoryCount`, `LaboratoryCooltime`, `stamina`, etc. |

### 1.1 Address Mapping

The values below describe the reference layout only. At runtime the patcher
and inspector parse the input ELF's file-backed `PT_LOAD` segments and map the
supported virtual ranges into a canonical buffer; writes are projected back to
the actual file offsets. Invalid, overlapping or unsupported mappings are
rejected. `seg_offset()` describes the canonical layout and must not be used
to modify an arbitrary raw ELF; use `read_load_segments()` and
`translate_vaddr()` for raw files.

- `libfwt_local_server.so`: `file_offset = vaddr - 0x4000` in the executable segment (`.text`).
- Relocatable read-only tables (`.data.rel.ro`): `file_offset = vaddr - 0x8000`.
- Pure `.rodata` tables: `file_offset = vaddr`.
- `libil2cpp.so`: metadata RVAs are virtual addresses; the binary at rest is
  AppSealing-protected, so static disassembly of method bodies generally fails.
- `classes8.dex`: raw file offsets within the DEX file.

---

## 2. Tooling & Roles

### 2.1 Runtime & Quality

| Tool | Pinned Version | Role | Status |
|---|---:|---|---|
| Python | >= 3.12 (venv 3.13/3.14) | Patcher and script runtime | Active |
| pytest | 9.2.0 | Unit and integration test suite | Active |
| ruff | 0.17.7 | Linting and import sorting | Active |
| mypy | 2.4.1 | Static type checking | Active |
| pytest-cov | 7.1.0 | Test coverage | Available |
| hypothesis | 6.173.3 | Property-based testing (idempotency, offsets) | Available |
| pre-commit | 4.7.0 | Pre-commit hooks | Available |
| pip-audit | 2.10.1 | Dependency vulnerability scanning | Active |
| python-dotenv | 1.2.4 | `.env` loading in CLI/GUI/tools | Active |

### 2.2 Binary / ELF / ARM64 Analysis

| Tool | Pinned Version | Role | Findings / Usage |
|---|---:|---|---|
| pyelftools | 0.33 | Inspect ELF sections, segments, symbols, and `PT_LOAD` | Mapped `vaddr → file_offset` and server symbols |
| capstone | 5.0.9 | ARM64 disassembly | Validated flask, stamina, coocoo, and potion instruction sites |
| keystone-engine | 0.9.2 | ARM64 assembly / trampoline encoding | Encoded `mov x21, #1000` and `add x0, x23, #1000` |
| unicorn | 2.1.4 | ARM64 emulation | Available; not required by current static patches |
| lief | 1.0.0 | ELF/APK inspection and manipulation | Available |
| Ghidra | 12.2 (JDK 25) | C++/ARM64 decompilation | Decompiled `refresh_laboratory_charge_state`, `laboratory_use_fields`, `use_potion`, `charge`, and `issue` |
| pwntools | 4.15.0 (isolated venv) | `ELF`, ROP, parsing, and REA integration | Optional isolated venv for ELF/ROP helpers |

> **pwntools + unicorn:** `pwntools 4.15.1` excludes `unicorn 2.1.3/2.1.4` in its
> package metadata. The isolated venv uses `unicorn 2.1.4` (prebuilt wheel) and
> `pwntools 4.15.1 --no-deps`; `from pwn import ELF` works normally. `pip check`
> only reports that metadata exclusion, which does not affect ELF parsing.

### 2.3 Client Runtime / IL2CPP

| Tool | Pinned Version | Role | Status |
|---|---:|---|---|
| frida-tools | 14.13.2 | Locate/validate RVAs, dump decrypted `libil2cpp.so`, test hooks | Available for runtime client inspection |
| REA | 6.8.0 (`npx rea-agents@6.8.0`) | RE MCP/CLI: IL2CPP metadata, APK, ADB, ELF, pcap | Tested; decoded FWT metadata |
| Node.js | 26.12.1 (local, Linux host) | REA runtime requirement | Available on the Linux workstation over SSH; no Windows clone is used |

**REA findings on FWT:**

```bash
npx -y rea-agents@6.8.0 inspect-il2cpp-metadata \
  global-metadata.dat --binary libil2cpp.so --detail summary \
  --evidence_output evidence-il2cpp
```

- Metadata v24; 57 images; **14,614 types**, **111,579 methods**, **74,514 fields**,
  **19,800 string literals**.
- 105,483 method addresses linked to `libil2cpp.so`.
- RVA `0x1CE93F8` (Select All hook) → `EquipmentMenuGUI::BlockSelect`
  (`0x1CE9214`, offset `0x1E4`, size `0x5C4`).
- Limitations: `inspect-apk-signature` refuses APKs > 512 MB (ours is ~1 GB);
  `inspect-binary-layout` requires `pwntools` on Linux x64.
- **Version pin:** 6.8.0 is the tested version. REA 7.0.0 was evaluated against
  the same `global-metadata.dat` + `libil2cpp.so` pair and refused it — first
  with `resource_constraint` (`native-index-capacity`, 1 GiB default) and then,
  with `--max-native-index-bytes` raised, with `input_conflict`
  (`code-gen-modules-not-found`). A metadata-only 7.0.0 call succeeds, but the
  documented `--binary` workflow does not. Keep `npx rea-agents@6.8.0` until the
  pairing is revalidated.

### 2.4 Data & Asset Exploration

| Tool | Pinned Version | Role |
|---|---:|---|
| polars | 2.2.0 (`rtcompat`) | Fast tabular analysis; compatible with CPUs lacking AVX2 |
| pandas | 3.1.2 | Tabular/CSV/JSON analysis |
| duckdb | 2.0.0 (1.5.6 on legacy CPUs) | SQL over JSON/CSV; 2.x requires AVX2/BMI2 |
| orjson | 3.13.0 | Fast JSON serialization |
| ijson | 3.6.0 | Streaming parser for large JSON files |
| jmespath | 1.1.0 | JSON querying |
| rich | 15.0.0 | Rich terminal formatting (optional) |
| typer/click | 0.29.3 / 8.5.1 | CLI helpers (optional) |
| pydantic-settings | 2.16.4 | Typed settings (optional) |
| adbutils | 2.12.0 | Python ADB library (optional; patcher uses `subprocess`) |
| UnityPy | 1.25.4 (via `uv --with`) | Read/repack `.unity3d` datatables (e.g., `laboratorycount`) |
| `tools/extract_env_keys.py` | UnityPy/cryptography | Extracts `.env` cipher credentials from the user's reference APK (prints key lengths only) |
| `tools/patch_labcount_datatable.py` | UnityPy/cryptography via `uv` | Patches `_cooltime=10800` in the external laboratory datatable |

### 2.5 Android / Linux Toolchain

| Tool | Version | Role |
|---|---:|---|
| JDK | Temurin 21.0.13 (Android) / 25.0.5 (Ghidra) | `apksigner`/`keytool`; Ghidra 12.2 requires JDK 25 |
| Android SDK build-tools | 35.0.0 | `zipalign`, `apksigner` |
| platform-tools | 37.0.1 | `adb` |
| apktool | 3.0.3 (auto-download, SHA-256 pinned) | Safe DEX/smali rebuild for bootstrap translation and resource contract |

---

## 3. Patch Catalog

For the current grouped GUI identifiers, CLI flags and selection defaults, use
the [Grouped Feature Catalog](FEATURE_CATALOG.md). The numbers in the table
and detailed headings below are historical technical references; they are not
the GUI's stable IDs. Entries marked removed are retained solely as history.

Status legend:

- **Active/validated**: byte sequences, counts, and inspector checks validated.
- **Runtime pending**: build and inspector pass; in-game visual behavior awaiting confirmation.
- **Blocked**: documented server/client limitation; see Section 5.

| # | Flag | Name | Target | Primary Addresses | Status |
|---:|---|---|---|---|---|
| 1 | `campaign_gold` | 10x Campaign Gold & Drops | SO | stage table `0x71D900`; hooks `0xA2C46C…` | Active/validated |
| 2 | `campaign_xp` | 10x Campaign XP | SO | stage table `0x71D900` | Active/validated |
| 3 | `gene_priority` | Hero Gene Drop Priority | SO | stage table `0x71D900` | Active/validated |
| 4 | `summon_rates` | Summon 70/20/10 | SO | pools `0xB95FD0`, `0xB96CF0` | Active/validated |
| 5 | `summon_rates_50_30_20` | Summon 50/30/20 | SO | pools `0xB95FD0`, `0xB96CF0` | Active/validated |
| 6 | `expedition_bonus` | 10x Expedition | SO | table `0xBBC2D0`; 5 call sites + cave `0xB333EC` | Active/validated |
| 7 | `english_localization` | English UI, Shop, Summon & Bootstrap | SO + DEX + assets | gates `0xAA7CFC/0xAA7DB0`; Qty `0x4D5BA3`; 4,095+ JSON arrays + 44 boundaries + 796 `.rodata` strings + 2 SSO insns (`0xA4B17C`/`0xA4B184`); 47 bootstrap strings + `saveCopy`; `stringtableenglish` (10) & `shipyarddataenglish` (4) | Active/validated |
| 8 | `event_discount` | 90% Event Shop & Special Product ÷10 | SO | JSON `shop_content:2` (`tab_pos: 3` ÷100 from stock; skips `2040031`/`2097153..2097155`) | Active/validated |
| 9 | `event_gene_unlimited` | Event Shop Hero Genes 1,000/Purchase Unlimited | SO + assets | JSON `item_category:18` (`34` rows -> `limit_type:1,limit_max:999`), `0x880904` -> `0xB29980`, `0x986280`/`0x9A444C` -> `0xB29A80` (`"limit_max":1000,`); client `shopdata*.unity3d` uint8 `(255, 255)` | Active (server + client tables; 2.5.66) |
| 10 | — | ~~Mana Stone Compactor 3h~~ | — | Removed in 2.5.35 | — |
| 10b | `energy_flask_x10` | Energy Flask x10 Stamina | SO | `0xA65648` (`add x0, x19, #0x64` -> `#0x3e8`) | Active (1000 stamina, 2026-11-09) |
| 11 | `gold_cylinder_x10` | Gold Cylinder x10 | SO | hook `0xA65178` (`mov w8,#0x2710`) -> cave `0xB34CD8` (`level*100000+100000`) | Active (2.5.35; cave SHA pinned) |
| 11b | `mana_cylinder_x10` | Mana Stone Compactor x10 | SO | `0xA6585C` (`mov w9,#0x14`->`#0xc8`), `0xA65868` (`mov w11,#0x3c`->`#0x258`) | Active (2.5.35) |
| 12 | `event_coin_x10` | 10x Event Coin | SO | hook `0x8D05C0`, cave `0xB333CC` | Active/validated |
| 13 | `guild_raid_score_fix` | Guild Raid 64-bit | SO + client | `0x831CE4`, `0xAB00D8`, caves `0xB335C4/0xB33424` | Active/validated |
| 14 | `single_black_hammer` | 1 Black Hammer | SO | `0x8A7404` | Active/validated |
| 15 | `single_gem_fang` | 1 Dragon Fang Opens All 3 Slots | SO + client | server `0x7F5148` (`mov x24, #1`); server all-holes hook `0x8ADE80` -> cave `0xB2AD10` (`update_equipment_hole_json` for holes 1..3); late hook `0xAB3384` -> cave `0xB3367C` (RVA `0x1DCACEC` `b.le` -> `b`) | Active (2.5.47; 1 fang opens all 3 slots, client gate relaxed) |
| 16 | — | ~~Select All 4★/5★~~ | — | Removed in 2.5.35 (caused client freezes) | — |
| 17 | — | ~~Limit Break 50% (gold / gold+material)~~ | — | Removed in 2.5.35; only `limit_break_cost_tenth` remains | — |
| 18 | `coocoo_exp_x2` | Coocoo EXP x2 | SO | `0x7FCF30` | Active/validated |
| 19 | `stamina_cost_half` | 50% Dungeon Stamina (default in `--all`) | SO | `0x8D744C` | Active; used by `--all` (UI still displays/validates full cost) |
| 20 | `stamina_potion_1000` | Stamina Potion 1000 | SO | `0x8EC1E8` | Active; runtime validated (1000) |
| 21 | `lan_redirect` | LAN redirect | SO + DEX | shim `0xAB6858`; sites `0xAAD9F8…` | Active/validated |
| 22 | — | ~~Stamina Cashback 50%~~ | — | Removed in 2.5.35 (`tools/stamina_cashback.py` deleted) | — |
| 23 | `campaign_shop_discount` | 90% Campaign Shop Discount | SO + assets | JSON shop content 1, 3, 5, 6 + friend shop, `price_count`/`price_friendship_point`, nine category-6 `price_coin` rows and one assembled-price fragment; client `shopdata*.unity3d` `_friendPrice` and category-6 `_coinPrice`; `shopcontentsdata*.unity3d` `_purchaseNum` | Screenshot item prices verified in server response; debit pending |
| 24 | `mode_drops_x10` | 10x Mode Drops (6 Modes) | SO + assets | Unknown Paradise (`0x75EB90` 10x weekly, `0x8E69F4` 500+500 daily scales; event `10002` `0x75F6C0` preserved for Mobile Repair Shop), Honor grant `0x83FCF0` + rank points `0x95563C`, Dimension (`0x94B528`, genes `0x83C1E4`/`0x83C25C`), Nephthys item cave `0xB33734`, Library, Lost Island | Active (daily 500+500 scales, 10x weekly, Honor 60 coins / x2 points, Instant Repair preserved) |
| 25 | `battle_arena_fix` | Battle Arena Team Save Fix | SO | `0x95C698`, `0x95C750`, `0x95CAB0`, `0x8B5288`; PvP hooks `0x83A384`/`0x83A21C` -> caves `0xAC81B0`/`0xAC8200` | Active/validated |
| 25b | `battle_arena_save_fix` | Battle Arena Save (client hook) | SO installs client patch | late site `0xAB337C` (covault finalization epilogue) -> cave `0xB33634`; base from global `0xBE3798`; client RVA `0x1AA6FCC` `88029f9a` -> `e80314aa` (`mov x8, x20`) | Active/validated at runtime (client memory patched, no covault abort, 2026-11-10) |
| 26 | `guild_raid_mercenary` | Guild Raid Self-Mercenary | SO | hook `0x930100` -> cave `0xB34860`; reads the weekday hero and filters owned equipment, runes, costume and soulgears; when absent or invalid, resumes the selected stock hire | Active; no-costume and missing-weekday cases validated on emulator |
| 27 | `event_limits_daily` | Daily Event Shop Limits | SO + assets | JSON `limit_type=3` and `limit_type=4` -> `1`; client `shopdata*.unity3d` and `shopcontentsdata*.unity3d` type 3/4 -> 1 | Active (2.5.36; 1,423 server rows + event-shop counter hook + every localized client table) |
| 28 | `no_equip_drops` | Remove Equipment Drops | SO | stage table `0x71D900`, `equip_chance` at `+40` (421 rows; the 10 Equipment Maze rows 786-795 keep theirs) | Active/validated (431 stages, 2026-11-08) |
| 29 | `recycle_hammer_rewards` | Recycling Capsules Give Transcendence Tickets | SO | grade `0x89CCD0` -> `0xAC8240`; pick `0x9A3240` -> `0xAC8290`; completion `0x89D150` -> `0xB333A0`; selector `0x89CEF8` -> `0xB33820` | Removed in 2.5.35; historical only |
| 29b | `recycle_six_star` | Recycling Grants 6★ Equipment | SO + assets | `kFwtEquipRewardRows` `0x639760` rows in groups 102-111 -> 6★ set pieces with balanced set and piece weights; client `equipreward.unity3d`/`equiprewardjapan.unity3d` | Active (873 rows, `--all` default, 2026-11-09) |
| 30 | `upgrade_no_fail_above_20` | No Upgrade Failure Above +20 | SO | success table `0x6BAE64` | Active/validated (100% for +21..+26, 2026-11-08) |
| 31 | `limit_break_cost_half` | 50% Limit Break Cost (Gold + Fruit) | SO + assets (`limitbreakcost.unity3d`) | table `0x756CF0`, fields `+16` and `+20` | Removed in 2.5.35; historical only |
| 32 | `devil_boost_x10` | 10x Devil's Soul EXP Boost | SO | float `0x6C49D8` (2.0 -> 20.0) | Active/validated (31,900 EXP from one EXP Coocoo + Devil's Soul, 2026-11-08) |
| 33 | `sacred_lands_restore` | Restore Sacred Lands Set | assets (SetItemTable + EquipSelectList) | grade `4028` 1 -> 4 in all localized `setitemtable*.unity3d`; group `4028` added to the ★6 lists `10003`/`10006` as BCD-hex code `16424` (removed from the ★4 lists `10001`/`10004`); critical hash `A6AE…` updated in DEX | Active/validated (device datatables: grade `[4, 4]`, ticket rows present, 2026-11-08) |
| 34 | `coocoo_level_x2` | Coocoo Level x2 | SO | Coocoo Garden / Pit of Nephthys stage table `0x735488`, 30 rows × 140 bytes, level fields `+68/+72`; 700xxx, 701xxx and 702xxx; final stage 220 -> 440 | Active/validated at runtime (Rock Garden 10 drops 4× level 440, 2026-11-08; 702 tier added for the post-reset bug) |
| 35 | `ship_parts_90_off` | 90% Off Battleship Parts | SO | `worldboss_ship_part_gold_cost` cost arrays `0x75F790` (30), `0x75F880` (10), `0x75F950` (4), 41 non-zero int64 values, `ceil(cost / 10)` | Active/validated at runtime (part 1→2 charged 500 instead of 5,000 gold; CLI/API alias `--ship-parts-half` / `apply_ship_parts_half`) |
| 36 | `crystal_skill_90_off` | 90% Off Core Crystal Upgrades | SO + assets | `WORLDBOSS_SHIP_SKILL_LEVELUP` immediate `0x84A2C0` (50 -> 5 Kraken Scales); 29 `crystalskillcost.unity3d` rows (50 -> 5) | Active/validated at runtime (skill 1→2 charged 5 scales, 590 → 585, 2026-11-08) |
| 37 | `gem_mining_x10` | Gems x10 (Mining) | SO | `GemMiningStateAccess::mine` count site `0x8AB110`; cave `0xB33830` | Active (10 gems per roll, including the 20-crystal paid roll) |
| 38 | `gem_mining_types` | Gem Type Restriction | SO | `GemMiningStateAccess::mine` index site `0x8AB08C`; cave `0xAC8260` | Active (MP/Counter/Dodge/Hit only) |
| 39 | `gem_upgrade_gold_half` | 50% Off Gem Upgrade Gold | SO | `GemStateAccess::graft` fee site `0x8ACA6C`; `sub x0, x22, x26` -> `sub x0, x22, x26, lsr #1` | Active (actual gold debit halved) |
| 39b | `gem_level6` | Gems Level 6 | SO | 9 gem-code strings at `0x21BD6F`, `0x4D4F78`, `0x499897`, `0x5FE5E8`, `0x3B2D83`, `0x2A3B7E`, `0x41516C`, `0x546E6C`, `0x505EC3`; last digit `1` -> `6` | Active/validated at runtime (lobby gem screen gives level-6 gems, 2026-11-09) |
| 40 | `guild_raid_reward_x10` | Guild Raid Rank Rewards x10 | SO | tables `0x758260` / `0x7583A0`; 32 amounts x10 | Active (daily + weekly mails, 2026-11-09) |
| 40b | `option_max_attributes` | Max Quality on Every Option Roll | SO | Transfer each attribute and equipment-grade pool's roll weight to its highest-quality rows, using the quality table at `0x634060` | Active (enabled by default in the GUI and `--all`; compatible with percentage-only rolls) |
| 42b | `equipment_single_mod_stone` | One Modification Stone | SO + client | server `equipment_option_change_material_count_json` `0x8A4DC8`, site `0x8A4F3C` (`csinc` -> `mov x0, #1`); client hook `0xAB3388` -> cave `0xB337B4` patches `0x1CF069C` (`mov w1, w23` -> `mov w1, wzr`) | Active/validated at runtime (cost label and confirmation show 1 stone; server charged exactly one with two locked lines) |
| 42c | `equipment_percent_options` | Percent-only Equipment Options | SO + assets (`randoptiontable.unity3d`) | server table `0x621E60`, 1856 rows × 40 B, direct and scaled flat groups -> six grade weights zeroed plus the zero-weight picker fallback at `0x9A2AAC`; client value types 1 and 4 -> all six `_weightN` zeroed | Active (weights + fallback) |
| 42d | `equipment_upgrade_10_guarantee` | +10 Upgrade Always Succeeds | SO + assets (`equipsuccessprobability.unity3d`) | fail-probability table `0x6BC118` index 9 (`0x6BC160`, 8 B) `595082` -> `0`; client `equipsuccessprobability` row 9 also `_successProb1..6=100000` | Active/validated at runtime (10/10 direct server requests went +9 -> +10; +10 -> +11 still fails) |
| 42 | `equipment_lock_fix` | Locked Options Survive the First Roll | SO | NOP at `0xA18354` (`EquipmentStateAccess::change_option` `0xA1832C` calling `refresh_equipment_options_for_code_json` `0xA16FB8`) | Active/validated at runtime (0 lock violations after the fix; before it 10 violations in 17 transitions) |
| 43 | `rune_quality_factor` | Rune Attribute Quality x10 + Percent Only | SO + assets (`runeoption.unity3d`) | `rolled_rune_options_json` `0xA2E65C`: bonus load at `0xA2EB90` -> `movz x9, #min(10000, 450 * factor)`; 780 flat weights (`_valueType` 1 and 4) zeroed in the verified rune option table at `0x6ED510` and in the client `runeoption.unity3d` rows (`_valueType in (1, 4)` -> `_weight=0`) | Active (server + client tables; 2.5.66) |
| 43b | `rune_option_quality` | Rune Options Max Mastery Row | SO | `rolled_rune_options_json` `0xA2E700` (`bl mastery_level_in_state` -> `mov x0, #0xf`) plus the `kFwtRuneOptionRows` weight rewrite | Active (always indexes the mastery level 15 weight row at `0x719F10`; only each pool's top-quality rows keep weight) |
| 44c | `rune_upgrade_discount` | +12..+15 Rune Upgrades Guaranteed + 90% Off | SO + client code | `kFwtRuneEnchantRows` `0x75797C` rows 12–14, `rune_decided_enchant_cost_json` `0x914F2C`, client cave `0xB2A360` (hook `0xAB338C`) rewriting `0x1C5B484` | Active (no failure weights, gold ÷ 10, Awake shows 95,060) |
| 44 | `rune_box_random_roll` | 4★ Rune Box Rolls Slot and Type | SO | `pick_battle_rune_code` `0x982C1C`: `0x982F04` (`-slot`) and `0x983178` (type loop seed) -> cave at `0xB3981C` (68 B, xorshift32); `0x982D2C` (`-grade`) and `0x983024` (`-quality`) stay deterministic | Active/validated at runtime (2026-11-12) |
| 44b | `rune_box_random_type` | 4★ Rune Box Type Table | SO | `kFwtRuneRewardTypeRows` `0x61E134`, rows 11..13 -> group 9, weight 1000, types 0/1/2 | Active (covers reward-mail table path; shop box path also uses `44`) |
| 45 | `limit_break_cost_tenth` | 90% Hero Limit Break Cost | SO + assets (`limitbreakcost.unity3d`) | `kFwtCreatureLimitBreakCosts` `0x756CF0`, 45 rows x 24 B, quantity `+16` and gold `+20` divided by 10 | Active; mutually exclusive with `limit_break_cost_fixed` |
| 45b | `limit_break_cost_fixed` | Flat Hero Limit Break Cost (1M gold + 100 Balance Jade) | SO + assets (`limitbreakcost.unity3d`) | `kFwtCreatureLimitBreakCosts` `0x756CF0`, all 45 rows: quantity `+16` = 100, gold `+20` = 1,000,000; client rows `_rewardValue02`/`_cost` set to the same pair | Active; shipped by `--all`; mutually exclusive with the 90% profile |
| 46 | `soulgear_enchant_always` | Soulgear Enchant Always Succeeds | SO | `SoulgearGrowthStateAccess::apply`: verdict `cset w8, lo` at `0x8B3B4C` -> `mov w8, #1` | Active; gold-paid enchant always succeeds (soulgear upgrade has no roll) |
| 47 | `no_win_box` | Hide Phantom Coocoo Boxes | SO | Battle advertisement off at `0x8DA77C`; Subjugation box gate at `0x8CFC7C` skips bonus boxes for mapped hero-gene stages | Always active |
| 48 | `guild_raid_fire_support` | Guild Raid Fire Support (100% HP + Minion Auto-Cast) | SO + client + assets (`guildskilldata.unity3d`) | `guildskilldata` effect `1048578` -> `_value01=1.0, _value01Factor=0, _value02=0, _value02Factor=0`; runtime hook `0xAB335C` -> `0xB2ABC0` gates `0x018E7060` (`Player$$ExecuteReservedLordSkill`) on `GetEnemyWithoutBossMultiTargets().Count > 0` for `0x20000002` | Active (100% maxHp on minions; reserved auto-cast holds until minions spawn on map; other skills unchanged) |
| 49 | `guild_raid_skills_max` | Guild Raid Skills Maxed (1M / 100%) | assets (`guildskilldata.unity3d`, `guildskillinfo*.unity3d`) | Effects `1048577` (1M flat boss dmg), `1048579` (100% 1-hit DR), `1048580` (100% HP), `1048581` (100% MP), `1048582` (20 debuffs dispelled), all factors `0.0`; Absolute Protection (`536870915`) also links `effect03=1048581` (`target=1`) across all 8 `guildskillinfo*` bundles | Active (composes orthogonally with `guild_raid_fire_support`) |
| 50 | `guild_raid_boss_no_counter` | Guild Raid Boss 0% Counter Rate | assets (`monsterdata.unity3d`) | All 70 Guild Raid boss rows (`400-01`..`400-07` host + spawn levels 1..9, `_boss == 100`): `_car = -1.0` -> `0.0` (overrides `CreatureData._baseCar = 0.03`) | Active (all Guild Raid bosses at 0% counter rate) |
| 52 | `guild_raid_protection_persist` | Absolute Protection Persists for All Hits | SO (runtime client patch) | mid-function hook `0xAB32F4` -> cave `0xB2AE18..0xB2AFC0` (424 B) patching client RVAs `0x1877C60` (`bl RemoveMultiTarget` -> `bl GetMultiTarget`), `0x1BAA2FC` (`b.lo -> nop`), and `0x1BAA318` (`b.ne -> nop`) via `PATCH_IL2CPP_HELPER` + `mprotect` fallback | Active (07.09; shipped in `--all`, protects all hits for full 1-turn duration) |
| 51 | `hero_exp_cap` | Hero EXP Cap & Limit Break Floor | SO | `creature_level_max_value_json` floor `0x902008` -> `mov w20, #0x46 ; b 0x9020b8`; battle/expedition EXP hooks `0x80963C`, `0x81831C`, `0x945E30` -> cave `0xB2AD70` (`creature_max_total_exp_for_level_json`) | Always-on bug fix; prevents Lv71 EXP overflow and unlocks Limit Break for existing Lv71 un-transcended heroes |
| 53 | `convert_hex_guard` | Non-Hex Inventory Sync Guard (KB-001) | SO (runtime client patch) | post-Covault installer `0xAB3370` -> cave `0xB2B098` patching `UtilFunc$$ConvertHexU32+0x94` (`0x0181178C`) to return `-1` on non-hex/`>8`-char `item_code` strings instead of throwing `FormatException` | Always-on bug fix (`08.07`); prevents `OnGetMyItemInfo` from aborting on corrupted template rows (`13000K`, `13000Y`) so later items (`2040031` Mythical Stones, `200002` Green Gems) load on restart |
| 54 | `trait_max_quality` | Traits: Max Quality Rolls (Grade 5 / Pink) | SO | `kFwtPotentialDataRows` (`0x6CBBC8`, 393 rows × 68 B) + `kFwtPotentialGradeRows` (`0x6D242C`); 58 weighted `(potential_type, slot_phase)` pools concentrate 100% weight on grade-5 rows (`130` lower/top rows updated) | Active (13.01; keeps exact per-attribute odds while guaranteeing grade 5 on every Trait roll) |
| 55 | `trait_allow_duplicates` | Allow Duplicate Hero Traits Across Slots | SO | `choose_potential_code_json` (`0x8BFDF0`), site `0x8BFF74` (`b.eq 0x8C00F0` -> `b 0x8C00F0`) | Active (13.02; bypasses cross-slot `potentialType` `std::set` exclusion while keeping `w4 = 1` current-slot `pt_code` exclusion) |
| 56 | `limit_break_step_10` | Limit Break +10 Levels (to Lv 120) | SO + assets (`limitbreakcost.unity3d`) | `kFwtCreatureLimitBreakCosts` `0x756CF0`, 45 rows x 24 B, `level_after` (+4) / client `_levelAfter` set to `min(120, ((level_before // 10) + 1) * 10)` | Active (13.03; shipped by `--all`, orthogonal to cost profiles) |
| 57 | `merlin_auto_support` | Merlin Slot-1 Auto Support (Magic infusion on Awake CD==1) | SO (runtime client patch) | post-Covault installer `0xAB3300` -> caves `0xB2B1B4..0xB2B530` (892 B) + `0xB2B620..0xB2B650` (48 B awake-CD trampoline calling client `0x1606428`) patching `AIStatePhaseFindSupport`/`InPlace` `IsUseSupportSkillState` (`0x20EDBCC`, `0x20F1AF0`) & `CompareFindTargetStep+0x178` (`0x20EEF2C`, `0x20F3338`) via `PATCH_IL2CPP_HELPER` | Active (14.01 + 14.02 + 14.03; Slot 1 + Auto Mode only, true remaining Awakening cooldown via `GetCurrentCoolTime`, skills before bonus/item cells, tie-break by strongest Awakening-skill damage instead of slot order, keeps healing rules & enemy fallback untouched) |
| 58 | `trait_multi_unique` | Traits: Unique Attributes per Multi-Roll Batch | SO | `REQ_CHANGE_CREATURE_POTENTIAL` (`0x7FF69C`, `0x7FF7F4`) + `choose_potential_code_json` (`0x8BFE30`, `0x8C01E8`, `0x8C0524`, `0x8C07C8`) -> cave `0xB2B530..0xB2B620` (240 B) tracking a 63-bit batch `potentialType` bitmask in callee-saved `x27` | Active (13.04; shipped by `--all`, composes with `trait_allow_duplicates` `13.02`, falls back gracefully if candidates exhaust) |
| 59 | `trait_immunity_weight_x2` | Traits: Double Immunity Weights (Slots 3-5) | SO | `kFwtPotentialDataRows` (`0x6CBBC8`) rows `300` (`id=35001, col=6`), `301` (`id=36001, col=12`), `302` (`id=37001, col=9`): stock weight `335` -> `20000` (2x normal `10000` stats) | Active (13.05; shipped by `--all`, orthogonal to `trait_max_quality` `13.01`) |
| 60 | `dungeon_recom_info` | Safe `DUNGEON_RECOM_INFO` Response (`08.08`) | SO | `fwt::EmbeddedStub::handle_json_request` dispatch call `0x7DAED0` (`bl 0x7E4030`) -> cave `0xB301F8` (734 B, parseEncoding family): byte-scans the request for `"DUNGEON_RECOM_INFO"`, forwards other CMDs untouched, answers `recom_list:[]` with an `int_field` packet_no echo (`0x7E08B8`); no `StateSnapshot` is loaded | Always-on bug fix (08.08); empty, shape-correct list; avoids the `StateSnapshot` double free found on the recommended-hero screen |

| 61 | `guild_raid_skill_turn_gate` | Guild Raid Lord Skills Auto-Cast Once per Turn | SO + client (runtime) | boot word `0xAB3374` (`mov w4, w19` -> `bl` cave `0xB30990`, 388 B) installs the 4-word absolute stub over `Player$$ExecuteReservedLordSkill` RVA `0x018E6FF0` (expected `0x2A1403E0, 0xAA1F03E1, 0x97FC1B68, 0x370019C0`) via `PATCH_IL2CPP_HELPER`; the body replays the block and gates `0x20000001/0x20000003/0x20000004` on `{instance, turn, mask}` at `0xBE62C8` -> hold `0x018E7334` / mark + resume `0x018E7000` | Active (07.10; shipped in `--all`; Fire Support `0x20000002` untouched) |
| 62 | `mp_gem_bonus` | MP Gem Bonus (Max MP from MP gems) | SO + client (runtime) | boot word `0xAB336C` (`add x2, x2, #0x3fd` -> `bl 0xB30DB0`) in cave `0xB30C88..0xB30FFC` (884 B) self-relocates the 4 stock prologue words of `StatContainer.GetMaxMPBonusConstant` (`0x16E4EBC`) after structural validation into replay buffer `0xB30FD8..0xB30FF8`, installs a 4-word absolute stub via `PATCH_IL2CPP_HELPER`, type-checks `dataContainer->klass->vtable` (`+0x122` / `+0x130`, clamped to 255) for `CreatureDataContainer.GetEquipment(int)` (`0x1F714E0`), dispatches `i = 0..14` through the matched vtable slot, and adds positive `GemAttributes._mp` (`+0x4C`) via `InventoryGemsManager.get_Instance` (`0x1EF3778`) and `GetBonusAttributes` (`0x1EF0168`) | Opt-in (12.07; excluded from `--all` pending device validation) |
| 63 | `riddle_merc_cancel_fix` | VIP Mystery Dungeon Mercenary Cancel Fix | SO | `RIDDLE_START` `pending_battles` gate `0x804C84` (`tbz w19, #0, #0x804d24` -> `b #0x804d24`) | Always-on bug fix (`08.09`); prevents ticket lockout when cancelling mercenary selection |
| 64 | `dungeon_retreat_fix` | Dungeon Retreat/Defeat Result Fix | SO | `dispatch_json_impl`: `0x8080B0` (`GAME_RESULT` `cbz w8, #0x810740` -> `nop`), `0x81115C` (`INFINITY_RESULT_GAME` `b.ne #0x8117e0` -> `nop`), `0x812B80` (`TOG_RESULT_GAME` `cbz w8, #0x813168` -> `nop`), `0x8167BC` (`RIDDLE_RESULT` `cbz w8, #0x81d7f0` -> `nop`) | Always-on bug fix (`08.10`); prevents false `ERROR: -101` (`"Not enough Crystals."`) when giving up or losing in battle while suppressing win rewards and clearing `pending_battles` |
| 65 | `awake_animation_clips` | Alex & Sione Simplified Awake Animations | SO (runtime client) + Resources (`assets/fwt_resources_v1.zip` -> `character/player/{paladin,scione}.unity3d`) | Clones `Dominic_Skill3` -> `Paladin_Skill3` (`3.57s`), `Dojin_Skill3` -> `Scione_Skill3` (`3.67s`) and `AndroidGirl_Skill2` -> `AndroidGirl_Skill3` at `_animationNames[16]`; switches `SkillContainer::get_animationType` (`0x2022FA0`) return from `3` (`Skill2`) to `0x10` (slot 16) in `12.01`/`12.04`; chains `0xAB3378` -> cave `0xB29800..0xB29980` to redirect Auto-Battle `ExcuteAttackStateWithAwakeningSkill` (`0x1A3901C`) -> `0x1A390F8` (`AttackState`) | Default (`12.08`; included in `--all`, requires `--alex-awakening` and/or `--sione-awakening`) |
| 66 | `story_skip_button` | Story Dialogue Skip Button | SO (runtime client) + RW scratch | post-Covault epilogue word `0xAB3368`; cave `0xB323EC..0xB329D8` (1,516 B); client RVAs `0x1787194` / `0x1AB1970` / `0x1D24104`; scratch `0xBE6B48..0xBE6B58` | Active (`01.11`, 2.5.68) |
| 67 | `costume_shop_discount` | Costume Shop 90% Discount (Hero & Lord) | SO (`.rodata` JSON) | in-place `"shop_kind":22` / `"item_category":16` `price_jewelry` -> `max(1, price // 10)`; leading-space padding preserves byte length, no cave | Active (`02.14`, 2.5.67) |
| 68 | `kitty_awakening` | Kitty Awakening: Overdrive Cannonball | SO + assets | `0x110065` -> `0x110066`; Momo donor `0xBA33C8`; `_skill4` -> `0x100065`; cave `0xB2D2F8..0xB2D8D8` (1,504 B) | Active (`12.09`, 2.5.68) |
| 69 | `kitty_rebalance` | Kitty Skills, Passive & Lava Terrain | assets (24 UnityFS tables) | creature rows `0x110061..0x110066` / `0x310065`; `_moveType1 = 6` (Lava); effect IDs `0x10006101`–`0x10006106` | Active (`12.10`, 2.5.68) |
| 70 | `kitty_heros_mark` | Kitty's Hero's Mark — Molten Core | SO + assets + runtime client | `soulgearId 0x11006110`; overlap group `20565`, set group `30065`, set skill `0xB12065`; server cave `0xB2E0F4..0xB2E194`; Lv10 hook `0xB2E198..0xB2E630` via `0xAB32FC` | Active (`12.11`, 2.5.68) |
| 71 | `basic_skill_max` | Basic Skills 1-4 One-Click Max Upgrade | SO | `SKILL_LEVELUP_CREATURE` call `0x800E40` -> `level_up` `0x8C4A54`; gene split `0x8C4CF0`; cave `0xB3B608..0xB3BA84` (1,148 B) | Active (`13.06`, 2.5.65) |
| 72 | `event_shop_always_open` | Event Shop Always Open | SO (`.rodata` JSON) | 4,409 `"start_date":"2026-06-01 00:00:00"` -> `2000-01-01` and 4,356 `"end_date":"2026-12-31 23:59:59"` -> `2099-12-31` (byte-length preserving, no cave) | Always-on bug fix (`08.13`) |
| 73 | `endorsi_reflect_duration` | Endorsi Skill 2 Reflect Duration (2 turns) | assets (8 `skilldata*.unity3d`) | `_turnEnd` 0 -> 1 on skills `1052739` / `3149891`; stock `_effect01` `19206208` / `19206210` verified; tooltip `@0-1` renders `_turnEnd + 1` | Active (`12.12`, included in `--all`) |
| 74 | `friend_delete_limit` | Unlimited Daily Friend Deletions | SO (post-Covault client installer) | `0xAB0118` (`bl 0xAB575C`) -> wrapper cave `0xB2B650` (256 B, `parseName` free tail) calls the friend-delete installer `0xB3D544` (156 B, `FunctionType::printRight`), which replays the stock helper and rewrites client RVAs `0x1C3F904` / `0x1C40938` (`cmp w0/w20, #5` -> `#500`) through `PATCH_IL2CPP_HELPER`; the wrapper then installs a 4-word stub at client `0x1AB6690` (`ScoreManager.CalculateFinalScoreGrade`) whose body sets `deadMemberCount=0` only for story 9-1 (`0x121010`-`0x121012`) and otherwise replays the four stock instructions before resuming at `0x1AB66A0` | Always-on bug fix (`08.14`; also carries the solo-story 9-1 rank correction) |
| 75 | `guild_raid_set_buffs` | Guild Raid Set Buffs (Hail to the Lord! & Peace of Mind) | assets (8 `skilleffecttable*.unity3d`, 8 `skilldata*.unity3d`) | Hail 2pc `154145081` 3% -> 5%; 3pc `154145088` 800 -> 8,000 Attack and `154145089` 8% -> 10%; Peace 2pc `155193478` type 56 -> 36 (30,000 Defense ignore, value type 4); 3pc keeps `155193479` (+2 turns) and binds new reflection effect `155193482` (type 24, 0.4, precondition 74/7.0); Peace tooltips updated in the six localized text bundles, German/Spanish `-1` placeholders kept | Runtime pending (`03.17`, included in `--all`; no client-code changes) |
| 76 | `hp_percent_buff_caps` | HP-Percent Buff Caps (Attack ×25, Defense ×2) | assets (8 `skilleffecttable*.unity3d`, 8 `skilldata*.unity3d`) | Caps `37163009` / `37031937` 15,000 -> 375,000; `37163010` / `37163012` / `156242021` 10,000 -> 250,000; `37097473` 5,000 -> 10,000; `156242020` 6,000 -> 12,000; clones `37163013` / `37031938` / `37097474` for playable-only (`1083155` / `2299025` keep the stock rows); cap literals rewritten in the ten affected tooltips per locale (German/Spanish placeholders kept) | Active (`13.07`, included in `--all`; no client-code changes) |
| 77 | `equipment_flat_rebalance` | Equipment Flat-Attribute Rebalance (sets ×25/×28/×2/×1.5/×3/×50) | assets (8 `skilleffecttable*.unity3d`, 8 `skilldata*.unity3d`) | 378 flat set effect rows in 266 sets rescaled by family multiplier and star factor (3★/4★ 0.60, 5★ 0.75, 6★ 1.00), rounded up in display units to the next multiple of 50 (Flat MP and MP regen: next multiple of 10), plus the 32 `_maxParameterValue` stacking caps (rounded with their row); five shared rows cloned (`161026100`-`161026104`) so each tier keeps its factor | Full `--all` (03.18; rounding added for 2.5.73) |
| 78 | `equipment_mastery_counter_rebalance` | Equipment Mastery & Counter-Attack Flat Rebalance (×2, base-50 rounding) | assets (8 `skilleffecttable*.unity3d`) | 27 flat set effect rows in 19 sets: Mastery (90), Counter-attack rate (83) and Counter-attack damage (85), each ×2 × star factor (3★/4★ 0.60, 5★ 0.75, 6★ 1.00) rounded up to the next multiple of 50, plus the `152047652` Mastery cap 1,000 -> 1,500; `152047700` shared by three 6★ sets | Full `--all` (03.19) |
| 79 | `set_ticket_completion` | Set Selection Ticket Completion (issue #19 icon-bearing standard missing sets) | assets (`equipselectlist.unity3d`) | Adds the 27 icon-bearing standard missing set groups (7 ★4, 18 ★5, 2 ★6) to both event and regular set-selection ticket lists `10001`/`10004`, `10002`/`10005` and `10003`/`10006` using BCD-hex group codes: 54 new rows, existing rows preserved; the four icon-less standard sets (`1106`, `2107`, `3119`, `4801`) are cut content and stay out; `1504` is sold in the Gemstone Shop and stays out; the six remaining hero-exclusive sets are opt-in via `03.22`; the DEX critical-hash contract follows the patched file | Full `--all` (03.20) |
| 80 | `equipment_book_all_sets` | Equipment Book Hidden-Set Visibility (issue #19/#26) | assets (`equiphidetable.unity3d`) | Clears `_collection` 1 -> 0 only on the five hidden sets with icon art (Warrior's Mindset 3801, Undaunted Fighter 4009, Essentials of Rest 4108, Peace of Mind 4113, Raboff's Great Strategy 5010); keeps the five icon-less cut sets (`1106`, `2107`, `3119`, `3148`, `4801`) hidden; `_type`, `_loading`, row order and all other rows preserved | Full `--all` (03.21) |
| 81 | `hero_exclusive_set_tickets` | Hero-Exclusive Set Ticket Completion (issue #26, opt-in) | assets (`equipselectlist.unity3d`) | Adds the nine exposed hero-exclusive icon-bearing sets (1 ★4 `2105`; 6 ★5 `3504`/`3505`/`3507`/`3521`/`3522`/`4107`; 2 ★6 `5141`/`5142`; `_setPreconditionid` 101) to the matching set-selection ticket lists using BCD-hex group codes: 18 new rows on top of 03.20 when both are enabled; existing rows preserved | Opt-in (03.22; not in `--all`) |
| 82 | `summon_pool_completion` | Server Summon Pool Completion (issue #24) | SO | Hooks `grant_set_equip_summon_json` (`0x9A6A28`/`0x9A6FFC`) into caves `0xB3C220..0xB3C638` (code) and `0xB3D5E0..0xB3D9FC` (data); appends 24 non-hero icon-bearing sets (7 ★4, 17 ★5) to both normal (144 -> 168 rows) and bonus (84 -> 108 rows) pools and and (when the opt-in `03.24` `tod_hell_six_star_sets` flag is enabled) replaces the `fwt_six_star_rotation_pairs` PLT stub (`0xB46160`) with a wrapper that extends 58 -> 60 pairs with the 3 remaining non-hero ★6 sets (5505, 5506, 5507); excludes every precondition-101 hero-exclusive set and the Gemstone Shop set 1504 | Full `--all` (03.23) |
| 83 | — | ~~★3 Set Selection Ticket (list 10014 + Friendship Point shop offer)~~ | — | Withdrawn in 2.5.75: the Equipment Maze (`03.27`) drops ★1-★5 gear, so the ticket lost its Friendship Point offer and the 200 Soul Stone row came back; the ★3 list `10014` left the client tables with it (history in `#### 83` and §86) | — |
| 84 | `equipment_maze_drops` | Equipment Maze Drops: Equipment Only (full tier pool) | SO | Stage table `0x71D900` rows 786-795 (`_rewardItemChance` 750 -> -1, `_rewardEquipChance` 150 -> 1000); embedded `equipreward` table `0x639760` (13,011 rows, 12-byte `(weight_no, weight_value, equip_code)`) weight tables 47-56 rewritten to the floor's star tier pool (★1 90, ★2 90, ★3 780, ★4 855, ★5 990 pieces; qualities 46303/1933/97/13/7; hero-exclusive `_setPreconditionid` 101 groups excluded): 5,610 rows taken from the 7,038 rows no server data/code path references (preserving `dungeonreward` tables, embedded shop `gacha_weight_no`/`10` tables, runtime shop weights 7/12 and alchemy 102-111) | Full `--all` (03.27; 2.5.79 preserves shop/alchemy weights) |
| 85 | `gem_upgrade_controls` | Gem Upgrade +/- Hold Repeat & Minus-to-Max (issue #20) | SO + client (runtime) | boot hook `0xAB0148` -> installer cave `0xB38800..0xB38AFC` (724 B) + payload cave `0xB3C9A0..0xB3CCB0` (736 B); 4-word stubs at client RVAs `0x1849D64` (`UpgradeGems.OnEnable`), `0x184A380` (`OnDisable`), `0x184AD5C` (`OnMinusClicked` wrap), `0x215E348` (`UIEventListener.OnPress`), `0x1CBC974` (`UICamera.Update`) plus 1-word guard NOP at `0x184AD58` | Active (`05.06`, included in `--all`; RW scratch `0xBE6CC0..0xBE6D00`, `LOAD[4].p_memsz` extended to `0xBE6D00`) |
| 85 | `set_ticket_whitelist` | Set Tickets Redeem Every Listed Set | SO | Site `0xA3FB60` (`fwt_equip_select_entry_enabled`, called from the mail claim at `0x9046D4` via PLT `0xB46D30`): prologue `stp x29, x30, [sp, #-0x20]! ; stp x20, x19, [sp, #0x10]` → `mov w0, #1 ; ret`, so the compiled stock whitelist stops refusing the sets `03.20`/`03.22` add to the ticket lists (`invalid_selection` on claim); the group still has to expand through `selector_group_equipment_codes` (every `equiptable` group, five qualities) | Full `--all` (03.28) |
| 86 | `alchemy_points_half` | Alchemy Recycle Points Halved | SO | `kBase` at `0x674E48` (36 int64) and the set-piece `kBonus` at `0x674F68` (144 int64) floor-halved in place (125 of 180 slots); `kMaxPoint` (`0x675558`) and the reward weights stay stock | Full `--all` (03.29) |
| 87 | `hero_flat_rebalance` | Hero Flat-Attribute Rebalance (13.08) | assets | 8 localized creature, skill and effect table sets | Full `--all` (13.08) |
| 88 | `transcend_4_5_star_26` | 4★/5★ Equipment Transcend to +26 (issue #18) | assets (`transcendtable.unity3d`, `transcendenchant.unity3d`) | Raises `_transcendMax` 10 → 16 for `_secretGrade` 1 and 2 (4★/5★) and clones the 594 6★ `+16..+26` `transcendenchant` rows at the stock `0.60`/`0.75` scaling ratios (1,188 added rows, total 3,132); `transcendovertable.unity3d`, 3★, Runes and 6★ stay stock | Full `--all` (03.31) |
| 89 | `fast_inventory_expansion` | Fast Inventory Expansion (+100 slots, 100 crystals) | SO | Six in-place instruction blocks: `0x88C4C4` generic next capacity from 5-slot to 100-slot arithmetic; `0x7EEBDC`/`0x7F470C` Rune price 100 and next capacity 200; `0x7EFB64`/`0x7F5CFC` Friend price 100 and next capacity +100 bounded by 500; `0x7EFB1C` removes the Friend expected-code equality check so the client's sequential codes reach the cap; stock caps stay Equipment 1,000 / Monster 600 / Rune 200 / Friend 500 | Full `--all` (03.30) |
| 90 | `sia_difficulty_consistency` | Sia Difficulty Consistency (15.01) | SO + assets (`dungeondata*`, `dungeonreward`, `firstrewarddata`, `monsterdata`) | All eight completed Sia islands: Hard/Hell EXP (+3000/+10 Hard, +5000/+20 Hell), mana x2, stage 4/8 energy x2 and 50 first-clear crystals; Hard/Hell recommended CP is 1.25x / 1.5x Normal (rounded half-up), `_recomLevel` unchanged; monster levels Normal+250 (Hard) / Normal+500 (Hell); Geumhwa first clears corrected from 5 to 50, Hell stage 2 extra creature (ordinal 17) removed, Hell stage 3 rebuilt from 7 Hard creatures. 112 server edits (96 reward rows + 16 first-clear rows); all seven difficulty rows per stage on the client. See [SIA_REMEDIATION.md](SIA_REMEDIATION.md) | Full `--all` (15.01) |
| 91 | `phamise_hard_hell` | Phamise (Island 9) Hard/Hell (15.02) | SO (4 lookup hooks and 16 reward/first-clear/sweep rows in dead demangler caves) + assets (all locales: `dungeondata*`, `monsterdata`, `dungeonreward`, `firstrewarddata`, `routedata`, `missiondata`, plus 16 new `gamedata/region-121` map bundles) | Stage 9-1 (solo Hella without equipment) keeps its stock level-10 monsters and HP/AP rates in Normal, Hard and Hell; adds 16 Hard/Hell stages, 132 monster rows (level +250 per step, HP x1.8, AP x1.2 like Geumhwa on stages 9-2..9-8, recommended CP 1.25x/1.5x Normal), 16 client `gamedata` map bundles (`_sub00` Hard / `_sub01` Hell) generated in the stock Geumhwa layout with per-difficulty `GameEventBattle` and `MonsterList`, 16 map routes (`0x121011`-`0x121082`, inserted after region 289's Normal routes with the stock Hard-to-Hell chain), 16 mission rows (Normal clones with only `_missionId` changed) and 16 reward rows (15.01 package, Balance Jade table 114 with Normal-11/-7 item weight on item-bearing stages) plus 16 first-clear rows of 50 crystals and 16 sweep-table rows mirroring the Normal stamina costs (so `DUNGEON_SWEEP` accepts the Hard/Hell ids instead of returning -101); Normal stage 1's leftover `_missionLevel` 5 is normalized to -1. The `_turnlimit` of 34 is unchanged. The always-on client rank correction for 9-1 is described under `friend_delete_limit` (74). Stock 942-row reward and 916-row first-clear server arrays are not resized; hooks at `0x8CEE88`/`0x8CD6C4`/`0x981A44`/`0x80219C` fall back to 16 reward/first-clear rows and 16 sweep rows in caves `0xB2D984`, `0xB3101C`, `0xB36EE4`, `0xB39444`. See [SIA_REMEDIATION.md](SIA_REMEDIATION.md) | Full `--all` (15.02) |
| 92 | `ark_hard_hell` | Ark (First Continent) Hard/Hell (16.01) | SO (3 runtime fallbacks and a 140-byte RW scratch) + assets (8 `dungeondata*`, `monsterdata`, `dungeonreward`, `firstrewarddata`, `routedata`, `missiondata`, plus 45 new `gamedata/region-101..104` bundles) | 11 combat regions (0x101-0x109, 0x110, 0x111), 123 stages: 246 dungeon rows, 246 route rows (Hard/Hell chains after each normal block, preserving the post-game 0x108160 route), 246 reward rows (Sia package), 246 first-clear rows (50 crystals), existing Hard/Hell monster stats scaled to Hard+250/Hell+500 levels and HP x1.8/AP x1.2 (stock composition preserved; Normal -1 rates treated as default 1.0 before scaling), recommended CP 1.25x/1.5x Normal, 45 missing map bundles generated from Normal maps; 201 stock Hard/Hell bundles kept. Server fallbacks at 0x8CD6C4/0x8CEE88/0x981A44 in cave 0xB3ED94 accept the Ark ids, synthesize rewards from the transformed Normal row into 0xBE6BC0 and return 50-crystal first clears; composition with Phamise (chain), `campaign_xp`, `campaign_gold`, `no_equip_drops` and `gene_priority` is preserved. See [ARK_REMEDIATION.md](ARK_REMEDIATION.md) | Full `--all` (16.01) |
| 93 | `multi_extraction_expanded` | Multi Extraction Expansion (03.32, issue #28) | SO (1 cave + 1 hook) + assets (`stringtable.unity3d`, `stringtableenglish.unity3d`, `datapack.unity3d` prefab surgery) | Multi Extraction popup gains 4★/5★ grade rows and Unique/Legendary quality rows (5 grade + 5 quality), batch cap 25 → 99 with locked equipment excluded. Runtime cave `0xB2A75C..0xB2A7CC` hooks common-exit boot word `0xAB32EC`, rewrites client RVAs `0x1CE95F8`/`0x1CE9648` via `patch_words` `0xAB575C`; stringtable rows 98388 (25 → 99) and 98389 (Select All → Unique) in KR and EN; `datapack.unity3d` clones Grade3/Epic row subtrees (Grade4/5, Unique/Legendary, star sprites, quality-tag colours), compresses row pitch 79.55 → 47.0 and checkbox scale 0.8 → 0.7, extends controller PPtr arrays 4 → 6 with Select All last. Surgery idempotent/fail-closed; inspector requires datapack surgery, stringtables alone report Partial. | Full `--all` (03.32) |
| 94 | `lucas_awakening` | Lucas Awakening: Waaagaaarrrrr (12.13, issue #13) | SO + assets (27 UnityFS tables) | `0x130715` -> `0x130716`; Paper-type donor `1249317` (Blue Stone `2228277` x160); six-star `_skill4` -> `0x100716`; cave `0xB2E630..0xB2E880` (rebirth stub, 3 backwalk stubs, ID/cost stubs, 44 B candidate cost row) + scratch `0xBE6C50..0xBE6CB0` | Full `--all` (12.13) |
| 95 | `lucas_rebalance` | Lucas Skills 1-3 & Passive Rebalance (12.14, issue #13) | SO (runtime client ratio hook) + assets (24 UnityFS tables) | S1 160% max + Infection + 2,000 flat defense ignore; S2 180% max + enemy/ally Infection + enemy-only DoT (`17174625` target Enemy, condition 98) + Party max-HP Attack buff (`37163009`/clone `37163013`, condition 150 >=3 Infected, runtime ratio hook); S3 205% max + Woryeong Skill 2 range/AoE `(4,13)/(4,19)` + all-enemy Defense down (`20189256` condition 255) + 5,000 flat defense ignore; Passive 2-tile Infection, HP cap 40%, Attack 1.3%→4% per Infected up to 40%, 25% enemy Defense down within 1 tile while 3+ Infected exist via passive slot-4 precondition-150 links (`_preconValue=3.0`, marker `36769794`) to StartTurn helpers `1050391`/wing-Lv10 `1050392` (`SkillEffectType 132`, `_precondition=97`, 1-tile `Square_Self`); helpers `1050391`/`1050392` use one-turn statuses (`_turnEnd=0`) and the wing helper also carries the 5-Infected zombie clone `0x1007110E`; damage/Attack values scale to max at Lv10; Soul Gear wing (`4406`) per-Infected HP/Attack descriptions (`@2-2@3-2`) and threshold 5 Infected | Full `--all` (12.14) |
| 96 | `lucas_heros_mark` | Lucas's Hero's Mark — Kraaagrr? (12.15, issue #13) | SO + assets (40 UnityFS tables) | `soulgearId 0x13071110`; overlap group `20566`; set group `30066`; set skill `11557013`; set effects `0x10071120` (precondition 125, +10% Final Skill Power) and `0x10071121` (`SkillEffectType 36` party `IgnoreDefenceRateBuff`, condition 125, `_effectValueType=4`, 0.40 = 4,000 Defense ignore; stacks with Defense reductions); server kIds cave `0xB2E880..0xB2E920` chained after Kitty/Sione/Alex; icon reuses the stock Jenny Cowgirl / Wild West Girl mark icon `UI_Icon_Markofhero_WesternGirl_01` (no custom icon bundle) | Full `--all` (12.15) |
| 97 | `tower_ranking_delay` | Tower Ranking Bot Delay (17.01) | SO (3 hooks + date stubs) | Hooks the three `top_ranking_opponents()` calls used by Tower of Heaven (`0x9384B8`), Tower of Dawn/Infinity page (`0x94F5EC`) and Infinity local rank (`0x9508B8`) into `0xB2E920..0xB2E9E0`: Tower of Heaven shows the 1,000 bots only on Sunday UTC (last day before the Monday reset); Tower of Dawn shows them only on the last UTC day of the month (same UTC base as `normalize_infinity_yymm`); player Infinity entries and the stock `REQ_LORDS_RANK` (`0x950948`) and combat-power (`0x951280`) rankings stay untouched | Full `--all` (17.01) |
| 98 | `tower_weekly_reset` | Tower of Heaven Weekly Clear Reset (17.02) | SO (3 hooks + helper cave) | Filters Tower of Heaven clear lists (`0x939770`, `0x935EE8`) and stamps new clear rows in `REQ_GAME_RESULT_TOWER_HEAVEN` (`0x833FB8`) with the UTC week number using helpers in `0xB29B74..0xB29CEC`, so old all-cleared saves regain floor 1 and clears reset every Monday 00:00 UTC | Full `--all` (17.02) |
| 99 | `alchemy_extract_reset` | Alchemy Extraction Selection Reset (03.33) | SO (1 server cave chained from the ConvertHex installer) | Always-on client hooks at `0x1CE7A90` (`EquipmentMenuGUI.OnDisassemblySelectCancel`, prologue replayed) and `0x1CE95D4` (`BlockSelect` `AddSelectEquipment` call) installed at boot through `patch_words` `0xAB575C`. On Cancel/result close the wrapper calls `EquipmentDisassemblyGUI.ClearUpdate` and `EquipmentAlchemyExpectGUI.OnDisAssemblySelectCancel`, clearing both the popup's selected list and the alchemy gauge's material list. A rejected Multi Extraction item stops the scan, skips `AddSelectItem`, refreshes the inventory and returns without auto-extracting; accepted items stay selected for a normal Extract press. Chained from `convert_hex_guard`'s installer branch at `0xB2B104`; cave `0xB31D20..0xB31F4C` (556 B, after Lucas Rebalance's 296 B prefix). | Always on (built-in fix) |

Build & infrastructure fields on `PatchOptions` (not gameplay patches): `server_ip` / `server_port` (target endpoint when `lan_redirect` is enabled, defaults `127.0.0.1:8010`), `align_16k` (Android 16 KB page alignment, default `True`, disabled with `--no-16k`), `allow_unknown` (bypass reference-APK guard via `--force`), and `dev` (`DevOptions`, documented in [`docs/DEV_BUILD.md`](DEV_BUILD.md)).

Permanent fixes with no toggle (listed in [PERMANENT_FEATURES.md](PERMANENT_FEATURES.md)): `equipment_lock_fix` (03.03), `set_ticket_whitelist` (03.28), `battle_arena_fix` (07.01), `battle_arena_save_fix` (07.02), `guild_raid_score_fix` (07.05), `guild_raid_skill_turn_gate` (07.10), `guild_raid_mercenary_gems` (07.14) and the existing 08.03/08.06-08.14 fixes. 07.09 `guild_raid_protection_persist` remains an option; 02.04's Unknown Paradise lock fix is still mixed into that economy option.

### 3.1 Per-Patch Details

#### 1. `campaign_gold` — 10x Campaign Gold & Drops

- **Stage table**: `STAGE_TABLE_OFFSET = 0x71D900`, 942 rows × 140 bytes.
- For stages with hex prefix `10`, `11`, `12`:
  - gold at `+8` → `gold * 10`;
  - stamina at `+128` → `stamina * 10`.
- **Trampolines** at `0xB33314` (non-overlapping code cave inside unreferenced demangler function):
  - gold `0xA2C46C`/`0xA2C9A0`;
  - gene `0xA2CC44`;
  - mana `0xA2C644`/`0xA2CAD0`;
  - items `0xA2D0D4`/`0xA2D6C4` -> cave `0xB33734` (extended for Nephthys and
    Lost Island prefixes; stores the 0/1/2 flag at `[sp]`).
- Reference count: **381** rows.

#### 2. `campaign_xp` — 10x Campaign XP

- Same stage table; hero XP at `+4` and Lord XP at `+12` multiplied by 10x.
- Reference count: **381** rows.

#### 3. `gene_priority` — Hero Gene Priority

- Same stage table; `gene_weight` at `+22*4` and `gene_id` at `+23*4`.
- Stages `10/11/12/80/81` with gene > 0: `weight = max(gene_weight, highest_other_weight + 1)`.
- Reference count: **141** rows.

#### 4/5. `summon_rates` / `summon_rates_50_30_20`

- Pools:
  - `bonus`: `0xB9DFD0 - 0x8000 = 0xB95FD0`, 84 rows of 40 bytes;
  - `normal`: `0xB9ECF0 - 0x8000 = 0xB96CF0`, 144 rows.
- Row layout: `<iii>` weight, category, rotation; byte `+12` = special flag.
- Categories: 3 = 4★, 4 = 5★, 5 = 6★.
- Profiles:
  - 70/20/10: `{3:700000, 4:200000, 5:100000}`;
  - 50/30/20: `{3:500000, 4:300000, 5:200000}`.
- Largest-remainder apportionment preserves relative weights within each rarity tier.
- Reference count: **228** rows (84 + 144).

#### 6. `expedition_bonus` — 10x Expedition

- Table `0xBC42D0 - 0x8000 = 0xBBC2D0`, 19 regions × 120 bytes; hero XP at `+16` multiplied by 10x (`13200` on row 1).
- Trampoline hook at `0xA75904` branches to code cave at `0xB333EC`, multiplying rolled reward quantities by 10x (`mul x19, x19, x8` where x8=10).
- Reference count: **24**.

#### 7. `english_localization` — English UI, Shop, Summon, Server & Bootstrap

- SO gates & `.rodata`/`.text` server catalogs (`core/english_localization.py` & `core/english_localization_data.py`):
  - `0xAA7CFC` → `0xAA7D40` (string table gate);
  - `0xAA7DB0` → `0xAA7E24` (message box gate).
  - Quantity text at `.rodata 0x4D5BA3`: Korean `'수량\x00'` → ASCII `'Qty\x00\x00\x00\x00'`.
  - **Embedded server JSON catalogs (`.rodata 0x16F710..0x7994EC`)**: translates **1,735** unique Korean strings across all **4,097+** 1D/2D 5-slot JSON arrays (`shop_name`, `shop_desc`, `title`, `desc`, `button_title`, `battle_name`, `popup_title`, `popup_desc`, `event_title`, `coin_name`), covering the entire Shop hub, all mini-shops, Summon banners/tooltips, and events, with exact byte-length preservation.
  - **Boundary fragments (`JSON_BOUNDARY_PATCHES`, 44 entries)**: SHA-256-verified in-place replacements for every NUL-split JSON array across `.text` `std::string::append` chunks (including `0x215DE1` / `0x1DB35F` compatibility with `hero_shop_offers`) and 9-language event header arrays at `0x21C3ED` / `0x228C9F`.
  - **Small `.rodata` C++ strings (`RODATA_STR_PATCHES`, 796 entries)**: NUL-padded in-place replacements (Summon `Change Rotation` at `0x4D5C38`, rotation popup/timer, Tower of Dawn hints, missions, and event mails) within original UTF-8 byte budgets, preserving exact byte lengths for the 4 fixed-`memcpy` sites (`0x3EA282`, `0x3F16F4`, `0x40B370`, `0x547533`) and updating two ARM64 SSO instructions at `0xA4B17C`/`0xA4B184` for `0x466B4D` (`"5+ attempts"`).
- Client datatables (`assets/fwt_resources_v1.zip`):
  - `stringtableenglish.unity3d`: translates the **10** leftover Korean rows (`STRINGTABLE_EN_FIXES`) while **preserving its unencrypted plaintext `UnityFS` container format** (`was_encrypted = not data.startswith(b"UnityFS")` in `core/apk_tooling.py`). The stock client stores `stringtableenglish.unity3d` unencrypted and silently falls back to Korean `stringtable.unity3d` if given an AES-encrypted bundle; `inspect_english_localization_assets()` explicitly verifies plaintext `UnityFS` header + empty-Korean rows.
  - `shipyarddataenglish.unity3d`: translates the **4** leftover Korean repair labels (`SHIPYARD_EN_FIXES`) while preserving its AES-CBC container encryption.
  - Both update `ResourceContract` automatically.
- DEX `classes8.dex` (smali rebuild through apktool 3.0.3):
  - Translates all **47 unique hard-coded Korean bootstrap strings** (51
    `const-string` occurrences) across `FwtResourceBootstrapActivity*`:
    title, status, progress format, save-data prompts, failure details and the
    **Retry** button.
  - Replaces `FwtResourceBootstrapActivity.saveCopy()` with
    `return-object p1`, so every bilingual bootstrap prompt uses the official
    English copy.
  - apktool/smali reassembles the DEX, so the string table is re-sorted and
    ART's lexical verification passes. The old in-place rewrite changed the
    values without re-sorting and caused an instant ART abort.
  - `core.dex_smali.verify_dex_string_order()` checks the final table before
    packaging; SHA-1 and Adler32 are recalculated by the assembler.
- Reference count: **4,992** standalone modifications (2 SO gates + 1 Qty label + 4,937 server JSON/boundary/`.rodata`/SSO edits + 51 DEX literals + 1 `saveCopy` branch); when combined with `02.07`/`02.09`/`02.10`, the inspector verifies the combined catalog structurally.

#### 7.1 Bundled resource archive contract

`assets/fwt_resources_v1.zip` contains `laboratorytimezone.unity3d` and
`honorreward.unity3d`. Patching either file changes the archive bytes, so the
bootstrap's integrity contract must be updated in the same build:

- Original 0.682 v1574 contract: SHA-256
  `A687D7C576D98EFED71AA3748B8FDB96F28AF70B4E6777719E1474FA0B3C7BBD`,
  `files=8697`, `bytes=870464600`.
- The build computes `ResourceContract.from_archive()` from the final patched
  archive and rewrites, through the same smali pass:
  - `ARCHIVE_SHA256`, `MARKER_NAME`, `MARKER_CONTENT` and every marker literal;
  - `EXPECTED_FILE_COUNT` and `EXPECTED_UNCOMPRESSED_BYTES`;
  - the `isInstalled`, `writeMarker` and `cleanupObsoleteMarkers` copies.
- Current 2.0.1 contract: SHA-256
  `54AA3B7581DFC4134CA77BBA55086E04C2788619FA1B6EA36B1E1BD14FB42A93`,
  `files=8697`, `bytes=870472376`.
- The rewrite preserves every untouched ZIP local record and replaces only the
  two datatables (stored uncompressed), so the archive SHA is identical on
  Windows and Linux.
- Without this update a fresh install fails with
  `내장 리소스 크기가 계약을 초과했습니다.` / *Resource size exceeds the
  expected limit*. Existing installs appear to work only because the marker and
  extracted resources are already present.

#### 8. `event_discount` — 90% Event Shop & Special Product ÷10

- Regex match on JSON rows with `"shop_content":2`, plus the NUL-split
  continuation row for `2256278` at `0x4E9649`.
- Regular tabs charge `ceil(price / 10)` (90% off stock); `tab_pos: 3`
  (Special Product) charges `max(1, ceil(price / 100))` from stock (1/10 of the
  earlier 90%-off prices), while fixed-5-coin offers (`2040031` Mythical Stone
  and hex `200001..200003` Gemstones) keep their prices untouched.
- Reference count: **123** rows.

#### `mythical_stone_shop` — Mythical Stone in Event Shop (02.07)

- Replaces event 278 offer `2330278` with item `2040031` (one Mythical Stone), price 5 event coins, daily limit 100. Offer `2331278` remains Balance Jade (20 units) with a daily limit of 20 purchases.
- Updates both copies in the embedded server catalog in place after price and limit patches. Native period maintenance and purchase-count checks remain in place. On the disposable emulator, the UI displayed 50 coins and 0/100, one purchase added item 2040031 and charged 50 coins, the 100th Stone and 20th Jade purchases succeeded, and both offers were blocked afterward. Moving the test save to the next daily period reset both counters to zero.
- Names are shortened in some language slots to fit the fixed-size native records; one Balance Jade label loses an internal space.
- **Known limitation ([KB-001](KNOWN_BUGS.md))**: purchases are charged, delivered, persisted, and usable in the same session, but the client inventory and costume enchant display reset to zero after a game restart. Server-side state is preserved; spend the stones in the session in which they are bought.

#### `hero_shop_offers` — Evan and Alex Shop Offers (02.09)

- Replaces event 278 costume offer `2250278` with one Evan gene (`120741`) for 5 event coins and Honor Shop Diamond offer `1103` with one Alex gene (`130181`) for 1 medal. Both use the native unlimited sentinel `255/255`.
- Changes Honor offer `1104` from 60 to 100 Diamonds while retaining its price and limit. Native catalog copies are verified and rewritten without resizing, including its NUL-terminated fragment. One localized Diamond label becomes `Diamond` to fit the new count.
- The fixed hero prices apply after the existing shop discount and limit patches. Static and integration checks do not establish runtime delivery or UI behavior; device validation remains pending.

#### `surprise_transcendence_package` — Surprise Transcendence Package 2 (02.10)

- Surprise Sale offer `75103` uses isolated package `103899` for 500 diamonds.
- The package delivers ten Ultimate Equipment Transcendence Tickets (`130006`) and ten Universal Transcendence Tickets (`130000`) through the normal package delivery flow.
- Six checked native catalog records preserve JSON slot lengths and other offers' original package `103114`. The target listing comes from the server catalog.

#### `gemstone_shop` — Event Shop Gemstones & Tab Order (02.12)

- Replaces the three "Take Care of Summer" pieces (`2236278`, `2237278`, `2238278`, including the NUL-split Copy 1 across `0x1DB2F1` and `0x2128DB`) in Event Shop Limited Edition (`tab_pos: 2`) with Red Gemstone (hex `"200001"` = `item.unity3d` `2097153`), Green Gemstone (`"200002"` = `2097154`), and Blue Gemstone (`"200003"` = `2097155`) (`item_category: 17`, `price_count: 5` coins, `limit_type: 1`, `limit_max: 100`).
- Reorders `display_order` `21..30` across both server catalog copies so costumes (`2248278, 2245278, 2246278, 2247278` -> `21..24`), Awakening Golem Fragments (`2213278..2215278` -> `25..27`), and Gemstones (`2236278..2238278` -> `28..30`) appear grouped.
- Reference count: **19** edits (`5` intact rows + `2` split segments + `12` changed `display_order` values).

#### `premium_shop_rebalance` — Premium Shop Package Rebalance & Lv.6 Gems x10 (02.13)

- Scales all four Lv.6 Gem sub-offers (`65236`, `65238`, `65240`, `65242` under Starter Special Packages `103147..103150`) from `item_count: 3` to `30` per 200-crystal pack, shortening sub-offer `shop_name` labels to compact English strings so the JSON records keep their exact length.
- Reorganizes the 160 active (`shop_open: "1"`) packages in `Available year-round` (`package_group_code: "185"`) thematically across all four live Premium Shop tabs: `Surprise Sale!` (`"112"`, `+25` Equipment Set packages -> `28`), `Limited-Time Package!` (`"111"`, `+46` Costume & Soul Gear packages -> `51`), `Starter Special Package` (`"215"`, `+26` Collab Hero & Omni Gene boxes -> `38`), and `Available year-round` (`"185"`, `63` Original FWT Hero boxes remaining).
- Reference count: **198** edits (`4` Lv.6 Gem sub-offers + `194` moved group entries).

#### 9. `event_gene_unlimited` — Hero Gene Pack Scaling (98x Event / 10x Honor+Ancient) & Unlimited 6105 Fix

- Sets all **34** hero-gene rows (`"item_category":18` with `limit_type=1`,
  `limit_max=100`, including the NUL-split `2256278` continuation at `0x4E9649`)
  to `"limit_type":1,"limit_max":232` in `.rodata` (within client `uint8`),
  keeping exact byte lengths.
- Scales Event Shop hero genes (`2239278..2261278`, 26 rows) from
  `item_count: 1` to **`98`** per purchase (matching Amorrar `6101`, `98 × 232 = 22,736`
  genes/day), Honor Shop hero genes (`1101, 1102, 1105`, 6 rows) from `1` to
  **`10`** per purchase, and Ancient Shop hero genes (`110000..110004`, 10 rows)
  from `1` to **`10`** per purchase (Guild Shop `3101/3105` already ship at `10`).
- Hooks `shop_buy_count_for_code` entry at `0x880904` via cave
  `0xB29980..0xB29AC8` (disjoint from `02.05` at `0x88091C`) so Event/Ancient/Honor
  hero-gene codes and Unknown Paradise unlimited offers (`6105` 4★ Rune box &
  `6103` Unknown Fruit) always report `0` purchased, preventing the `>= 255`
  single-purchase lock bug and self-healing existing saves.
- Reference count: **78** edits (`34` limit rows + `26` Event x98 + `6` Honor x10 + `10` Ancient x10 + `1` hook + `1` cave).

#### 10. `flask_3h` — Mana Stone Compactor 3h Recharge

- Sets the Mana Stone Compactor's three 7,200s sites (`0xA63904`, `0xA6390C`,
  `0xA6649C`) to 10,800s (3h); the Gold Cylinder stays at 21,600s (6h).
- **Always-active bypass removed:** the 2.5.x branch at `0xA655C8` jumped
  directly to the success path at `0xA655E4`, making laboratory tools usable at
  any time. The original `cmp w22, #2` is restored so the normal cooldown and
  use-count checks run again.
- **Energy Flask windows are no longer rewritten.** The historical 8-window
  `laboratorytimezone.unity3d` rewrite was removed in 2.5.6: the server's
  window guard only accepts 12-15h and 18-21h, so the extra client windows
  (15-18h and 21-24h) produced free-but-discarded collections and an infinite
  use bug. The original two windows are kept.

#### 10b. `energy_flask_x10` — Energy Flask x10 Stamina

- `laboratory_use_fields` (`0xA64D88`) grants the daily Energy Flask's free
  stamina after reading the current `stamina` from the state. Site `0xA65648`
  is `add x0, x19, #0x64` (`60920191`, +100); the option rewrites it to
  `add x0, x19, #0x3e8` (`60a20f91`, +1,000) before the native
  `set_top_level_value("stamina")` call.
- The grant stays inside the native window guard, so the flask is still limited
  to the 12-15h and 18-21h windows and the use count increments once per
  window.
- Reference count: **1** changed instruction.

#### 11. `gold_cylinder_fix` — Gold Flask 6h

- Sites:
  - `0xA63708`: `mov w8, #21600` (`528A8C08`);
  - `0xA6517C`: `mov w9, #21600` (`528A8C09`);
  - `0xA651E8`: `mov w8, #21600` (`528A8C08`);
  - `0xA653DC`: `mov w2, #21600` (`528A8C02`).
- Accepts both the original value and the legacy `#10800` (`528546xx`), restoring 21,600s.
- The legacy flask patch modified these four sites, which caused the Gold
  Cylinder to show 50% after collection.

#### 12. `event_coin_x10` — 10x Event Coin

- Hooks the common return path at `0x8D05C0` (`mov x0, x19`), jumping to cave `0xB333CC`:
  - `mov w8, #10`;
  - `mul x19, x19, x8`;
  - `mov x0, x19`;
  - branch back to `0x8D05C4`.
- Restores the legacy hook site at `0x8D05B8` (string-cleanup branch) to `b 0x8D05C0`
  (`02000014`).

#### 13. `guild_raid_score_fix` — Guild Raid 64-bit

- Start site `0x831CE4`: original `1f0000f100c09f9a` → branch to sentinel cave
  `0xB335C4` + NOP.
- Installer `0xAB00D8`: original `a1150094` → branch to client cave `0xB33424`.
- Client RVAs: normal `0x158C744`, practice `0x158CF94`.
- The client cave restores the true 64-bit value from `rank_list[0].rank_score`
  before calling `set_scoreLimit`.
- Reference count: **2**.

#### 14. `single_black_hammer` — 1 Black Hammer

- Site `0x8A7404`, function `EquipmentTranscendStateAccess::transcend`.
- Original: `sub x22, x8, #0xe` (`163900d1`) → `mov w22, #1` (`36008052`).
- Item `130006` cost for levels 15–19 is fixed to 1 instead of `level - 14`.

#### Equipment tier completion — `equipment_tier_upgrades`

- Item-based transcendence advances +10..+14 to +15, +15..+19 to +20 and +20..+25 to +26. One appropriate hammer is consumed; existing gold and eligibility checks still apply.
- The success mutation at `0xA188BC` branches to `0xB2A700`; the runtime client installer at `0xAB3394` uses `0xB2A800` for confirmation, stat preview, selection refresh and hammer-count checks. Original bytes and cave hashes are validated before mutation.
- The option also enables the existing single-black-hammer cost and high-tier success rules. They remain independently selectable.

#### Multi Extraction expansion — `multi_extraction_expanded` (03.32)

- The Multi Extraction popup (`일괄 추출`; `EquipmentMenuGUI::BlockSelect`,
  client function start `0x1CE9214` — the same function the retired
  `select_all_4_5` hook targeted) caps a batch at 25 items. Two `cmp` words
  enforce the cap: client RVA `0x1CE95F8` (`cmp w28, #0x19`, item-scan
  iteration bound) and `0x1CE9648` (`cmp w23, #0x18`, selection-count limit),
  linked by `b.eq` at `0x1CE9628`.
- The installer cave `0xB2A75C..0xB2A7CC` (112 B, the *Gap A* slice between
  the two `equipment_tier_upgrades` caves; the 52-byte tail `0xB2A7CC..0xB2A800`
  stays free) hooks the common-exit boot word `0xAB32EC` (`mov x0, x21` →
  `b 0xB2A75C`). The cave reads the cached client base from `0xBE3798`,
  rewrites both comparisons to `#0x63`/`#0x62` (99/98) via `patch_words`
  (`0xAB575C`), replays the boot word, and rejoins at `0xAB32F0`
  (`bl fclose`). The `patch_words` epilogue preserves `x19`-`x26`, so the
  common-exit counters and the `fclose` argument survive.
- The cap sentence (stringtable row 98388) is rewritten from "25" to "99"
  (byte-length identical) in both `stringtable.unity3d` (KR) and
  `stringtableenglish.unity3d` (EN); the EN table is patched independently
  of `english_localization`.
- The 4★/5★ grade rows and the Unique/Legendary quality rows are added by
  prefab surgery on `datapack.unity3d` (a plaintext UnityFS bundle whose
  `resources.assets` serialized file holds the popup prefab) at build time:
  - The Grade3 row subtree (GO 20309) is cloned into Grade4/Grade5 and the
    Epic row subtree (GO 20257) into Unique/Legendary. New pathIDs start at
    300000 (stock pathIDs end at 146144). Every component backlink
    (Transform↔GameObject, parent `m_Children`) and every row-MB /
    button-MB / label-MB PPtr is remapped to the clones; the row MBs carry
    no embedded row index, so the runtime identifies rows by their position
    in the controller arrays.
  - Labels are rewritten inline (label MB script 4980): Grade4/Grade5 read
    `유니크`/`레전더리` (their label components stay hidden behind the star
    sprites). The runtime writes four hardcoded stringtable ids into rows 0..3
    by array position and leaves every later row on its inline text (verified
    on device 2026-12-28: Korean inline labels leaked through on the English
    build before the fix). Because Select All now sits at the last array
    index it loses that override, so the surgery repurposes the fourth id
    (98389) to `Unique`/`유니크` in both stringtables for the Unique row, and
    rewrites the two Select All rows' inline labels to English `Select All`.
    The KR build therefore shows the English words on rows without an
    override (accepted compromise). The cloned Unique/Legendary label colours
    (RGBA float field at 0x74) are set to the game's own quality-tag colours
    `[FF8C42]`/`[FF87E2]` (stringtable rows 36945/38146). The inline-string
    rebuild preserves the trailing int and the whole field tail after it, so
    longer texts shift the tail instead of corrupting it. Grade4/Grade5 star
    containers gain +1/+2 cloned star sprites extending leftwards from the
    stock three-star arrangement.
  - The row layout is compressed in place: pitch 79.55 -> 47.0 (Grade2/Rare
    y=50.81, Grade3/Epic y=3.81; the new Grade4/Unique y=-43.19 and
    Grade5/Legendary y=-90.19), every row checkbox scales 0.8 -> 0.7, and
    CheckAll keeps its stock y=-153.80. The runtime never repositions rows —
    prefab positions are the layout.
  - The controller MB (pathID 119835) grows 260 B -> 308 B: the grade and
    quality arrays each extend from 4 to 6 entries with the two new PPtrs
    inserted **before** the CheckAll entry, so Select All ends up at the last
    array index (5). Device experiments (2026-12-28, controlled taps plus
    screenshot diffs) showed the runtime's row handler is position-keyed:
    pressing index 5 sets every row of the column (and Select All) to the new
    state, while pressing any other row toggles that row and, when the result
    is unchecked, also unchecks index 5. With Select All last, pressing it
    therefore toggles the whole column as expected; unchecking any individual
    row also unchecks Select All (documented in KNOWN_BUGS as KB-002). Visual
    row order is independent of array order (prefab transforms place the new
    rows between Epic and CheckAll). The quality count offset is dynamic
    (`0x8C + 4 + 12*grade_count`). Row bounds decode at runtime from the
    array length, so no code patch is needed for the row count.
  - The surgery is idempotent (a second pass over a 6/6 controller with all
    four row names present returns the bundle unchanged) and fails closed on
    unexpected layouts. The patch inspector verifies the controller counts
    and the four new row MB→GO names; a datapack without the surgery keeps
    the feature at "Original / Partial" even when the stringtables are
    patched.
- Wiring: `PatchOptions.multi_extraction_expanded`, CLI
  `--multi-extraction-expanded`, included in `--all`, GUI default on,
  `EXPECTED_PATCH_COUNTS["multi_extraction_expanded"] = 2`,
  `IDEMPOTENT_PATCHES`, `needs_resource_archive_patch`, expected datatables,
  the `inspect_native_so` + `_inspect_apk_resources` entries and the GUI
  catalog row `03.32`. The datapack is patched during APK repack and read by
  `inspect_apk` for the combined report.
- Tests: `tests/test_multi_extraction_expanded.py` (cave/hook atomicity,
  apply + inspector, stringtable fail-closed and idempotency, datapack
  controller layout and row labels, reference-APK stringtable round-trip and
  datapack surgery/inspection). Status: **Issue branch device-validated
  2026-12-28; this integrated 2.5.78 build inspector-validated, device
  validation pending.**
- Reference count: **2** (1 cave + 1 hook).
- The stock `BlockSelect` loop ignored `AddSelectEquipment` rejections and
  marked rejected rows selected; permanent fix 03.33 (below) wraps that call,
  stops at the first rejection, and clears the gauge/popup selection lists on
  Cancel/result close.

#### 14b. `alchemy_extract_reset` — Alchemy Extraction Selection Reset (03.33)

- Always-on built-in fix, registered in `core/permanent_features.py`.
  It is independent of the Multi Extraction option and runs in every build.
- **Root cause:** pressing Cancel/close during equipment extraction calls
  `EquipmentMenuGUI.OnDisassemblySelectCancel`, which clears the inventory grid
  checkboxes but does not touch the extraction popup's selected list or
  `EquipmentAlchemyExpectGUI.materialEquipList` (the gauge's own
  `OnDisAssemblySelectCancel` helper exists but is never called by stock
  code). The next item selection therefore evaluates the old batch's points
  again and can immediately exceed the five-reward guard, showing the
  "Alchemy gauge is full" notice for every slot item until the extraction
  screen is fully reopened. The 03.32 expansion (4★/5★ filters and cap 99)
  makes filling the expect gauge before Cancel easy.
- **Client hooks (installed at boot via `patch_words` `0xAB575C`):**
  1. `0x1CE7A90` (`EquipmentMenuGUI.OnDisassemblySelectCancel` entry, four
     stock prologue words `f81e0ff3 a9017bfd 910043fd aa0003f3`): the payload
     first calls `EquipmentDisassemblyGUI.ClearUpdate` on the menu's
     `_uiDisAssemblyPopup` (`+0x58`), then resolves
     `EquipmentAlchemyExpectGUI` (WindowType 88) through
     `GUIManager.get_instance`/`GetWindow` and calls
     `OnDisAssemblySelectCancel` (client RVA `0x1FF8B40`) to clear the
     gauge material list and refresh the gauge. It then replays the four
     prologue instructions and resumes at `0x1CE7AA0`.
  2. `0x1CE95D4` (four words of `BlockSelect`:
     `93407e94 aa1403e1 aa1f03e2 94034615`): replaces the
     `AddSelectEquipment` call. On success it replays the call and resumes at
     `0x1CE95E4`; on rejection it skips `AddSelectItem`, calls
     `InventoryEquipGUI.UpdateForce(False)` for the accepted items and returns
     to `BlockSelect`'s epilogue `0x1CE9798` (no automatic extraction while
     the full-gauge notice is open). Stock ignored the return value, selected
     rejected rows in the grid, kept scanning, and auto-extracted accepted
     items.
- **Cave/chaining:** `0xB31D20..0xB31F4C` (556 B, the free tail of
  `parseSubobjectExpr` after Lucas Rebalance's 296-byte reservation) holds the
  installer and both payloads; `convert_hex_guard`'s always-on cave at
  `0xB2B098` now branches at `0xB2B104` (`mov w3,w20` -> `b 0xB31D20`)
  instead of returning immediately. The installer patches both client sites,
  restores live registers and replays `mov w3,w20; ret`. Stock bytes of the
  556-byte cave are SHA-256 validated; the fix is idempotent.
- **Wiring/tests:** `EXPECTED_PATCH_COUNTS["alchemy_extract_reset"] = 1`,
  `IDEMPOTENT_PATCHES`, cave-layout reservation, `inspect_native_so` report
  and `tests/test_alchemy_extract_reset.py` (application/idempotence,
  corruption guard, inspector, and Unicorn simulations of the installer,
  cancel payload, and both BlockSelect outcomes). Status: **inspector- and
  emulator-validated; device validation pending.**

#### 15. `single_gem_fang` — 1 Dragon Fang Opens All 3 Gem Slots

- Site `0x7F5148`, `REQ_EQUIPMENT_SET_HOLE` path: `csinc x24, x9, xzr, ne` (`38159f9a`) → `mov x24, #1` (`380080d2`).
- Item `2060051`; opening any locked gem slot consumes 1 Dragon Fang.
- All-holes cave `0xB2AD10` (hooked at `0x8ADE80` inside `GemStateAccess::mutate_equipment_hole`): calls `update_equipment_hole_json` (`0xA19EF0`) for `hole_pos` `1`, `2`, and `3`, preserving any already-open hole's `gem_code_attr`.

#### 16. `select_all_4_5` — Select All 4★/5★

- Installer `0xAB0118` (second `patch_words` call in
  `patch_offline_convenience_flow`):
  - original `bl 0xAB575C` (`91150094`) → branch to cave `0xB33634`.
- The cave now performs three operations:
  1. the original `patch_words` call;
  2. a 16-byte client hook at `0x1CE93F8`
     (`EquipmentMenuGUI::BlockSelect`, start `0x1CE9214`, offset `0x1E4`);
  3. a second `patch_words` call at `0x1CE9420` that replaces the quality
     load with `mov w11, #3`, routing quality-4/5 items into the Epic bucket.
- Grade logic: if `gradeChecked[3]` (Select All) is set and equipment grade is
  4 or 5, rewrites the grade to 3 and the bucket index to 3; when Select All is
  unchecked, original filtering is preserved.
- The 108-byte grade stub moved to the free cave tail at `0xB337B4` so the
  installer can hold the second patch call.
- Validated by SHA-256 of the cave slot and installer site; disjoint from the
  Guild Raid cave (`0xB33610`).
- **Runtime validated (2026-11-08):** Multi Extraction removed four 5★ items
  (`02045535`, `01035426`, `02065423`, `03095428`), all with quality 4/5. The
  run stopped at four because the Alchemy gauge filled.

#### 17. `limit_break_gold_half` — 50% Limit Break Gold

- Table `kFwtCreatureLimitBreakCosts` at `0x756CF0`, 45 rows × 24 bytes.
- Halves only the `gold_cost` field at `+20`.
- Material codes `210001`/`210002` and counts remain untouched.
- Validated via original/patched table SHA-256.
- Reference count: **45**.

#### 18. `coocoo_exp_x2` — Coocoo EXP x2

- Site `0x7FCF30`, `SUMEXP_CREATURE` handler.
- Original: `cset w8, eq` (`e8179f1a`) → `mov w8, #1` (`28008052`).
- Keeps the 2x EXP multiplier active for any EXP material.

#### 19. `stamina_cost_half` — 50% Dungeon Stamina (default in `--all`)

- Site `0x8D744C`, `BattleSecondStartStateAccess::charge`:
  - original `sub x0, x27, x28` (`60031ccb`) →
    `sub x0, x27, x28, lsr #1` (`60075ccb`).
- **Current default:** `--all` enables this mode (server-side half debit). Client
  UI/validation still uses the full table cost, so the client may require full
  stamina to enter and display the full number. Use `--stamina-cost-half`
  explicitly outside `--all`; never combine with `--stamina-cashback`.

#### 20. `stamina_potion_1000` — Stamina Potion 1000

- Function `StaminaItemStateAccess::use_potion` (`0x8EBE80`), normal branch:
  - `int_field("max_stamina", default 1)` → `x21`;
  - `int_field("stamina", default 0)` → `x23`;
  - `add x0, x23, x21` at `0x8EC258` → `to_string` → `set_top_level_value("stamina")`.
- Patch at `0x8EC1E8`:
  - original `csinc x21, x0, xzr, gt` (`15c49f9a`);
  - replacement `mov x21, #1000` (`157d80d2`).
- Effect: normal stamina potions add 1,000 points instead of `max_stamina`.
- Reference count: **1**; unit and inspector tests implemented.
- **Runtime validated on 2026-11-07:** using a normal stamina potion granted
  1,000 stamina in-game on the MuMu `.120` instance.

#### 21. `lan_redirect` — LAN Redirect

- Shim at `0xAB6858` (max `0xAB7650 - 0xAB6858 = 0xDF8` bytes), magic `FLAN`.
- Sites:
  - `0xAAD9F8` boundary hook;
  - `0xAA6D70` loopback connect stub;
  - `0xAB5D48` server ready check;
  - `0xAAE450` socket reaper → `ret`;
  - `0xAADE84`, `0xAADFA0` attendance/shop materializers → `mov w0, #1`;
  - server spawn `BL`s → `NOP`.
- DEX: `0x006148` (4 bytes) and `0x005D7C` (6 bytes) zeroed to skip local save
  backup dialogs; DEX checksums recomputed.

#### 22. `stamina_cashback` — 50% Cashback (removed in 2.5.35; historical)

- **Status:** removed in 2.5.35 (companion script deleted; `PatchOptions.stamina_cashback` remains an internal blocked stub for backwards compatibility). `--all` uses `stamina_cost_half` (server-side half debit). The client still required full stamina to enter, and the host companion attempted to refund half the cost after the battle finished.
- **Former companion** (removed in 2.5.35):
  - polled `pending_battles` from the save via ADB;
  - tracked `cost`, `stamina_charged`, and baseline stamina;
  - detected `rewarded=True` or battle removal and sent
    `UPDATE_STAMINA_TIME` (`stamina = current + cost//2`) to the local server via
    `adb forward tcp:18010 tcp:8010`;
  - verified whether the server persisted the new stamina; if not, marked
    `refund_failed` instead of reporting a false success.
- **Live test on 2026-11-07:** battle `6820155` (Foose-11, cost 4) completed on
  the test emulator. The companion detected `charged at stamina=539` and sent a
  refund of 2, but the embedded server replied `left_stamina=539` and both the
  save and API remained at 539. The false-refund log is archived in
  `backups/cashback.false-refund.log`.
- **Root cause:** the stock `libfwt_local_server.so` treats `UPDATE_STAMINA_TIME`
  as **read-only**: `fwt::handle_update_stamina_time` only formats the response
  using current `stamina`, `max_stamina`, and `left_seconds` without writing the
  incoming `stamina` field. (A separate research reimplementation of the server has a
  writable `stamina` handler, but that is not the binary embedded in the APK.)
- **Without modifying the client:** the companion uses stdlib and talks to the
  local server without touching `libil2cpp.so`. Persisting a post-battle refund
  would require a server-side binary patch (e.g., in the battle result handler).
- **Current default:** `stamina_cost_half` is used by `--all`; never combine both
  flags.

#### 23. `campaign_shop_discount` — 90% Campaign Shop Discount

- Applies a 90% discount (`ceil(price * 0.1)`, minimum 1) across all campaign shops:
  - Battle of Honor Shop (`shop_content: 1`, 16 items)
  - Guild Raid Shop (`shop_content: 3`, 14 items)
  - Ancient Coins Shop (`shop_content: 5`, 23 items)
  - Unknown Paradise Shop (`shop_content: 6`, 16 items)
  - Friend Shop (`friend_point` rows, 25 items)
- The server patch also discounts nine valid `shop_kind: 6` rows using
  `price_coin`. The `6A102` item is assembled from multiple string fragments;
  its first fragment ends in `price_coin:20`, while the running server reports
  20,000. The patch changes that two-character fragment to ` 2` so the assembled
  number becomes 2,000. This gives 104 matched fields/fragments. A temporary
  server-library test on the emulator confirmed `GET_SHOP_LIST` reports 1,500,
  1,750 and 2,000 for `69974`, `6A101` and `6A102`; the original library was
  restored and hash verified afterward. Actual debit remains untested.
- The Ancient Coins rows use `price_code` (`200001`/`200002`/`200003`) plus
  `price_count`; the server purchase handler reads the patched `price_count`,
  so the actual debit is discounted as well as the list price. Verified with
  `SHOP_BUY_CONTENTS` `5209`: 900,000 -> 90,000 gold.
- Exact byte length preservation with whitespace padding ensures binary stability and idempotency.
- The width-preserving leading space is the idempotence marker: a second pass
  leaves the already-discounted table untouched.

#### 24. `mode_drops_x10` — 10x Mode Drops (6 Game Modes)

- Multiplies drops and rewards by 10x across 6 distinct offline game modes:
  1. **Unknown Paradise**: Final cycle-end rank and grade rewards (reward types
     1, 2, and 3 in `kWorldBossCycleRewardRows` at `0x75EB90`, 22 rows, plus
     the matching rows in all 7 `worldbossreward*.unity3d` client datatables)
     are multiplied by 10x. Daily settlement mana stones (`28,800`) and
     Day 5/6/7 boxes remain 1x; instead, the daily Kraken Scale cave
     (`0x8E69F4` -> `0xB2AB00`) grants a fixed **500 Kraken Scales per fight**
     (`500 + 500 = 1000/day`) directly to inventory and writes
     FirstClearRewardPayload.reward_item` so Days 1-4 and 2nd attacks show the
     reward instead of a blank box. The event `10002` row at `0x75F6C0` is kept
     as stock `row_type == 2` so `WORLDBOSS_RESULT_EVENT` opens the Mobile Repair
     Shop (`Instant Repair`).
  2. **Battle of Honor**: the embedded result handler now grants and displays
     **60** Honor Coins per PvP win (`0x83FCF0`, `mov w27,#6` -> `#60`).
     The `honorreward.unity3d` preview asset is patched too.
     - **Rank points fixed at 100**: the return of `pvp_score_delta` at `0x95563C`
       branches to cave `0xB33838`, which sets the score delta to 100 when
       the win flag is set. Losses are unchanged.
  3. **Dimension Breakthrough**: match-win gold/item roll multiplier trampoline
     cave at `0x94B528` -> `0xB33408`; the gene chance gate at `0x83C1E4` is
     bypassed and the rolled gene count at `0x83C25C` is multiplied by 10 via
     the `0xB337A4` cave.
  4. **Pit of Nephthys**: All 126 stages (prefixes `0x70`, `0x71`) base gold
     reward multiplied by 10x in the dungeon reward table. Item/mana/gene
     drops are multiplied by the extended campaign item trampoline
     (`0xA2D0D4`/`0xA2D6C4` -> `0xB33734`), which recognizes prefixes
     `0x10-0x12`, `0x70-0x71` and `0x80-0x81`. The item trampoline belongs to
     `campaign_gold`, so `--all` (which enables both) is required for the
     Nephthys item multiplier.
  5. **Sky Library**: All 156 riddle rows in `kFwtRiddleRewardRows` reward quantity (column 5) multiplied by 10x.
  6. **Lost Island**: All 82 stages (prefixes `0x80`, `0x81`) base gold reward
     multiplied by 10x; item drops use the same extended item trampoline.
- Total modifications: **392** sites and table entries (22 final rank/grade
  World Boss rows, fixed daily Kraken Scale hook, gold
  table/riddle/dimension/honor/gene/rank-point hook; event `10002` at `0x75F6C0`
  stays stock `row_type == 2`); the Nephthys/Lost Island item trampoline is
  installed by `campaign_gold`.

#### 25. `battle_arena_fix` - Battle Arena Team Configuration Save Fix

- Fixes the bug where configuring Battle Arena/PvP teams (4 groups of 2
  players each) failed to save.
- Week-state and empty-slot sites:
  - `0x95C698`: Week state check bypass (`tbz w0, #0` -> `mov w0, #1; nop`)
  - `0x95C750`: Week state branch bypass (`b.ne` -> `nop`)
  - `0x95CAB0`: Arena week transition verification bypass (`tbz w0, #0` -> `mov w0, #1; nop`)
  - `0x8B5288`: Empty slot validation handling (`cbz x21` -> `mov x21, xzr; nop`)
- The client sends the four teams as eight member IDs, while the offline
  server stores four team leaders. Two compaction caves handle this:
  - `REQ_REGISTER_PVP` hook `0x83A384` -> cave `0xAC81B0`: if the vector has
    eight values, copy indices 0/2/4/6 to 0/1/2/3 and set the length to four;
    then resume the native 32-byte check at `0x83A398` (or fail at `0x83AF54`).
  - `SET_DEFENSE_TEAM_PVP` hook `0x83A21C` -> cave `0xAC8200`: same compaction
    for the defense vector at `[sp+0x18a0]`, resuming at `0x83A224`.
- Total modifications: **8 sites** (3 week-state + 1 empty slot + 2 PvP
  compaction hooks + 2 caves).

#### 25b. `battle_arena_save_fix` — Battle Arena Team Save (client hook)

- **Cause**: `ArenaAttackTeamListGUIInInventory.Init` (client RVA `0x1AA6F50`)
  stores its team manager at `+0x60` only when the IL2CPP type-hierarchy check
  passes; a mismatch stores NULL (`csel x8, x20, xzr, eq` at RVA `0x1AA6FCC`).
  `OnOKButtonPressed` (`0x1AA83C4`) then calls `CheckValidityOfModifiedAttackTeam`
  (`0x1AA81F8`), whose NULL load throws a `NullReferenceException` swallowed by
  Unity, so the Save button silently does nothing.
- **Post-covault hook**: instead of patching client memory during early startup
  (before AppSealing finalizes permissions), `0xAB337C` (epilogue of the
  covault permission-finalization function, original `add sp, sp, #0xc50`)
  branches to cave `0xB33634`.
- The cave reads the cached `libil2cpp.so` base from server global `0xBE3798`
  and calls `patch_words` to rewrite client RVA `0x01AA6FCC` from `88029f9a`
  (`csel x8, x20, xzr, eq`) to `e80314aa` (`mov x8, x20`).
- **Mutual exclusion**: `0xB33634` occupies the shared `0xF0`-byte client cave
  slot (`0xB33634..0xB33724`) alongside the `guild_raid_mercenary` client tail,
  so `battle_arena_save_fix` is mutually exclusive with `select_all_4_5`
  (which overwrites the full `0xF0` slot).
- **Idempotence & reference count**: accepts original or patched hook/cave;
  returns **1** when either cave or hook changes, 0 when already applied.

#### 26. `guild_raid_mercenary` — Guild Raid Self-Mercenary Selection

- In offline play, guild friends are unavailable. The first anti-self-hire check
  in `guild_battle_hired_projection` (`0x930100`, `b.eq 0x9302c4`, `200e0054`) is
  redirected to the self-projection cave (`0xB34860`, **1,144 bytes** carved inside
  `itanium_demangle::AbstractManglingParser::parseUnnamedTypeName`), returning to epilogue `0x9302BC` (sets
  valid flag) or falling through to `0x930104` when non-self.
- **Weekday mercenary projection**: reads `<weekday>_crs_idx` from
  `guild_hired_soldier_info` (weekday resolved from `server_now_epoch`) and filters the player's `creatures`, `costumes`,
  `equipments`, `runes`, and `soulgears` by `crs_idx` to populate all 7
  `GuildBattleHiredProjection` slots. Missing costumes retain JSON `null`; a
  missing or invalid configured hero resumes the stock path for the selected
  guild member. Socketed gem bonuses remain under investigation.
- **Client filter removal**: post-covault hook `0xAB3380` jumps to a **68-byte**
  client cave at `0xB336D8` (tail of the shared `0xF0`-byte `0xB33634` slot),
  patching client RVA `0x1EE5220` so the player appears in the selectable Guild
  Raid mercenary list.
- Because the 68-byte client cave occupies the tail of `0xB33634`,
  `guild_raid_mercenary` remains mutually exclusive with `select_all_4_5`.
- Reference count: **4** changed items (2 caves + 2 hooks).

#### 27. `event_limits_daily` — Daily Event Shop Limits

- Every shop row with `"limit_type":3` (the client's "Lifely" period, which
  never resets) is changed to `"limit_type":1` (daily). **Every**
  `"limit_type":4` row (event/Honor period) is converted too, so every
  event-purchase restriction resets after 24 hours.
- `limit_max` is preserved, so gem-upgrade materials that were limited to 3
  per event become 3 per day and are purchasable again after the daily reset.
- Replacement is byte-length preserving (`"limit_type":3` -> `"limit_type":1`;
  the type-4 replacement changes only the final digit).
- Reference count: **1,423** occurrences (1,224 `limit_type=3` rows plus 199
  `limit_type=4` rows).
- The lifetime `shop_buy_counts` counter is hooked at `0x88091C` for event-shop
  codes (`699xx`/`703xx`): the lookup returns 0, so a row bought before the
  period change is not stuck at "limit reached". Other shops keep their
  original counters.
- Includes Event Shop limited-edition items and event-limited campaign-shop
  rows. Monthly (`limit_type=2`) rows outside the Event Shop are untouched.

#### 28. `no_equip_drops` — Remove Equipment Drops

- The 35-int stage row stores `_rewardEquipChance` at index 10 and
  `_rewardEquipTable` at index 11.
- For every one of the **421** stages with a positive equipment chance, the
  equipment chance is set to `0`. The **10 Equipment Maze** rows (stage table
  rows 786-795 = `dungeonreward` rows of *Equipment Maze 1-10*, region 1809,
  `_rewardEquipChance` 150 each) are exempt: that dungeon exists to drop gear, so
  it keeps its 150 equipment weight and its 750 item weight.
- Its weight is distributed proportionally (largest-remainder integer
  apportionment) across the other eligible categories in the same row:
  gold (4), item (26, requires table 28 > 0), monster (14, requires table 16),
  manastone (7), gene (22, requires id 23 >= 0) and energy (31, requires
  value 32 >= 0). Per-row total drop weight is preserved.
- This changes the server's weighted drop pool, not the client stage preview.

#### 29. `recycle_hammer_rewards` - Recycling Gives Transcendence Tickets (experimental)

- Not enabled by `--all` (2.5.9); mutually exclusive with `recycle_six_star`.
- The 2.5.8 fix makes the completion trampoline return through `0x89D154` so
  the granted ticket is published in the response; it still needs runtime
  validation.

- The native alchemy path picks an equipment reward from
  `kFwtEquipRewardRows` at `0x639760`. The pick is not reliable in the offline
  server, so the replacement does not depend on the reward tables.
- **Grade capture** at `0x89CCD0` -> cave `0xAC8240`: loads the real 1..5
  equipment grade (`ldr w28, [x0, #0x38]`) and saves it to `[0xBE2F14]` before
  the handler overwrites `x28` with the reward-string length.
- **Reward pick wrapper** at `0x9A3240` -> cave `0xAC8290`: when the shared
  `pick_valid_battle_equip_reward` failure path is reached from the disassemble
  caller (`0x89D084`), it writes a valid dummy row at `x28` and returns
  success; other callers still receive the original failure.
- **Selector trampoline** at `0x89CEF8` -> cave `0xB33820`: saves the native
  table selector (`w21`: `0x65` normal, `0x6A` final) to `[0xBE2CBC]`, executes
  the original `add w22, w21, w28`, and resumes at `0x89CEFC`.
- **Completion trampoline** at `0x89D150` -> cave `0xB333A0`: builds `13000X`,
  where `X` is the captured grade (1-5) for normal completions or `6` when the
  selector is `0x6A`. It calls `grant_item_json` with the **native ItemInfo
  slot** (`sp+0x1e0`) and returns to `0x89D154`, so the native response append
  (`state+0x100`) publishes the ticket to the client. Only the
  `grant_equipment_json` call is replaced; 2.5.8 fixed the previous jump to
  `0x89D238`, which skipped the append and kept the ticket out of the response.
- Normal bar completion awards **130001-130005** (class I-V equipment
  transcendence tickets); the final/full-bar step awards **130006** (Ultimate
  Transcendence Ticket, the black +16..+20 hammer).
- The previous 102..111 reward-table fill was removed because the runtime
  alchemy groups are `101 + reward-string length` (observed 129, 131, 143) in
  the `{_weightNo, _weightValue, _equipCode}` table; filling 102..111 corrupted
  unrelated rewards and caused the Select All error.
- Reference count: **5 caves + 4 hooks = 9** changed sites.

#### 29b. `recycle_six_star` - Recycling Grants 6★ Equipment (default)

- The native completion pick (`pick_valid_battle_equip_reward`, `0x9A2FB8`)
  selects a row from `kFwtEquipRewardRows` using the runtime selector
  `w21 + w28` = `0x65 + grade` (102-106, normal) or `0x6A + grade`
  (107-111, final). The table lives in `.rodata` at `0x639760` (vaddr == file
  offset) and has 13,011 rows of `{_weightNo, _weightValue, _equipCode}`
  (12 bytes each); the ten alchemy groups hold **873** rows.
- The option rewrites only `_equipCode` (row offset `+8`) to **16864643**
  (`Absolute Gavel of Defense`, grade 5, `_secretegrade` 3 — the 6★ tier) for
  every row in groups 102-111, in both the server table and the client assets
  `equipreward.unity3d` / `equiprewardjapan.unity3d`.
- Because the native grant still runs, the equipment grant, the response
  append and the alchemy point accounting are unchanged.
- Reference count: **873** rows. Idempotent (already-patched rows are skipped).
- **Equal set chances (2.5.25).** The vanilla `_weightValue` column gave four
  sets up to ~31x the weight of the rest. Both `_weightValue` (+4) and
  `_equipCode` (+8) are now rewritten in the server table and in
  `equipreward.unity3d`: each group's original total weight is split equally
  across the sets of its slot (difference ≤ 1 unit), and each set's total is
  spread evenly over the rows assigned to it. The group row order and the
  total weight are preserved, so a second pass is a no-op.
- **Slot-matched 6★ pools (2.5.14).** The obtainable 6★ sets come from the
  `equipselectlist` **list 10009** (the 6★ set selection ticket granted by the
  summon mileage): **66 sets / 198 pieces**. Hero-exclusive sets
  (`setitemtable` `_setPreconditionid == 101`, e.g. "Deimos only") are excluded;
  class-restricted sets (62-69) remain. Each list piece is mapped to its
  quality-5 counterpart (golden six-star display) and split by `_equipGrade`
  (slot): 36/45/39/42/36 pieces for slots 1..5. Group `0x65+N` / `0x6A+N`
  receives the slot-N pool, so the bar of slot N always rolls a six-star piece
  of that slot (weapon/shield/accessory random).
- A slot-matched variant (cave `0x89D088` + pool `0xB333C4`) was prototyped in
  2.5.10, but the alchemy reward is resolved by the **client** when it opens the
  capsule (`reward_capsule` + the client `equipreward` table), so the
  server-side cave does not influence it.

#### 30. `upgrade_no_fail_above_20` — No Upgrade Failure Above +20

- Server table `0x6BAE64`, six int32 values for the infinite-transcend path:
  `100, 90, 80, 70, 60, 50` for current levels 20..25.
- Every entry becomes `100`; the failure branch and the insurance-card
  regression path are never reached. Reference count: **5** changed entries
  (level 20 was already 100%).

#### 31. `limit_break_cost_half` — 50% Limit Break Cost (Gold + Fruit)

- `kFwtCreatureLimitBreakCosts` at `0x756CF0`, 45 rows × 24 bytes:
  level, next level, item category, item code, item count, gold cost.
- Both the material count (`+16`) and gold cost (`+20`) are divided by two.
  Covers Unknown Fruit (`0x210001`) and Balance Jade (`0x210002`) rows.
- Mutually exclusive with the legacy `limit_break_gold_half` option.
- Reference count: **45** rows.

#### 32. `devil_boost_x10` — 10x Devil's Soul EXP Boost

- The EXP-synthesis handler detects a Devil's Soul ingredient and multiplies
  the summed ingredient EXP by the float at `0x6C49D8` (native value `2.0`).
- The option changes that float to `20.0`, so the Devil's Soul boost itself is
  ten times stronger (2x -> 20x).
- Reference count: **1** float.
- Mutually independent from `mode_drops_x10`.

#### 33. `sacred_lands_restore` — Restore Sacred Lands Set

- Set group `4028` ("Sacred Lands", support-only, slot IV) shipped with
  `_itemGrade: 1` in every localized `SetItemTable` bundle even though all of
  its `EquipTable` pieces are `_equipGrade: 4`. Grade-based filters therefore
  hid it from the grade-4 rotation and the set selection ticket UI.
- The asset pass rewrites both 4028 rows to `_itemGrade: 4` in
  `setitemtable.unity3d`, `setitemtablechinese.unity3d`,
  `setitemtableenglish.unity3d` and `setitemtablejapanese.unity3d` (the other
  locales fall back to the base table and contain no 4028 rows).
- `equipselectlist.unity3d` gains `(10003, 16424)` and `(10006, 16424)` for the
  ★6 Event/Set selection tickets.  Sacred Lands' pieces are `_secretegrade` 3
  (★6), so the earlier ★4 placement put a 6★ set inside the ★4 ticket window;
  the ★4 rows (`10001`/`10004`) are removed on every build, including tables
  written by the earlier patch.
- The bootstrap independently verifies `equipselectlist.unity3d` against the
  hardcoded DEX hash `A6AE3829…`; the build recomputes it and replaces the
  constant in `FwtResourceBootstrapActivity.smali` (17 contract edits instead
  of 16).
- Runtime validation: the installed device datatables report grade `[4, 4]`
  and both ticket rows, and the resource bootstrap accepts the patched bundle.
- Rotation already contains the pair `(4028, 4101)` in
  `fwt_six_star_rotation_pairs`; no rotation table change is needed.
- **Code fix (`2.5.75` re-cut)**: the first version wrote the decimal group id
  (`4028`) into `_equipCode` instead of the BCD-hex code the ticket lists use
  (`int("4028", 16)` = **16424**). `_decode_select_code(4028)` cannot parse
  `"fbc"` and returns `-1`, so the client showed a blank, scrollable row at the
  end of both ★4 lists (the ★5/★6 lists were unaffected because only `10001`
  and `10004` carry the row). `_restore_sacred_lands_select_rows` now writes
  `SACRED_LANDS_SELECT_CODE`, migrates a row left by the earlier build in place
  instead of duplicating it, and re-normalises the two lists into descending
  slot blocks (`_normalize_list_blocks`) when `load_set_slot_map` succeeds; the
  inspector checks the same code.

#### 34. `coocoo_level_x2` — Coocoo Garden / Pit of Nephthys Level x2

- The 30 coocoo reward stages live in the contiguous stage table at `0x735488`
  (rows `700010`–`700100`, `701010`–`701100` and `702010`–`702100`, 140 bytes
  each). The exp-creature level is stored as two int32 at row offsets
  `+68`/`+72`.
- The 702xxx tier is the Pit of Nephthys tier. It uses monster `00230841`
  instead of `00210841`/`00220841` but the same level ladder. Leaving it
  untouched made the post-reset reward fall back to level 220, because the
  reset path uses the 702 row rather than the 700/701 rows.
- The option doubles those two fields for every row (2→4, 4→8, …, 220→440).
  The final stage of every tier therefore drops four level-440 coocoos instead
  of four level-220 coocoos, compensating for the fixed four-creature reward
  that the 10x item multiplier cannot touch.
- Expected rows: **30**. The patch is idempotent: a second pass leaves already
  doubled rows untouched.
- Runtime validation (2.5.0): Rock Coocoo's Garden 10 result screen shows four
  level-440 coocoos, and the save contains four `00210841` monsters at level
  440 (`mon_idx` 1370–1373). 2.5.5 extends the same doubling to the 702 tier,
  which is the table used after the Pit of Nephthys reset.

#### 35. `ship_parts_90_off` — 90% Off Battleship Parts

- `worldboss_ship_part_gold_cost` (`0x977FB8`) indexes three int64 arrays in
  `.rodata`: common costs at `0x75F790` (30 values), part-5 costs at
  `0x75F880` (10 values), and part-7 costs at `0x75F950` (4 values, last is
  padding). The level cap table is at `0x75F768`.
- The option applies `ceil(cost * 0.1)` to all **41** non-zero values. The
  server charges the discounted gold in `WORLDBOSS_SHIP_PART_LEVELUP`; the
  client does not embed a copy of these costs. The patch is idempotent and
  reports 41 changes on the reference build.
- Runtime validation (2.5.5): upgrading part 1 from level 1 to 2 charges 500
  gold (original first-step cost 5,000), while the padding entries stay zero.
- Renamed from `ship_parts_half` (when it originally halved costs in 2.5.4);
  `--ship-parts-half` and `apply_ship_parts_half` are kept as compatibility aliases.

#### 06.10. `worldboss_full_ship_repair` — Unknown Paradise Full Ship Repair

- Timed repair sets the post-tick HP to the calculated maximum at `0x976048`, after the stock first repair interval.
- Instant Repair uses a full-bar repair amount at `0x849D60`. The stock HP setter clamps the sum to maximum HP.
- Revive uses 100% of maximum HP at `0x97704C`. The inspector requires all three native replacements.
- Battle damage settlement, repair eligibility, and payment retain their stock behavior.

#### 36. `crystal_skill_90_off` — 90% Off Core Crystal Upgrades

- `WORLDBOSS_SHIP_SKILL_LEVELUP` charges hard-coded 50 Kraken Scales
  (`280001`) per crystal skill level. Site `0x84A2C0` (`mov w2, #0x32`,
  `42068052`) becomes `mov w2, #5` (`a2008052`).
- The client `files/Resources/datatable/crystalskillcost.unity3d` table has 29
  rows × 3 costs (`_crsCost1/2/3`), all 50. The build rewrites all 87 fields to
  5 so the Core Processing Plant UI displays the discounted price and the
  client pre-check matches the server charge. The resource contract is
  recomputed and written into the bootstrap DEX in the same build.
- Runtime validation (2.5.0): upgrading skill 1 from level 1 to 2 deducted 5
  Kraken Scales (`280001` count 590 → 585) and returned `skill_level_01: 2`.

#### 37. `gem_mining_x10` - Gems x10 (Mining)

- `GemMiningStateAccess::mine` (`0x8AAC80`) calls `change_gem_count_json` with a
  hard-coded count of 1 at `0x8AB110` (`mov w2, #1`).
- The site branches to cave `0xB33830`, which executes `mov w2, #10` and
  returns to `0x8AB114`.
- Every gem-mining roll, including the 20-crystal paid roll, awards 10 gems of
  the same rolled type.
- Reference count: **1** hook.

#### 38. `gem_mining_types` - Gem Type Restriction

- `GemMiningStateAccess::mine` selects a random entry from the nine level-1
  gem codes (`16781` .. `96781`, attributes 1..9) at `0xBA8478`.
- Hook `0x8AB08C` -> cave `0xAC8260`: replaces the random index with
  `allowed[random % 5]`, where `allowed = [1, 5, 6, 7, 8]` (zero-based). This
  restricts the roll to attributes **2 (MP), 6 (Counter Rate), 7 (Counter
  Damage), 8 (Dodge) and 9 (Hit Rate)**.
- HP/ATK/DEF/CRIT (attributes 1/3/4/5) are excluded because they are already
  sold as level-6 gems in the Special Beginner Package.
- Reference count: **1 hook + 1 cave = 2** changed sites.

#### 39. `gem_upgrade_gold_half` - 50% Off Gem Upgrade Gold

- `GemStateAccess::graft` (`0x8AC944`) receives the client-calculated
  `fee_gold` and subtracts it from the lord's gold at `0x8ACA6C`
  (`sub x0, x22, x26`).
- The option replaces that instruction with
  `sub x0, x22, x26, lsr #1` (`c0 06 5a cb`), so the actual debit is half of
  the requested fee. The duplicate/consumable gem cost is not touched.
- The client still displays the original fee before the request, but the
  response `info_lord.gold` and the server state reflect the halved charge.
- Reference count: **1** instruction site. The patch is idempotent because it
  accepts either the original or the replacement encoding.

#### 39b. `gem_level6` - Gems Level 6

- The lobby gem table at `0xBA8478` holds nine 16-byte entries whose pointers
  resolve (through `R_AARCH64_RELATIVE` relocations) to the level-1 gem code
  strings `"16781"` .. `"96781"` (attributes 1..9). The gem **level is the last
  digit** of the code, so the patch rewrites that digit from `1` to `6`, turning
  the codes into `"16786"` .. `"96786"` (same attribute, level 6).
- Nine single-byte `.rodata` edits at `0x21BD6F`, `0x4D4F78`, `0x499897`,
  `0x5FE5E8`, `0x3B2D83`, `0x2A3B7E`, `0x41516C`, `0x546E6C`, `0x505EC3`
  (offset +4 of each string). Both the mined gems and the 20-crystal paid roll
  read this table, so every gem obtained or bought in the lobby gem screen is
  level 6 while the attribute stays the same.
- Verification: **9** changed bytes on the first pass, 0 on the second.

#### 40. `guild_raid_reward_x10` — Guild Raid Rank Rewards x10

- The weekly settlement mails the daily and weekly guild-raid rank rewards from
  two 8-entry tables in `.rodata` (vaddr == file offset for this region):
  - daily: `0x758260`, 8 entries;
  - weekly: `0x7583A0`, 8 entries.
- Each entry is `0x28` bytes: reward id at `+0x00` and three int32 amounts at
  `+0x18` (item `150001`), `+0x1c` (gold) and `+0x20` (secondary item). The
  reference values are shipped in `GUILD_RAID_DAILY_REWARDS` /
  `GUILD_RAID_WEEKLY_REWARDS` and act as version guards.
- Every non-zero amount is multiplied by 10; padding and reward ids are left
  untouched. The patch is idempotent (accepts original or x10 values).
- Reference count: **32** amounts (8 daily + 24 weekly).
- Scope: the per-attack score reward (gacha box from `guildraidreward.unity3d`)
  and the per-boss reward flow are not touched.

#### 40b. `option_max_attributes` — Max Quality on Every Option Roll

- `weighted_randoption_id_json` (`0x9A2790`) draws inside a pool of rows that
  share an attribute key (`row + 4`) and an equipment grade (whose column of
  six weights applies). A parallel table at `0x634060` (12 bytes per row:
  option id, quality grade 1–5, combat power) ranks each pool's rows, and the
  picker's `:mastery-good-pick` path prefers the best grade.
- The patch leaves only the best-grade row(s) of each pool weighted and hands
  them the pool's whole weight, so each attribute keeps the odds it had while
  the value inside it becomes the maximum available. Measured on the reference
  library: **180 pools** (attribute × grade), every one with a grade-5 candidate,
  and all 1,856 rows rewritten (the sub-max rows lose their weight).
- It rewrites **table weights only** (`fwt_randoption_rows`, `0x621E60`,
  1,856 rows × 40 bytes). The candidate list built for locks is untouched, so
  locked attributes stay excluded and locked values are restored as stock.
- The old quality-bias words at `0xA16FEC`/`0xA16FF0` stay stock on purpose:
  that path (`mov w3,#1`, `mov w4,#450`) only raises the odds of taking
  `:mastery-good-pick`, which bypasses locked attributes (see 41).
- Idempotent: a second pass reports 0 rows changed and the inspector verifies
  structurally that no sub-max row keeps weight.

#### 41. `equipment_option_factor` — Equipment Option Mastery Bias Factor

- `weighted_randoption_id_json` (`0x9A2790`) turns the passed mastery bonus
  into a `1/10000` probability (`num = total * bonus + den - 1`,
  `q = min(10000, num / den)`).
- When `equipment_option_factor > 0` (`bonus = min(10000, 450 * factor)`), both
  reads of the incoming bonus argument are replaced directly with `movz`
  constants:
  - `0x9A2AF4` (`ldr w8, [sp, #0xc]`) -> `movz w8, #<bonus>`
  - `0x9A2B14` (`ldr w9, [sp, #0xc]`) -> `movz w9, #<bonus>`
- Covers option potions, granted gear, and re-rolls uniformly.
- **Known limitation (locked options):** the caller gate cave previously placed
  at `0xB39860`/`0xB39874` was removed because `[x29, #-0x38]` did not hold the
  locked-option set. High bonus factors frequently take `:mastery-good-pick`
  (`0x9A2C98`), which bypasses locked attributes. Consequently,
  `equipment_option_factor` defaults to `0` (disabled) in both GUI and CLI; use
  `equipment_lock_fix` without a boost when preserving locks matters.
- Reference count: **2** sites when `factor > 0` (0 when `factor == 0`).

#### 42. `equipment_lock_fix` — Locked Options Survive the First Roll

- `EquipmentStateAccess::change_option` (`0xA1832C`) previously called
  `refresh_equipment_options_for_code_json` (`0xA16FB8`) with an empty lock set
  before reading `lock_list` and rolling again, overwriting the saved record
  used to restore locked lines (10 lock violations in 17 lock-change
  transitions on device).
- NOPs `0xA18354` (`bl refresh_equipment_options_for_code_json` -> `nop`) so a
  single roll runs with the lock set active.
- Reference count: **1** site. Idempotent.

#### 42b. `equipment_single_mod_stone` — One Modification Stone

- The embedded server helper `equipment_option_change_material_count_json`
  (`0x8A4DC8`) returns 1/2/4 stones for 0-1/2/3 locked lines. The site
  `0x8A4F3C` (`csinc x0, x8, xzr, gt`) becomes `mov x0, #1`.
- The client repeats the formula in `EquipmentOptionChangeGUI.UpdateCostValue`
  and in the confirmation dialog. The post-covault hook at `0xAB3388`
  branches to the cave at `0xB337B4` (0x4C bytes), patches
  `0x1CF069C` (`mov w1, w23` -> `mov w1, wzr`), then executes the displaced
  `ldp x24, x23, [sp, #0x30]` and returns to `0xAB338C`.
- Reference count: **3** (server site, cave, install branch). Idempotent.

#### 42c. `equipment_percent_options` — Percent-only Equipment Options

- Client `randoptiontable.unity3d`: direct flat (type 1) and scaled flat
  (type 4) rows get all six `_weight1.._weight6` set to 0. Type 2 rows
  keep their weights. For example, type 4 option `43010` stores 0.0267
  and displays +267 Counter Damage. The UI list still shows zero-weight
  options.
- Server table `fwt_randoption_rows(int&)::rows` at `0x621E60`: 1856 rows of
  40 bytes (`id`, group, equip, six grade weights at `+0x0C`, sort at `+0x24`).
  Flat option groups are `1, 2, 3, 4, 5, 6, 21, 23, 25, 26, 39, 41, 43`.
  All six grade weights are zeroed in these groups.
- Zero-weight fallback at `0x9A2AAC`: the picker sums the grade weights of the
  candidate rows and, when the total is zero, used to return the pool's
  best-quality row. A pool made only of flat rows therefore kept producing a
  flat option even with every weight zeroed. The branch below the empty-list
  check (`b.eq 0x9A2F0C`, `00230054`) becomes unconditional (`b 0x9A2F0C`,
  `18010014`), so such a pool returns an empty option id and the caller
  advances to the next attribute.
- Reference count: **597** (596 server weights + the fallback branch).
  Idempotent. Each equipment type and grade 1-5 keeps at least one weighted
  percentage row.
- Existing installs cache the extracted datatable under
  `/sdcard/Android/data/com.nexon.fwar/files/Resources/datatable/`; a fresh
  install extracts the patched asset. When testing over an existing install,
  replace the extracted file (or clear the app data) so the device does not
  keep the stock table.

#### 42d. `equipment_upgrade_10_guarantee` — +10 Upgrade Always Succeeds

- The server roll is `deterministic_success_roll_with_additive_basis_points_json`
  (`0xA17284`), called by `EquipmentGradeupStateAccess::gradeup` (`0x8A06C0`)
  with the success entry from `0x6BC0C0` and the fail entry from `0x6BC118`,
  both indexed by the current enchant level. Setting the **+9 fail entry**
  at `0x6BC160` (8 bytes, `595082` -> `0`) makes the roll return success
  before hashing; +0..+8 and +10 -> +11 keep their stock probabilities.
- Client `equipsuccessprobability.unity3d` row with `_baseEquipEnchant == 9`
  also gets `_successProb1.._successProb6 = 100000`, so the client's
  displayed/expected table agrees with the forced result (the server table is
  authoritative).
- Reference count: **1** SO site (plus the resource row). Idempotent.
- Validated with ten direct `GRADEUP_EQUIPMENT` requests: all ten +9 items
  reached +10; three +10 -> +11 requests still failed as expected.
- The +21..+26 equipment path is a separate table and remains covered by
  `upgrade_no_fail_above_20`.

#### 43. `rune_quality_factor` — Rune Attribute Quality Factor

- `rolled_rune_options_json` (`0xA2E65C`) computes the same `1/10000`
  mastery probability (`den = total - max(acc, 0)` at `0xA2EB9C`,
  `q = min(10000, (num - 1) / den)` at `0xA2EBAC`) using `[sp, #0x10]` (`450` max
  at mastery 15).
- Replaces `0xA2EB90` (`ldr x9, [sp, #0x10]`) with `movz x9, #<min(10000, 450 * factor)>`
  when `rune_quality_factor > 0`.
- Also excludes all fixed-value attributes by setting the weights of 780 rows with
  value types 1 and 4 (`_valueType` 1 fixed integers and `_valueType` 4 scaled
  flat rows) to zero in `kFwtRuneOptionRows` (`0x6ED510`, 3,808 rows, 48 bytes
  per row, weight at `+0x20`), leaving only the 3,028 percentage (`_valueType == 2`)
  rows active. The table is verified using reference and patched SHA-256 profiles
  (`62e0...` / `101c...`); factor 0 applies neither the bias nor the filter.
- The client mirror `files/Resources/datatable/runeoption.unity3d` (3,808 rows,
  `_weight` at the same logical position) is filtered in the same pass: every
  `_valueType in (1, 4)` row gets `_weight = 0`, and at least one percentage row must
  keep a positive weight or the build fails closed.
- Reference count: **1** site when `factor > 0` (0 when `factor == 0`). Idempotent.

#### 43b. `rune_option_quality` — Rune Options Maximum Mastery Row

- `rolled_rune_options_json` (`0xA2E65C`) looks up Lord mastery skill `20501`,
  clamps to 15, and indexes the weight table at `0x719F10`.
- Replaces `0xA2E700` (`bl mastery_level_in_state`) with `mov x0, #0xf` (`15`)
  so all rune option rolls use the level-15 mastery row.
- The mastery bonus is only a bias (`mastery * 30` out of `10000`, 4.5% at level
  15), so the feature also rewrites `kFwtRuneOptionRows` (`0x6ED510`, 48
  bytes/row, 3808 rows): inside each pool — same attribute type, grade, slot,
  fourth-attribute flag and value type — only the rows at the pool's highest
  `_quality` keep weight, and they receive the pool's whole weight. The table
  digest moves from `195f…`/`62e0…` to `66a6…` (pink) or `101c…` (percentage-only
  + pink), both pinned in the inspector.
- Reference count: **1** instruction site plus the table rewrite. Idempotent.


#### 44. `rune_box_random_roll` — 4★ Rune Box Rolls Slot and Type

- `pick_battle_rune_code` (`0x982C1C`) hashes fixed strings through
  `stable_reward_roll_text` (`0x987454`), making shop 4★ rune boxes always roll
  the identical rune.
- Installs a 68-byte xorshift32 cave at `0xB3981C` (`itanium_demangle::DtorName::printLeft`)
  using two 4-byte counters on page `0xBE2000` (`0xBE2F68` and `0xBE2F6C`):
  - `0x982F04` (`-slot`) calls the cave to mix the call counter into the slot roll.
  - `0x983178` (`b 0x98318c`, type-table loop entry) branches into the cave's
    type seed block (`0xB3981C + 36`) before walking `kFwtRuneRewardTypeRows`,
    so shop boxes cycle across all three rune types.
- `0x982D2C` (`-grade`), `0x983024` (`-quality`), and the unreachable `0x98314C`
  (`-type`) keep their original calls, preserving the deterministic star/quality
  and 4th-attribute behavior.
- Reference count: **3** (cave + `-slot` site + type-loop site). Idempotent.

#### 44c. `rune_upgrade_discount` — +12..+15 Rune Upgrades Guaranteed and 90% Off

- Server table `kFwtRuneEnchantRows` (`0x75797C`, 76 bytes/row, 15 rows): rows
  12, 13 and 14 lose their six failure weights (`_failProb1..6`, offsets
  `+28..+48`) and have the six gold costs (`_goldCost1..6`, offsets `+52..+72`)
  divided by ten. Rows 0..11 stay byte-identical. Verified against
  `RUNE_UPGRADE_TABLE_STOCK_SHA256`; patched digest is
  `RUNE_UPGRADE_TABLE_PATCHED_SHA256`.
- `rune_decided_enchant_cost_json` (`0x914F2C`): `0x8B48FD48 / 0x9B097D00`
  (sum + divide by 100, rounding to a hundred) becomes
  `0x8B0A0940 / 0xD37FF800` (`lsr #3` then `sdiv #100`), so the guaranteed
  one-step +12 price is the rounded total divided by ten (950,600 → 95,060).
- Client price display lives in encrypted code, so it is patched at startup:
  `RuneGradeUpPopup.GetEnchantCoast` (RVA `0x1C5B258`) sums the 72
  `runedecidedenchant` rows, applies the active discount and rounds down to the
  constant loaded at RVA `0x1C5B484` (`mov w9, #0x64`). A 76-byte cave at
  `0xB2A360` (hooked at `0xAB338C`, the covault epilogue's
  `ldp x26, x25, [sp, #0x20]`) calls `patch_words` (`0xAB575C`) to rewrite that
  word to `mov w9, #0x0a` (`0x52800149`), so the screen shows a tenth of the
  rounded total and matches the server.
- Client rows: `runeenchant.unity3d` gets the same treatment as the server table
  (`_patch_rune_upgrade_rows`: failure weights → 0, gold ÷ 10).
  `runedecidedenchant.unity3d` stays stock; its price is fixed by the cave.
- Reference count: **4** (table, decided-cost site, cave, install site).
  Idempotent; the whole option validates every target before writing, so a
  foreign library is left untouched.

#### 44b. `rune_box_random_type` — 4★ Rune Box Type Table

- Rewrites rows 11..13 of `kFwtRuneRewardTypeRows` (`0x61E134`, stride 16 bytes)
  from single rejected group-9 `runeType=8` (`(9, 10000, 8, 0)`) and unused
  groups 10..11 into a fair 3-row group 9 (`weight=1000` each for `runeType` 0,
  1, and 2).
- Covers the reward-mail table path (`gacha_weight_no = 9`); for shop boxes,
  `rune_box_random_roll` also randomizes the slot and type-loop seed.
- Reference count: **3** rows. Idempotent.

#### 45. `limit_break_cost_tenth` — 90% Hero Limit Break Cost

- Divides both `item_count` (`+16`) and `gold_cost` (`+20`) by 10 across all
  **45** rows of `kFwtCreatureLimitBreakCosts` (`0x756CF0`, 24 bytes/row),
  matching SHA-256 verification against the stock table.
- Mutually exclusive with `limit_break_gold_half` and `limit_break_cost_half`.
- During APK repacking, `core.apk_tooling` divides `_cost` and `_rewardValue02` in
  client asset `files/Resources/datatable/limitbreakcost.unity3d` by 10 to match
  (just as `limit_break_gold_half` and `limit_break_cost_half` divide the same
  client asset by 2 on their respective columns).
- Reference count: **45** rows. Idempotent.

#### 45b. `limit_break_cost_fixed` — Flat Hero Limit Break Cost

- Writes `item_count` (`+16`) = **100** and `gold_cost` (`+20`) = **1,000,000**
  into every one of the **45** rows, so a limit break costs the same at level 70
  and at level 118 instead of 4,000,000 → 190,000,000 gold.
- Accepts the stock table or any earlier discount profile as input (gold half,
  cost half, 90% off) and overwrites it; a discount applied afterwards is a
  no-op. The resulting table is pinned by SHA-256
  `fd6ade41…` and every row's level ladder, material item code and category
  (`17` = Balance Jade) are verified before any write.
- Mutually exclusive with `limit_break_cost_tenth`; `--all` ships this profile.
- Client side: `core.apk_tooling` sets `_rewardValue02` = 100 and `_cost` =
  1,000,000 in `files/Resources/datatable/limitbreakcost.unity3d`, so the Awake
  screen and its affordability gate show the same price the server charges. The
  client table is pinned by profile hash `48095e9a…`.
- Reference count: **45** rows. Idempotent.

#### 56. `limit_break_step_10` — Limit Break +10 Levels (to Lv 120)

- Updates `level_after` (`+4`) across all **45** rows of `kFwtCreatureLimitBreakCosts`
  (`0x756CF0`) to `min(120, ((level_before // 10) + 1) * 10)`: `70..78 -> 80`,
  `80..88 -> 90`, `90..98 -> 100`, `100..108 -> 110`, `110..118 -> 120`.
- `CREATURE_TRANSCEND` reads `row.level_after` (`[x21, #4]`) directly into
  `CreatureTranscendStateAccess::transcend`, while keeping the single-row gold and
  material cost independent of the jump size so it composes cleanly with stock
  costs, `limit_break_cost_tenth`, or `limit_break_cost_fixed`.
- Client side: `core.apk_tooling` updates `_levelAfter` in
  `files/Resources/datatable/limitbreakcost.unity3d` to match; `LimitBreakCostManager`,
  `HeroInfoLimitBreakPopupGUI`, and `LimitBreakDataManager` read `_levelAfter` and
  Lv 71–120 stats dynamically.
- Orthogonal to both cost profiles; `--all` ships this option (`13.03`).
- Reference count: **45** rows. Idempotent.

#### 57. `merlin_auto_support` — Merlin Slot-1 Auto Support (Magic infusion)

- Post-Covault runtime client installer at `0xAB3300` (`stlrb w8, [x9]` -> `bl 0xB2B1B4`, between `0xAB32F4` and `0xAB3304`) inside the unused `AbstractManglingParser::parseName` tail (`0xB2B1B4..0xB2B530`, 892 B), plus a 48 B awake-cooldown trampoline cave at `0xB2B620..0xB2B650` in the same function's tail.
- Installs four 4-word absolute trampolines into `libil2cpp.so` via `PATCH_IL2CPP_HELPER` (`0xAB575C`, reading `IL2CPP_BASE_CACHE` at `0xBE3798`):
  - `AIStatePhaseFindSupport::IsUseSupportSkillState` (`0x20EDBCC`)
  - `AIStatePhaseFindSupportInPlace::IsUseSupportSkillState` (`0x20F1AF0`)
  - `AIStatePhaseFindSupport::CompareFindTargetStep+0x178` (`0x20EEF2C`)
  - `AIStatePhaseFindSupportInPlace::CompareFindTargetStep+0x178` (`0x20F3338`)
- Triggers exclusively when `skillData._skillId == 1053188` (*Magic infusion*), `Character._characterType == 0`, `Player._isAutoPlay != 0`, `Camp._campType == 0`, and `Camp._members[0] == caster` (Slot 1).
- Accepts living allies (`target != caster`, `_isDead == 0`) carrying an Awakening skill (`(byte[skillData + 0x4d] | 1) == 5`) whose **true remaining cooldown == 1** — the `0xB2B3CC` check tail-calls client RVA `0x1606428` (`IsAwakeningSkill(skill) ? Skill::GetCurrentCoolTime(skill) : -1`) through the `0xB2B620` trampoline, because `[Skill + 0x30]` is a turns-elapsed counter (`Skill::ResetRemainCoolTime` `0x1B718E0` stores `0`), not the remaining cooldown — breaking ties among reachable targets by lowest team slot index in `Camp._members` (superseded by **14.03**, which ranks them by Awakening-skill damage instead). All HP/MP healing skills, manual play, Slots 2+, mercenaries, and non-player units keep stock AI; if all qualifying allies are out of range, normal attack AI runs.
- Reference count: **4** (1 hook site + 3 caves). Idempotent.
- **14.02 — skills before cells (same option)**: the 14.01 installer ends by branching (`0xB2B244`: `ret` -> `b 0xB30538`) into a 1112-byte cave in the dead `parseEncoding` tail right after `dungeon_recom_info`, which installs a fifth 4-word absolute trampoline at the `MoveEnableToTile` call site of `CharactersAI::InitActing` (client `0x1A35F68`, expected words `F9400268 AA1303E0 F9419109 F9419501`, verified against the decrypted client image). The 16-byte replacement is composed **at runtime** — `movz`/`movk` write `ldr x16, #8` and `br x16` into a stack buffer, and `adr x9, installer_entry` + `add x9, x9, #0xA8` supplies the body address — because a static `.quad` keeps the link-time VA and branches into unmapped memory (on-device `SIGSEGV` at `pc = 0xB305E0`). The body runs before the tile move and: (a) guards on Slot 1 / player camp / Auto Mode / non-semi-auto (`appointedTile == 0`, `appointedSkillIdx == -1`); (b) locates *Magic infusion* (`1053188`) in the descending scan (`[ai+0x7c]`..`[ai+0x80]`, skipping `preUsedSkillIndex`); (c) runs the **stock pair** (`CharactersAI::IsEnableUsingSkill` + virtual `EnableUseSkillToTarget`, `useportal = 1`) for every index above it — for Merlin that is the Awakening attack `1053189` in slot 4, which therefore beats the cell move; (d) runs the stock **support branch only** for *Magic infusion* (`AIStatePhaseFindSupport` object + ctor + controller `SetState`/`Execute`/`IsExecuted`, deliberately without the `FindAttackPlayer` fallback). A success resumes the client at `0x1A35F7C` (tile move skipped); any failure replays the four displaced words and resumes at `0x1A35F78` (stock). Merlin's ordinary attacks in slots 0/1 keep losing to the cell, as in stock; manual play, Slots 2+, mercenaries, monsters and PvP defense never reach the body's calls. Static client data (`0x3CD46E5`, `0x39AD548`, `0x39D78A0`) is addressed as `IL2CPP_BASE_CACHE + RVA`, never with a PC-relative `adrp`, because the body lives in the server library.
- **14.03 — strongest Awakening wins the tie (same option)**: the two cross-ally calls inside the 14.01 `CompareFindTargetStep + 0x178` body (`0xB2B468` / `0xB2B474`, both `bl slot_index_in_camp` at `0xB2B2F0`) are repointed to `awaken_power` at `0xB3088C` (cave offset `0x354`, appended after the 14.02 body; the cave grows 852 -> 1112 B). Only the two `bl` words change — the existing `cmp w0, w13` / `b.lt accept` sequence keeps meaning "lower rank wins" because the helper returns `0x7FFF - power`, and `0x7FFF` is exactly the "not found" value the old helper returned. Power is the summed damage multiplier of the ally's Awakening skill: the helper scans `Character._skills` (`[+0x40]` container, `[+0x18]` array, `[+0x18]` count, `[+0x20 + 8*i]` entries) for the skill whose `SkillData._useParameterKind` (`+0x4D`) satisfies `(v | 1) == 5`, then walks `SkillData._effect01..04` (`+0x3C`, `+0x40`, `+0x44`, `+0x48`), resolves each id through `SkillEffectTableManager::GetData` (client `0x202730C`) and adds `_effectValue` (`+0x38`, float, `4.25` = 425%) of every row whose `_skillEffectType` (`+0x20`) is `0` (damage). Values are scaled by 100 and truncated (`fmul` + `fcvtzs`) so the sum stays integral; non-damage effects (stun, heal, buff), unknown ids and allies without an Awakening skill contribute nothing, so a support Awakening always loses to a damaging one. Because the comparison ignores tile distance, two reachable allies are now chosen by hitting power regardless of how many steps each needs; equal power falls through to the stock distance rule (and to slot order for the same ally across tiles). PvE and PvP use the same rule — the 14.01 guard already restricts it to the player's Slot-1 Merlin in Auto Mode.

#### 58. `trait_multi_unique` — Traits: Unique Attributes per Multi-Roll Batch

- Hooks the 10-roll batch loop in `REQ_CHANGE_CREATURE_POTENTIAL` (`0x7FF69C`, `0x7FF7F4`) and `choose_potential_code_json` (`0x8BFE30`, `0x8C01E8`, `0x8C0524`, `0x8C07C8`) into a 240 B code cave at `0xB2B530..0xB2B620` inside the unused `AbstractManglingParser::parseName` tail.
- Tracks a 63-bit bitmask of already-rolled `potentialType`s in callee-saved `x27`, passing `(x27 << 1) | 1` into `x4` and storing full 64-bit `x4` at `[sp, #0x40]` so bit `0` keeps the stock `w4 = 1` current-slot `pt_code` exclusion while upper bits filter both Pass 1 (`0x8C01E8`) and Pass 2 (`0x8C0524`).
- Leaves single-roll callers (`w4 = 0` or `1`, upper bits zero) and `trait_allow_duplicates` (`13.02`) untouched. If a modded table exhausts unique candidates in Pass 2 (`0x8C07C8`), clears `[sp, #0x40]`'s batch mask while preserving bit `0` and replays Pass 2 once unconstrained.
- Reference count: **7** (1 cave + 6 hook sites). Idempotent.

#### 59. `trait_immunity_weight_x2` — Traits: Double Immunity Weights (Slots 3-5)

- Increases immunity Trait roll weights in `kFwtPotentialDataRows` (`0x6CBBC8`, 393 rows × 68 B) for Slots 3, 4, and 5: row `300` (`id = 35001`, `potentialType = 35`, col `6`), row `301` (`id = 36001`, `potentialType = 36`, col `12`), and row `302` (`id = 37001`, `potentialType = 37`, col `9`) from stock `335` to `20000` (2× normal stat weight `10000`).
- Each immunity pool has a single grade-5 row, so this patch commutes cleanly with `trait_max_quality` (`13.01`).
- Reference count: **3** rows. Idempotent.

#### 46. `soulgear_enchant_always` — Soulgear Enchant Always Succeeds

- `SoulgearGrowthStateAccess::apply` evaluates an FNV-1a roll against the
  upgrade chance tables (`0x6BC0C0` / `0x6BC118`) and writes the boolean
  verdict via `cset w8, lo` at `0x8B3B4C`.
- Forces the instruction to `mov w8, #1` so every gold-paid soulgear enchant
  succeeds (soulgear upgrades do not have a failure roll).
- Reference count: **1** site. Idempotent.

#### 47. `no_win_box` — Hide Phantom Cocoo Boxes

- The battle result uses `battle_has_mapped_coocoo_box` at `0x8DA77C` to advertise
  box slots even when the battle payload leaves them empty. Return false at that site.
- Subjugation populates the box list separately from regular drops. For example,
  the original post-battle reward group 140 produced 39 box entries in a ten-run
  sweep of hero-gene stage `116040`. The gate at `0x8CFC7C` checks the mapped
  hero gene ID after the normal reward path. Gene stages take the stock no-box
  exit. Other stages retain both stock box mapping checks.
- Reference count: **2** sites. Idempotent.

#### 51. `hero_exp_cap` — Hero EXP Cap & Un-transcended Limit Break Floor

- Battle and expedition EXP additions (`0x80963C` dungeon clear/sweep, `0x81831C`
  Tower of Dawn, `0x945E30` Expedition) previously summed reward EXP without
  calling `creature_max_total_exp_for_level_json` (`0xA245DC`), letting
  un-transcended 6★ heroes overflow into Lv71+ EXP. When `"level_max"` was
  `< 70`, `creature_level_max_value_json` (`0x901F00`) took the fallback at
  `0x902008` returning `min(max(level_from_exp, crs_level, 70), 120)` (`71`),
  which missed every even row (`70, 72..118`) in `LimitBreakCost` (`0x756CF0`).
- Forces `70` at `0x902008` (`mov w20, #0x46 ; b 0x9020b8`) so already-overflowed
  un-transcended heroes can immediately Limit Break (`70 -> 72`), and hooks
  `0x80963C`, `0x81831C`, and `0x945E30` into cave `0xB2AD70` (`168` B) to clamp
  all three EXP grants to `level_max` (`0xA245DC`) while preserving `w8` on the
  expedition path.
- Reference count: **4** sites (`1` floor + `3` hook branches) plus cave `0xB2AD70`. Always on; idempotent.

#### 52. `guild_raid_protection_persist` — Absolute Protection Persists for All Hits

- Every incoming hit on a protected ally runs `GameRule$$GetTargetReduceDamageRate`
  → `GuildSkillManager$$UseDamageReduceEffect` (0.682 client RVA `0x1877BA8`),
  whose consumption call `GuildSkillEffect$$RemoveMultiTarget` (`0x1BAAEBC`,
  call site RVA `0x1877C60`) permanently removes the ally from the shield's
  target list before returning the stored rate for that single hit.
- Additionally, `GuildSkillEffect$$OnEndTurnCamp` natively skipped effects
  `1048577..1048582` (`0x1BAA2FC: b.lo #0x1baa334`) and restricted expiry to
  `1048583` (`0x1BAA318: b.ne #0x1baa334`). Without clearing those two guards,
  Absolute Protection (`1048579`) never expired at the end of the turn.
- The runtime installer patches a 3-entry client table:
  1. `0x1877C60`: `bl GuildSkillEffect::RemoveMultiTarget` (`0x940CCC97`) →
     `bl GuildSkillEffect::GetMultiTarget` (`0x940CCC56`) so all hits are reduced.
  2. `0x1BAA2FC`: `b.lo #0x1baa334` (`0x540001C3`) → `nop` (`0xD503201F`) to
     include `1048579` in `OnEndTurnCamp` turn-end expiry.
  3. `0x1BAA318`: `b.ne #0x1baa334` (`0x540000E1`) → `nop` (`0xD503201F`) so
     `1048579` expires cleanly at the end of the 1-turn window.
- Delivery: mid-function hook at `0xAB32F4` (`mov w8, #1`, original
  `0x52800028` inside the common exit path of `patch_offline_convenience_flow`
  after the `libil2cpp.so` base cache write at `0xAB0064`) calls the
  424-byte self-healing installer cave at `0xB2AE18..0xB2AFC0` (free tail of
  `AbstractManglingParser::parseType`). For each entry, the cave validates and
  calls `PATCH_IL2CPP_HELPER` (`0xAB575C`), and if the helper declines while the
  stock word is present, applies the write directly via `sysconf(_SC_PAGESIZE)`
  (`0xB476C0`), `mprotect` RWX (`0xB476D0`), `0xB41794` icache flush, and
  `mprotect` RX back before replaying `mov w8, #1` and returning to `0xAB32F8`.
- Verified in Guild Raid on device (2.5.55): protects integrally for 1 turn across
  all incoming hits and expires cleanly on turn end. Enabled in `--all`.
- Reference count: **2** (hook site + cave). Idempotent; composes with
  07.06/07.07/07.08 (standalone: the stock level-scaled magnitude persists
  for all hits for 1 turn).

#### 60. `dungeon_recom_info` — Safe `DUNGEON_RECOM_INFO` Response (`08.08`)

- The stock embedded server is one of the protocol's empty stubs: it never
  implements `DUNGEON_RECOM_INFO`, answering the generic
  `{"CMD":..,"packet_no":..,"ERROR":0,"msg":""}` ack. The client's
  `Result_DUNGEON_RECOM_INFO` parses `recom_list` on the recommended-hero
  screen, so the absence of a list is a visible gap.
- The cave wraps the only dispatch call in
  `fwt::EmbeddedStub::handle_json_request` (`0x7DAED0`, `bl 0x7E4030`,
  original word `0x94002458`). At that site `x8` is the response sret
  buffer, `x0` the config whose first member is the state-path
  `std::string`, and `x1` the request `std::string` (libc++ SSO layout:
  byte0 bit0 set -> long, size at +8, data at +0x10; else size = byte0>>1,
  characters inline at +1).
- Fast path: the cave byte-scans the request payload for
  `"DUNGEON_RECOM_INFO"` (two qword compares + one halfword per position,
  `x8/x0/x1` and the link register untouched) and forwards every other CMD
  to the stock dispatcher — one short scan of overhead per request.
- Matched path: echoes `packet_no` through the server's own `int_field`
  (`0x7E08B8`, default 900) and assembles
  `{"CMD":"DUNGEON_RECOM_INFO","packet_no":<echo>,"ERROR":0,"msg":"","recom_list":[]}`
  with `basic_string(char const*)` (`0x7DBFB0`), `operator+` (`0x7E1750`)
  and `~basic_string` (`0xAD913C`); the final concatenation lands directly
  in the caller's sret.
- **2.5.70 fix:** the earlier implementation loaded the state via
  `load_state_snapshot` (`0x7DDECC`), built `recom_list` with
  `friend_list_json` (`0x8D5674`, key `"friends"`), and destroyed the
  snapshot with `StateSnapshot::~StateSnapshot` (`0x7E0A14`). That
  combination double-freed a state-owned buffer: on the recommended-hero
  screen the client died with `scudo: invalid chunk state when deallocating`
  followed by `SIGABRT` in `StateSnapshot::~StateSnapshot()+0x104`
  (`lr 0x7E0B18`, `pc 0xB3B918`), reproducible on 2.5.69 and 2.5.70
  `--all`, on a minimal always-on-only build, but never on a zero-patch
  control build. No snapshot is loaded now, so the state-owned buffer is
  never touched. Manual friend selection still works through
  `GET_FRIEND_LIST`; only the automatic pre-battle pick has no candidates,
  matching stock offline behavior.
- Cave host: `0xB301F8` in the unused
  `itanium_demangle::AbstractManglingParser::parseEncoding` body (3620 B,
  demangler-only profile — the same dead-code family as the shipped
  campaign caves); 734 bytes, rebuilt by
  `tools/gen_dungeon_recom_cave.py`, embedded in
  `core/dungeon_recom_info.py`.
- Emulated end-to-end with Unicorn (both string layouts, passthrough
  register/ABI preservation, matched response bytes with no
  `snapshot`/`friend_list`/`snapshot_dtor` calls, edge-length payloads,
  single-digit packet_no echo) in `tests/test_dungeon_recom_info.py`;
  validated against the reference APK stock bytes and `patch_inspector`.
- Reference count: **2** (hook site + cave). Always-on bug fix (08.08), no
  CLI flag and no GUI control; idempotent.

#### 64. `dungeon_retreat_fix` — Dungeon Retreat/Defeat Result Fix (`08.10`)

- **Root cause (`specs/024-not-enough-crystals-exit/spec.md`)**: live capture
  on `2.5.64-dev` showed that giving up regular dungeon `"700100"` sends
  `GAME_RESULT` with `is_win: false`, `score_type: 1`, `score: 0`,
  `score_bonus: 0`, and `replay_data: null`. `0x8080B0` (`cbz w8, #0x810740`)
  branched into `0x810740..0x810770`, which cleared error flag `w19` **only**
  when `score_type == 4 && score == 0 && score_bonus == 0 && replay_data == "null"`,
  returning `ERROR: -101` (`ERROR_NOT_ENOUGH_JEWELRY` -> client `"Not enough Crystals."`).
- **Sibling gates**: `INFINITY_RESULT_GAME` (`0x81115C`), `TOG_RESULT_GAME`
  (`0x812B80`), and `RIDDLE_RESULT` (`0x8167BC`) share the same conditional
  `cbz`/`b.ne` defeat gate pattern returning `-101` unless `score == 0`,
  `score_bonus == 0`, and `replay_data == "null"`.
- **Patch**: replaces those four conditional branches (`0x8080B0`, `0x81115C`,
  `0x812B80`, `0x8167BC`) with `nop` (`1f2003d5`) in [`core/dungeon_retreat_fix.py`](../core/dungeon_retreat_fix.py).
  Downstream `is_win == 0` handlers (`0x81EC38` admits skip, `0x817084`/`0x817230`/
  `make_game_reward_json` reward suppression, `0x818DE4` `clear_stage`/`infinity_clear_list`
  skip, `0x81C558` riddle reward skip, and `*GameResultStateAccess::finish`)
  already close `pending_battles` without granting clears or rewards.
- **Reference count**: **4** (in-place `nop` sites, zero code caves). Always-on bug
  fix (`08.10`), no CLI flag and no GUI control; idempotent and validated with
  Capstone and Unicorn in `tests/test_dungeon_retreat_fix.py`.

---

## 4. Reverse-Engineering Findings (Modifiable Code Map)

### 4.1 Local Server Symbols

`libfwt_local_server.so` retains C++ symbols (`nm -C`). Key functions:

| Symbol | Address | Role |
|---|---:|---|
| `refresh_laboratory_charge_state` | `0xA634F0` | Updates lab charges; uses `0x1c20` (7200s) in loop |
| `laboratory_use_fields` | `0xA64D88` | Applies laboratory tool usage |
| `default_laboratory_info_json` | `0xA63DA8` | Default laboratory JSON |
| `normalize_laboratory_info_rows` | `0xA64040` | Normalizes laboratory rows |
| `laboratory_tool_info_for_type` | `0xA66840` | Builds `left_time`/`use_count` per tool type |
| `LaboratoryStateAccess::refresh` | `0x918690` | Refreshes laboratory state |
| `LaboratoryStateAccess::use` | `0x918F54` | Uses a laboratory tool |
| `BattleSecondStartStateAccess::charge` | `0x8D7324` | Deducts stamina on second battle start |
| `BattleStartStateAccess::issue` | `0x8D539C` | Issues initial battle start |
| `StaminaItemStateAccess::use_potion` | `0x8EBE80` | Uses stamina potion |
| `spend_item_count` | `0x8CE418` | Consumes item from inventory |
| `mark_stamina_timer_started` | `0x8CE9D4` | Marks stamina timer start |
| `refresh_stamina_state` | `0x888618` | Refreshes stamina in state |
| `stamina_left_seconds_for_state` | `0x9199B4` | Computes remaining seconds for stamina tick |
| `ShopStaminaRechargeStateAccess::recharge_normal` | `0x888364` | Shop normal stamina recharge |
| `ShopStaminaRechargeStateAccess::recharge_pvp` | `0x888C00` | Shop PVP stamina recharge |
| `kFwtCreatureLimitBreakCosts` | `0x756CF0` | Creature limit-break cost table |
| `kFwtRandomRewardRows` | `0x719F10` | 618-row reward table (alchemy capsules = tables 102–111) |
| `kFwtEquipRewardRows` | `0x639760` | 13,011 equipment reward rows `(weight_no, weight_value, equip_code)`, byte-identical to the client `equipreward` datatable (weight tables 47–56 = Equipment Maze 1–10) |
| `EquipmentDisassembleStateAccess::disassemble` | `0x89C1C8` | Equipment recycling/alchemy handler |
| `equipment_infinite_transcend_success_percent` | `0x6BAE64` | +21..+26 success table (100/90/80/70/60/50) |
| `patch_offline_convenience_flow` | `0xAAFDF8` | Installs runtime client hooks via `patch_words` |

### 4.2 Laboratory Tables

- `LaboratoryCooltime` (Gold Cylinder, `tool_type 1`): 30 rows,
  `work_idx:1`, `"cooltime":21600`, `"cash_count":3`.
- `LaboratoryCount` (Mana Stone Compactor, `tool_type 2`): 30 rows,
  `work_idx:1`, `"cooltime":7200`, `"use_count":5`, `"cash_count":5`;
  level 7 has `"reward":200`, matching the Mana Stone panel.
- `LaboratoryTime`/`LaboratoryTimeZone` (Energy Flask, `tool_type 3`):
  `reward=100`, windows 12:00–15:00 and 18:00–21:00 (3h each); not the
  5-charge cooldown.
- `LaboratoryType`: `tool_type` 1 = Gold Cylinder, 2 = Mana Stone Compactor,
  3 = Energy Flask, 4 = Genetic Analyzer.
- Inside `.so` there are **two copies** of the `LaboratoryCount` table, totaling
  **60 occurrences** of `"cooltime":7200`.
- The JSON is used for default server state initialization, whereas
  `refresh_laboratory_charge_state` uses hardcoded `0x1c20` in its loop and the
  client UI reads the external datatable.
- **Conclusion:** the code patch plus the external `LaboratoryCount` datatable
  update the Mana Stone Compactor (`tool_type 2`) timer; the UI confirmed
  `Remaining Time 02:59:57` and the save recorded `left_time=10800`. The daily
  Energy Flask (`tool_type 3`) already has 3h windows and is unaffected.

### 4.3 IL2CPP Client — Methods & RVAs

| Type::Method | RVA | Purpose |
|---|---:|---|
| `EquipmentMenuGUI::BlockSelect` | `0x1CE9214` (hook `0x1CE93F8`) | Select All 4★/5★ |
| `Locale::GetText` | `0x12BB4D4`, `0x146D430` | Localization |
| `Localization` (get/set/language) | `0x15BF3F0…` | Localization |
| `LanguageSelection::Start` | `0x2408690` | Language selection |
| `GameRule::hasEnoughEnergyStamina` | `0x15F7810` | Stamina validation |
| `GameRule::GetTimeForFullStamina` | `0x1603620` | Stamina timer |
| `DungeonData::get_costStamina` | `0x16A434C` | Displayed/validated stage stamina cost |
| `LimitBreakCostManager` | `0x19CAE2C…` | Limit-break costs |
| `HeroInfoLimitBreakPopupGUI::GetNeededGoldCostLimitBreak` | `0x1C2B054` | Limit-break cost UI |
| `LaboratoryCount::get_cooltime` | `0x1E96944` | Mana Stone Compactor timer in client |
| `LaboratoryCooltime::get_cooltime` | `0x1E95B5C` | Gold Cylinder timer in client |
| `LaboratoryType`/`Laboratory_tool_info` | `0x2407C0C…` / `0x2408688` | Laboratory data |
| `EventCoinShopGUI` | `0x1936CFC…` | Event shop |
| `GuildRaidRewardManager` | `0x1B9B3C8…` | Guild raid |
| `TranscendTableManager`/`GemAttributes` | `0x1A5E654…`/`0x17F4704…` | Transcendence / gems |

### 4.4 AppSealing & Static Disassembly Limits

- `libil2cpp.so` at rest has `.text` ~73% zero-filled and encrypted segments;
  methods such as `BlockSelect` are **zeroed** on disk and other regions contain
  high-entropy ciphertext that Capstone cannot decode as ARM64.
- Metadata is readable in plaintext and method RVAs are valid, but **method
  bodies** only exist in memory after runtime decryption.
- To inspect client method bodies: dump `libil2cpp.so` from memory using Frida on
  MuMu and run Capstone/Ghidra against the memory dump.
- `libfwt_local_server.so` is **not** AppSealing-protected and is the primary
  target for static binary patches.

### 4.5 Relevant Strings & Items

- `stamina_item` → `47500601` in `.so` (stamina item ID).
- `GameDefs::StaminaCountItemID`, `GameDefs::StaminaRechargeID`,
  `GameDefs::MaxStamina` in client metadata.
- `StaminaItemStateAccess::use_potion` normal branch: `stamina = stamina + max_stamina`.
- `mark_stamina_timer_started` and `stamina_update_epoch` govern the recharge timer.
- `Result_START_GAME_2ND.left_stamina` is the response field from second battle start.

---

## 5. Resolved & Known Investigations

### 5.1 `flask_3h` — 3h Mana Stone Compactor Timer

**Evidence:**

- Decompiled `refresh_laboratory_charge_state` uses `0x1c20` (7200) in its charge
  loop (`uVar47 = 0x1c20`), and the code patch updates two `mov` instructions to
  `0x2a30` (10800).
- The `LaboratoryCount` table in `.so` and on the client still had
  `"cooltime":7200` (60 occurrences in `.so`).
- The client has `LaboratoryCount::get_cooltime` at `0x1E96944` and the lab UI
  reads the local datatable to render timer progress.
- `laboratorytype.unity3d` identifies `tool_type 2` as the Mana Stone Compactor;
  `LaboratoryCount` has `_useCount=5`, `_reward` 80–660, and at level 7
  `_reward=200` — matching the Mana Stone Compactor UI panel.
- `laboratorytimezone.unity3d` defines the daily Energy Flask windows
  (12:00–15:00 and 18:00–21:00, 3h each) with no 7200s `_cooltime`.

**Confirmed root cause:** the server accumulated Mana Stone charges every 2h
(`0x1c20`), while client UI/validation read the external `LaboratoryCount`
datatable (`_cooltime=7200`). The historical `flask_3h` name is retained, targeting
`tool_type 2`.

**Applied solution (2026-11-07):**

1. Kept the server code patch at `0xA63904/0xA6390C/0xA6649C`.
2. Decrypted the external datatable `laboratorycount.unity3d`, updated all 30
   `_cooltime` rows to `10800`, re-encrypted it with the `.env` key/IV, and
   pushed it to `.120`. Original backed up at
   `backups/datatables-2026-11-07/laboratorycount.original.unity3d`.
3. Reproducible CLI tool: `tools/patch_labcount_datatable.py` (UnityPy via
   `uv --with`; optional `--push`).
4. **Runtime validated:** consuming a Mana Stone Compactor charge on `.120`
   produced `left_time=10800` in the save and `Remaining Time 02:59:57` in the UI.
   The Gold Cylinder displayed `Maximum Production Time 06:00:00`.

### 5.2 `stamina_cost_half` — Final Decision (Half-Debit)

**Evidence:**

- The patch at `0x8D744C` halves the server-side subtraction.
- The client has `DungeonData::get_costStamina` at `0x16A434C` and uses
  `DungeonData._costStamina` to display the cost and gate stage entry.
- `Result_START_GAME_2ND.left_stamina` is returned to the client, which updates
  current stamina after entry, though pre-entry client validation still checks the
  full cost.

**Final decision (2026-11-07):** use **server-side half debit** in `--all`:

- the APK is built with `stamina_cost_half=True` (patch `0x8D744C`) and **without**
  `stamina_cashback`;
- the client still requires full stamina to enter and displays the full cost
  (accepted limitation without modifying client datatables);
- `--stamina-cashback` remains explicit and experimental, is **not included in
  `--all`**, and is currently blocked by the read-only server endpoint;
- the two flags are mutually exclusive to prevent double reduction.

**Live cashback test result (2026-11-07):** battle `6820155` (cost 4) completed.
The companion detected the debit (`stamina 543 -> 539`) and sent a refund of 2,
but the embedded server ignored the requested stamina: `GET_MY_INFO` and the save
file stayed at 539 because `fwt::handle_update_stamina_time` is read-only.

### 5.3 `stamina_potion_1000` — Runtime Validated

- Applied at `0x8EC1E8` (`csinc` → `mov x21, #1000`).
- Byte and inspector tests pass.
- **Validated in-game (2026-11-07):** normal stamina potion granted 1,000 stamina
  on MuMu `.120`.
- Save state confirms overcap is supported (`stamina=443`, `max_stamina=57`).

---

## 6. Workflow for Authoring New Patches

1. **Identify target behavior** in client/server:
   - IL2CPP metadata + REA for method names/RVAs;
   - `fwt::` symbols and `.so` strings for the embedded server.
2. **Inspect code**:
   - server `.so`: direct Capstone/Ghidra disassembly;
   - client: Frida memory dump of decrypted `libil2cpp.so`.
3. **Validate patch site**:
   - original bytes, instruction semantics, function boundaries, and offsets;
   - SHA-256 of tables/cave slots;
   - ensure idempotency.
4. **Implement**:
   - constants + `apply_*` routine in [`core/core_patches.py`](../core/core_patches.py);
   - flag in `PatchOptions`;
   - CLI flag in [`fwt_patcher.py`](../fwt_patcher.py) and checkbox in [`gui/main_window.py`](../gui/main_window.py);
   - detection in [`core/patch_inspector.py`](../core/patch_inspector.py);
   - unit and integration tests under `tests/`.
5. **Build & verify**:
   - `pytest`, `ruff`, `mypy`, `compileall`;
   - build APK and run `--inspect`;
   - install on MuMu and test with a save backup.
6. **Document** in this specification and in `README.md`.

### 6.1 Adding a Runtime Client Hook

The local server uses `patch_words` to write bytes into the decrypted client at
startup. Following the `select_all_4_5` pattern:

1. Pick a `bl` site in `patch_offline_convenience_flow` (e.g., `0xAB0118`);
2. Create a cave slot in `.so` (e.g., `0xB33634`) that invokes `patch_words(RVA, bytes, len)`;
3. Redirect the installer `bl` to the cave;
4. Validate both the cave slot and installer site via SHA-256 / original bytes;
5. Register the cave range in `validate_cave_layout()`;
6. Test at runtime on MuMu.

Candidate client RVAs for future hooks:
- `LaboratoryCount::get_cooltime` = `0x1E96944`;
- `DungeonData::get_costStamina` = `0x16A434C`.

---

## 7. Security & Tooling Maintenance

- Python dependencies pinned in `requirements.txt` / `requirements-dev.txt`;
  `pip-audit` reports zero known vulnerabilities.
- CI runs on `ubuntu-24.04` and `windows-latest` across Python 3.12 and 3.13
  executing `ruff`, `compileall`, and `pytest`.
- Repository contribution governance is enforced via `.github/CODEOWNERS` and
  authorial workflows (`pr-policy.yml`, `pr-policy-comment.yml`,
  `issue-triage.yml`), verified by `tests/test_github_workflows.py`.
- `.env` and `.venv` are git-ignored; keep `.env` permissions restricted (`chmod 600` on Linux).
- Never print or commit handshake or datatable cipher keys.

---

## 8. Cross-Platform Build Reproducibility

- Reference build 2.5.1 (2026-11-08, Windows): 33 active features, `--all` with
  server-side half debit (`stamina_half=True`, `stamina_cashback=False`),
  1,423 daily event-limit rows, Kraken Scale event reward, Coocoo Level x2,
  Unknown Paradise battleship 50% / crystal 90% discounts, corrected Ruby
  Hammer recycling rewards, extended Nephthys item trampoline, internal
  `laboratorytimezone`/`honorreward`/`equipreward`/`limitbreakcost`/
  `crystalskillcost` assets plus Sacred Lands set/ticket assets patched,
  16 KB aligned and signed:
  - Windows APK: `output/FWT-Reborn-Patched-2.5.1.apk`
  - Windows APK SHA-256: `f99597e745c62573d791126ad5d29bb20efda8d0837c5fc29dd884e0ecea80f3`
  - SO SHA-256: `590af12ed05c48a164fa0a63014941850c9f802717774129531820b1f16bbff2`
  - DEX SHA-256: `1aa6522e96705c11e796e0f51c242e95150390b56648739d8aca38361da95ba8`
  - Resource archive SHA-256:
    `1F560FF82F4911230FAA5645F0F4833209C763820182A8E585310FB78B73D570`
- The **payloads** (SO, DEX and internal resource archive) are byte-identical
  between Windows and Linux. The full APK container hashes differ because the
  host zlib recompresses the unrelated outer APK entries differently.
- Runtime tests on 2026-11-08
  validated Honor Coins 60, Devil's Soul EXP 31,900, Multi Extraction removing
  four 5★ quality-4/5 items, Unknown Paradise `WORLDBOSS_RESULT_EVENT` granting
  290 Kraken Scales (`280001`), event-shop type-3/type-4 counts at zero,
  device Sacred Lands grade `[4, 4]` with ticket rows for `10001`/`10004`, and
  the Coocoo Garden table at `0x735488` reporting 20/20 doubled rows. The 2.5.0
  runtime pass additionally confirmed four level-440 coocoos from Rock Garden
  10, four level-440 coocoos per Subjugation sweep (12 for 3 sweeps), the
  battleship part 1→2 cost at 2,500 gold, and the crystal skill 1→2 cost at 5
  Kraken Scales (590 → 585). The 2.5.1 alchemy tables were verified in both
  the SO and client `equipreward.unity3d`: 102/103 = Ruby Hammer `16921863`,
  104/105 = Black Dragon's Hammer IV `16930082`, 107–111 = Past Breaking
  Hammer `16930193`.
- APK-only generations no longer create a ZIP wrapper; the output filename
  always includes the patcher version (`FWT-Reborn-Patched-<version>.apk`).
  The patcher suite ZIP follows the same rule
  (`FWT-Reborn-Patcher-Suite-<version>.zip`), including when a custom output
  name is supplied.
- Useful commands:

```bash
.venv/bin/python -m pytest -q
.venv/bin/python fwt_patcher.py --all --output output/FWT-Reborn-Patched-2.5.1-linux.apk
```

---

## 9. Feature Backlog

- [x] Stamina Potion 1000 (`stamina_potion_1000`) — validated at runtime.
- [x] `flask_3h`: server code patch + external datatable `_cooltime=10800`;
      validated on Mana Stone Compactor (UI `02:59:57`, `left_time=10800`).
      Daily Energy Flask already has 3h windows and is unaffected.
- [x] `event_limits_daily`: event-limited shop rows reset daily (Dragon Fang
      dialog `0/3` daily validated on device).
- [x] `event_gene_unlimited`: gene rows use the 255 no-limit sentinel (gene
      purchase dialog has no limit line).
- [x] Pit of Nephthys/Lost Island item multiplier: 10x subjugation returned 400
      items, 10,000 gold and 580 event coins on 2026-11-08.
- [x] `select_all_4_5`: runtime validated; multi-extraction removed four 5★ quality-4/5 items (gauge-limited).
- [x] `sacred_lands_restore`: grade 4 in all localized set tables, group `4028`
      added to ★4 ticket lists `10001`/`10004`, bootstrap critical hash updated.
- [x] Kraken Scale: World Boss event `10002` reward row now grants item
      `2621441`; live `WORLDBOSS_RESULT_EVENT` returned 290 scales.
- [x] Dungeon Subjugation Ticket sweep: client **Subjugate** on Rock Coocoo's
      Garden 10 (3 sweeps) returned 12 level-440 coocoos (4 per sweep), 16,500
      gold and 480 event coins; `clear_cnt` went 1 → 4. The 10x item multiplier
      does not scale exp creatures, so `coocoo_level_x2` supplies the level-440
      compensation.
- [x] `coocoo_level_x2`: Rock Coocoo's Garden 10 drops four level-440 coocoos;
      save contains four new `00210841` level-440 monsters.
- [x] `ship_parts_90_off` (originally 2.5.4 `ship_parts_half`): part 1 level 1→2 charged 2,500 gold in 2.5.4, raised to 90% off (500 gold, original 5,000) in 2.5.5.
- [x] `crystal_skill_90_off`: skill 1 level 1→2 charged 5 Kraken Scales
      (590 → 585).
- [x] `guild_raid_mercenary`: weekday-aware self-projection cave moved to `0xB34860` (`itanium_demangle::AbstractManglingParser::parseUnnamedTypeName`), plus post-covault client filter cave at `0xAB3380` -> `0xB336D8` (RVA `0x1EE5220`).
- [x] Multi Extraction item-cave `x21` flag replaced by a stack flag.
- [x] `stamina_cashback` *(removed in 2.5.35; superseded by `stamina_cost_half`)*: the
      host companion approach was **blocked** by read-only `UPDATE_STAMINA_TIME`
      in the embedded server (confirmed in live test `6820155`), so `--all` uses
      server-side `stamina_cost_half` instead.
- [ ] Increase max stamina (potion overcap already confirmed: 443/57).
- [ ] Explore additional client-side localization (`Locale::GetText`, `Localization`).
- [ ] Explore Event Shop / Guild Raid / Transcendence via IL2CPP metadata.
- [ ] Frida memory dump of decrypted `libil2cpp.so` and Ghidra analysis of client methods.
- [ ] Property-based tests with `hypothesis` for patch idempotency.

---

## 10. Internal References

- [`core/core_patches.py`](../core/core_patches.py) — binary patch engine and constants.
- [`core/patch_inspector.py`](../core/patch_inspector.py) — feature detection and APK verification.
- [`docs/SERVER_ARCHITECTURE_AND_REVERSE_ENGINEERING.md`](SERVER_ARCHITECTURE_AND_REVERSE_ENGINEERING.md) — detailed server architecture and reverse-engineering guide.
- [`scripts/setup-linux-toolchain.sh`](../scripts/setup-linux-toolchain.sh) — rootless JDK + Android SDK installer.
- [`README.md`](../README.md) — setup, `.venv`, `.env`, CLI/GUI usage, and troubleshooting.
- [`tools/extract_env_keys.py`](../tools/extract_env_keys.py) — extracts `.env` cipher credentials from the user's reference APK.
- [`tools/patch_labcount_datatable.py`](../tools/patch_labcount_datatable.py) — external `laboratorycount.unity3d` (`_cooltime=10800`) patcher using UnityPy/cryptography.

## 11. Feature 02.08 — Complete Costume Packages

`--costume-packages-all` changes Lucky Costume Special Boxes 3 and 4 (offers
`75151` and `75187`) to emit one normal shop mail for each distinct owned
costume passing the original eligibility rules. Each offer has its own daily
limit of ten purchases; original currencies and prices remain unchanged. The player can
collect all matching package mails together using the shop mailbox's Claim All.
A purchase with no eligible costumes was rejected without a charge on the
disposable emulator.

The reward loop is scoped to component codes `75150` and `75186`; it changes
selection, not the existing eligibility filters. Native server sites `0x9846A8`
and `0x9846B8` branch to caves `0xB2A3AC` and `0xB2A4AC`. The runtime client
installer at `0xAB3390` uses cave `0xB2A5AC` to replace verified decrypted
IL2CPP RVA `0x1625844` (16 bytes). The handler calls the displaced original
function and only changes its result for matching component mails. Full cave
hashes, original hook words, and both copies of each offer record are verified
before mutation; mixed states are rejected. The inspector checks all static
sites, not whether a runtime client patch succeeded on an unknown build.

On a disposable emulator the ruby offer produced 100 unique eligible costume
mails and Claim All raised each matching count by exactly one. The tenth daily ruby purchase succeeded and the eleventh was rejected; the
existing daily reset was separately observed, and an empty owned list failed
without charge. Both component branches are covered by instruction emulation. On the
disposable emulator, the patched HIVE flow delivered 100 distinct costume mails;
the tenth package-3 purchase succeeded and the next was blocked by the shop. Cave trap testing covered lobby, shop,
gems, arena and a campaign battle, and does not establish every possible path.

A direct `SHOP_BUY` request for cash-priced offer `75151` to the disposable
local server returned `cash-priced products are disabled in local preservation
mode`; no package-3 purchase or reward occurred. The user subsequently purchased the offer through `SHOP_BUY_CASH_HIVE`; the
primary emulator log reported success and its save recorded one purchase and
one original random costume mail. The patch preserves the price and payment
handling.

#### 61. `guild_raid_skill_turn_gate` — Guild Raid Lord Skills Auto-Cast Once per Turn

- Stock auto-cast executes a reserved lord skill the moment `lordGauge >= 15`
  and re-executes it whenever the gauge recharges inside the same turn. For
  one-turn effects (Absolute Protection, Combat Support) and burst damage
  already delivered (Guild Shelling) the second same-turn cast wastes gauge.
- The boot flow's common exit path carries six one-word installer sites;
  `0xAB3374` (`mov w4, w19`) runs last, after
  `0xAB32F4` (07.09), `0xAB3300` (14.01), `0xAB3304` (12.03),
  `0xAB335C` (07.06) and `0xAB3370` (08.07). The cave replays the word and
  resumes at `0xAB3378`.
- Client site `0x018E6FF0` is the last stock hold gate of
  `Player$$ExecuteReservedLordSkill` (`0x018E6DAC`): after the
  `stageType == 7` branch (`0x018E6F48..0x018E6F50`), the skill id load
  (`mov w20, w0` at `0x018E6FD0`) and the gauge check
  (`cmp w0, #0xf` at `0x018E6E74`), every one of the four guild skills passes
  `mov w0,w20 / mov x1,xzr / bl 0x17edd98 / tbnz w0,#0 -> 0x018E7334` — and no
  branch lands inside the 16-byte window, which ends exactly where the 07.06
  stub (`0x018E7060..0x018E706F`) begins.
- State lives at `0xBE62C8..0xBE62D8` — the RW page tail immediately after
  `alex_awakening_scratch` (`0xBE6268..0xBE62C8`), beyond the last
  `PT_LOAD p_memsz` yet inside the loader-mapped last page, outside every
  symbol — the same technique 12.01 already ships. Instance change resets the
  whole slot; turn change clears only the mask.
- `d = w20 - 0x20000001`: `d == 1` (Fire Support) and `d > 3` (unexpected)
  resume unmarked — the 07.06 minion gate keeps sole authority over Fire
  Support; `d in {0, 2, 3}` gate on bits `0, 1, 2` respectively. A null
  `GameStage::get_instance` (`0x01640248`) fails open to stock; the turn
  comes from `GameStage::get_currentTurnNo` (`0x01641F38`, 0-based).
- Reference patch count: 2 (hook + cave). Emulated end-to-end with Unicorn in
  `tests/test_guild_raid_skill_turn_gate.py`, including the installer matrix
  (helper writes / refuses / no cached base) and the runtime matrix
  (first cast, same-turn hold per skill, turn-advance release, Fire Support
  unmarked, unknown ids, stock-hold precedence, null-instance fail-open,
  instance-change reset, frame discipline on both exits).

#### 62. `mp_gem_bonus` — MP Gem Bonus (`12.07`, opt-in)

- Stock `StatContainer.GetMaxMPBonusConstant` (0.682 client RVA `0x16E4EBC`)
  never queries `InventoryGemsManager`, leaving `GemAttributes._mp` (`+0x4C`,
  `10..180` for Lv1..9 MP gems `gemCode 2678`) unconsumed.
- Boot hook at `0xAB336C` (`add x2, x2, #0x3fd` -> `bl 0xB30DB0`, unused word
  immediately before `0xAB3370` `convert_hex_guard` on the common post-Covault
  exit path) preserves `x0..x3` and calls `install_mp_gem_bonus` (`0xB30DD4`).
- Because 0.682 `libil2cpp.so` is Covault-encrypted on disk, exact stock
  prologue bytes are not baked in: the installer reads the 4 words at
  `libil2cpp_base + 0x16E4EBC` after Covault finalizes, validates their
  structure (rejecting branches, `ret`, `adr`, `adrp`, and `ldr <literal>`;
  requiring `str d.., [sp, #-N]!` or `stp [sp, ...]` in word 0 and
  `stp [sp, ...]` in words 1..3), flips page `0xB30000` RWX (16 KB aligned via
  `mprotect` PLT `0xB476D0`), copies the 4 words plus an absolute jump to
  `libil2cpp_base + 0x16E4ECC` into replay buffer `0xB30FD8..0xB30FF8`, patches
  the runtime `replay_buf` and `libil2cpp_base` into `cave_body`'s `movz/movk`
  slots, flushes icache via `__clear_cache` (`0xB41794`), installs the 4-word
  absolute stub via `PATCH_IL2CPP_HELPER` (`0xAB575C`), marks idempotence flag
  `0xB30FF8 = 0x4D504742`, and restores `PROT_READ|PROT_EXEC`.
- `cave_body` (`0xB30C88..0xB30DB0`, 296 B, zero PC-relative addressing or
  literal loads) preserves `x19..x24`, `d8`, `x29`, `x30` on a 16-byte aligned
  frame, calls the replay buffer to obtain the stock `float` result, checks
  `dataContainer->klass` and walks `vtable[0..min(vtable_count, 255)-1]`
  (`Il2CppClass._2.vtable_count` at `+0x122`, `Il2CppClass.vtable` at `+0x130`)
  for `CreatureDataContainer.GetEquipment(int)` (`0x1F714E0`, 0.682
  `dump.cs:452984`) so non-creature `ICharDataContainer` types
  (`EmptyDataContainer`, `MapObjectDataContainer`, `NpcDataContainer`) bail
  safely without reading `+0xF8`, calls `InventoryGemsManager.get_Instance()`
  (`0x1EF3778`, `dump.cs:505917`) once, loops `i = 0..14` dispatching the
  matched `GetEquipment(dataContainer, i, method)` entry, queries
  `InventoryGemsManager.GetBonusAttributes(long)` (`0x1EF0168`,
  `dump.cs:505978`) with `InventoryEquipmentData._instanceId` (`+0x10`,
  `dump.cs:571316`) for each non-null item, adds `GemAttributes._mp` (`+0x4C`,
  `dump.cs:418147`) whenever `> 0` (ignoring stock `-1` sentinels), and returns
  `stock + gem_mp` in `s0`. Fails closed on any null pointer, non-creature
  vtable, or validation failure.
- Reference patch count: 2 (hook + cave). Ships opt-in (`--mp-gem-bonus`, not
  enabled by `--all`) until device-validated. Emulated end-to-end with Unicorn
  in `tests/test_mp_gem_bonus.py`.

#### 63. `guild_raid_mercenary_gems` — Guild Raid Mercenary Gem Bridge (`07.14`, in `--all`)

- Stock `GameRule.CreateDummyInventoryCreature` (0.682 `dump.cs:391713`,
  overload at `0x1603CDC`) overwrites each cloned `EquipmentInfo.equip_idx`
  (`+0x10`, `dump.cs:605969`) with a synthetic negative ID from
  `GameRule.localInstanceID` (`+0xF0`, `dump.cs:390635`) at `0x16041C0`
  (`str x8, [x21, #0x10]`). Consequently,
  `InventoryGemsManager.GetBonusAttributes(long equipIdx)` (0.682 RVA
  `0x1EF0168`, `dump.cs:505978`) misses `m_equipGems` and returns
  `EmptyGemAttributes`, zeroing all 9 gem stats on Guild Raid self-mercenaries.
- Boot hook at `0xAB3364` (`add x1, x1, #0xeb7` -> `bl 0xB3BD7C`, unused word
  in `finalize_covault_code_permissions_after_startup` reached on both
  `w19 == 0` and `w19 != 0` exit paths) preserves `x0..x3` and calls
  `install_mercenary_gems` (`0xB3BDA0`) inside the free
  `AbstractManglingParser::parseFunctionType` cave (`0xB3BC10..0xB3C16C`,
  1,372 B).
- At boot, the self-relocating installer reads and structurally validates both
  4-word client sites (exact 0.682 bytes are not baked in because
  `libil2cpp.so` is Covault-encrypted on disk):
  - **Hook A (`0x16041B4..0x16041C0`, resumes at `0x16041C4`)**: displaces the
    4-word block ending at `0x16041C0` (`str x8, [x21, #0x10]`, `0xF9000AA8`)
    so the PC-relative instruction following `0x16041C0` is untouched; rejects
    branches, PC-relative instructions, and SP-indexed instructions. Reads
    original `[x21, #0x10]` before calling `replay_a_buf` (`0xB3BD40`, 20 B:
    4 displaced words + `ret`), then reads the newly written synthetic ID at
    `[x21, #0x10]`. When `original > 0` (server `equip_idx` starts at `1`;
    `0` is uninitialized, `-1` is empty) and `synthetic < 0`, records
    `{synthetic, original}` in the 128-entry ring buffer at
    `0xBE6338..0xBE6B38` using the monotonic 8-byte cursor at
    `0xBE6B38..0xBE6B40` (overwriting the oldest slot on wraparound), restores
    all live registers, and continues at `client_base + 0x16041C4`.
  - **Hook B (`0x1EF0168..0x1EF0174`, resumes at `0x1EF0178`)**: validates a
    non-PC-relative AArch64 prologue and copies it into `replay_b_buf`
    (`0xB3BD58`, 32 B: 4 words + absolute jump to `0x1EF0178`). When `x1 < 0`,
    scans `min(cursor, 128)` entries newest-to-oldest and replaces `x1` with
    the stored positive original `equip_idx` on match; non-negative `x1` and
    misses pass through untouched.
- Both bodies contain zero PC-relative instructions or literal pools; all
  runtime-modified cave bytes (`0xB3BC10..0xB3BD7C`) stay strictly on single
  16 KB page `0xB38000` so one `mprotect(0xB38000, 0x4000, RWX/RX)` suffices.
  RW scratch `0xBE6338..0xBE6B40` (2,056 B) uses the loader-mapped `LOAD[4]`
  RW tail page (`0xBE6000..0xBE7000` on 4 KB kernels, `0xBE4000..0xBE8000` on
  16 KB kernels) without modifying `LOAD[4].p_memsz`, preserving compatibility
  with `core/alex_awakening.py`'s exact `p_vaddr + p_memsz == 0xBE6268` guard.
- Reference patch count: 2 (unified cave + boot hook word; client hooks are
  installed at runtime via `PATCH_IL2CPP_HELPER`). Emulated end-to-end with
  Unicorn and audited with Capstone in `tests/test_guild_raid_mercenary_gems.py`.

#### 65. `awake_animation_clips` — Alex, Sione & Kitty Simplified Awake Animations (`12.08`)

- Asset injection ([`core/awake_animation_clips.py`](../core/awake_animation_clips.py))
  clones `Dominic_Skill3` -> `Paladin_Skill3`, `Dojin_Skill3` ->
  `Scione_Skill3` and `AndroidGirl_Skill2` -> `AndroidGirl_Skill3` (creating a
  clean slot-16 clip on Kitty's native rig while keeping `AndroidGirl_Appeal`
  untouched), appends the new clip `PPtr` to the hero prefab
  `Animation.m_Animations` components (leaving empty attachment `Animation`
  components untouched), populates `_animationNames[16]`, and registers the
  `.anim` entry in `AssetBundle.m_Container`.
- Runtime client hooks (`libfwt_local_server.so`):
  - **Manual (`SkillContainer::get_animationType` `0x2022FA0` & `HandleInputState::CastingAction` `0x1885DBC`)**:
    `use_skill3_anim=True` switches Alex (`0xB2EA8C..0xB2FAA0`), Sione
    (`0xB29510..0xB29800`), and Kitty (`0xB2D520..0xB2D8D8`) from `mov w0, #3`
    to `mov w0, #0x10` (slot `16`) and routes `CastingAction` to
    `RVA_CASTING_ACTION_AWAKE_STATE` (`AwakeningAttackVer2State`, selected by
    `_useParameterKind == 5`) so all three display the full-screen portrait +
    Awake sound cut-in (`ShowSkillCutIn` / `etc_ui_skillcutin_01`) followed by
    their slot-16 `_Skill3` animation.
  - **Auto-Battle (`ExcuteAttackStateWithAwakeningSkill`, `0x1A3901C`)**:
    `apply_awake_animation_so()` chains `0xAB3378` (`RELEASE_LATE_HOOK_SITE`)
    through `0xB29800..0xB29980` so `0x100185`/`0x100307`/`0x100065` enter
    `0x1A3902C` (`AwakeningAttackVer2State`, or `0x1A3927C` on null), while all
    other skill IDs replay `Skill::IsAwakeningSkill` (`0x1B6F560`) and follow
    stock branches (`0x1A3902C` / `0x1A390F8`).
- Reference patch count: 1 (auto wrapper cave + chained `0xAB3378` branch).
  Covered by Capstone + Unicorn emulation and APK inspection tests in
  `tests/test_awake_animation_clips.py`.

#### 66. `story_skip_button` — Story Dialogue Skip Button (`01.11`, 2.5.68)

- Implementation: [`core/story_skip_button.py`](../core/story_skip_button.py);
  tests in [`tests/test_story_skip_button.py`](../tests/test_story_skip_button.py).
- Stock 0.682 dungeon cutscenes spawn `ScenarioSkipButton`, but
  `SubSceneDialogueMgr` opens `DialogGUI` with `isSubScene = true` and never
  creates one. This post-Covault client patch hooks the free epilogue word
  `0xAB3368` (`adrp x2, #0x57e000` -> `bl installer_entry`) in
  `finalize_covault_code_permissions_after_startup`; all code and replay buffers
  live in `itanium_demangle::AbstractManglingParser::parseUnresolvedName(bool)`
  cave `0xB323EC..0xB329D8` (1,516 B, single 16 KB page `0xB30000`).
- Three client hooks: `DialogGUI.OpenDialogueWindow` (0.682 RVA `0x1787194`)
  records `g_active_dialog` and lazily instantiates
  `WidgetGUIPrefabs.scenarioSkipPrefab` via `NGUITools.AddChild`;
  `ScenarioSkipButton.OnSkipSceneButtonPressed + 0x60` (RVA `0x1AB1970`) closes
  the SubScene dialogue with `DialogGUI.CloseWindowWithTween` and
  `MonoBehaviour.StopAllCoroutines`; `SubSceneDialogueMgr.OnCloseDialogEvent`
  (RVA `0x1D24104`) clears state on normal completion.
- RW scratch `0xBE6B48..0xBE6B58` (16 B, `{DialogGUI*, GameObject*}`) sits in
  the loader-mapped `LOAD[4]` RW tail page immediately after
  `daily_reset_battle_fix` (`0xBE6B40..0xBE6B44`), leaving `LOAD[4].p_memsz`
  untouched for `core/alex_awakening.py` compatibility. Server helpers:
  `IL2CPP_BASE_CACHE = 0xBE3798`, `PATCH_IL2CPP_HELPER = 0xAB575C`,
  `PLT_MPROTECT = 0xB476D0`, `CLEAR_CACHE = 0xB41794`.

#### 67. `costume_shop_discount` — Costume Shop 90% Discount (`02.14`, 2.5.67)

- Implementation: [`core/costume_shop_discount.py`](../core/costume_shop_discount.py).
- Discounts every positive `price_jewelry` in the embedded shop catalog rows
  `"shop_kind":22` / `"item_category":16` (Hero and Lord costumes) in
  `libfwt_local_server.so` by `max(1, price // 10)`, right-aligning the
  replacement with ASCII spaces so the JSON and `.rodata` byte lengths are
  preserved exactly. No ELF cave is used.
- Every stock positive costume price is `>= 60` (2–4 digits), so each patched
  price shrinks by one digit and begins with a leading space, making both
  patching and inspection idempotent without flag bits.

#### 68. `kitty_awakening` — Kitty Awakening: Overdrive Cannonball (`12.09`, 2.5.68)

- Implementation: [`core/kitty_awakening.py`](../core/kitty_awakening.py)
  (orchestrator), [`core/kitty_awakening_native.py`](../core/kitty_awakening_native.py)
  (ELF), [`core/kitty_awakening_assets.py`](../core/kitty_awakening_assets.py)
  (UnityFS); tests in [`tests/test_kitty_awakening.py`](../tests/test_kitty_awakening.py).
- Server: `0x110065` -> `0x110066` evolution using Rock-type donor Momo
  (`0xBA33C8`, Red Awakening Stones `2228245` x120); binds the 6-star `_skill4`
  slot to `0x100065` ("Overdrive Cannonball"); wires reverse-identity backwalk
  stubs and installs the post-Covault `SkillContainer.get_animationType` /
  `HandleInputState.CastingAction` client hooks. Composes with Alex (12.01)
  and/or Sione (12.04) Awakening in any combination.
- Cave inside `itanium_demangle::AbstractManglingParser`
  (`0xB2D2F8..0xB2D8D8`, 1,504 B, page `0xB2C000`), split into rebirth
  `0xB2D2F8` (216 B), backwalk `0xB2D3D0` (192 B), id `0xB2D490` (48 B),
  cost `0xB2D4C0` (48 B), candidate cost `0xB2D4F0` (44 B), and client
  `0xB2D520..0xB2D8D8` (952 B).
- Assets: `KITTY_FIVE = 0x110065`, `KITTY_SIX = 0x110066`,
  `KITTY_AWAKE_SKILL_ID = 0x100065`, effect IDs `0x10006501`–`0x10006503`;
  Momo donor `0x110485` -> `0x110486`.

#### 69. `kitty_rebalance` — Kitty Skills, Passive & Lava Terrain (`12.10`, 2.5.68)

- Implementation: [`core/kitty_rebalance.py`](../core/kitty_rebalance.py).
- Asset-only patch across 24 localized UnityFS datatables (8 `creaturedata*`,
  8 `skilldata*`, 8 `skilleffecttable*`); no ELF cave.
- Adds Lava (`_moveType1 = 6`) alongside Glacier (`_moveType0 = 4`) on all
  Kitty rows `0x110061..0x110066` and `0x310065`.
- Skill 1 `1048673` (135–200% Atk, Sione S1 range `(5, 0)`, Amora 3x3 AoE
  `(1, 1)`, -2 Move on DoT targets); Skill 2 `1048674` (160–200%, 5-tile
  knockback — one full skill range — resolved in the order face-away
  (`t=207`) → push → stock Stun → damage; the Khun face-away `t=207` now
  occupies `_effect01` so the turn happens before the push and the blast,
  damage stays in `_effect04` as the engine requires; the push row is cloned
  from Warrior Guardian `34869344` with `_effectTarget = 0` — every affected
  enemy is shoved to the farthest reachable tile ignoring blockers — and
  `_effectChance = 1.0`); Skill 3 (200–250%,
  60–100% DoT, 20–40% Weakening); Passive, level-scaled over the 9 upgrade
  steps with no even/odd turn logic (`_effect01` MAX HP recovery **2%→20% every
  turn**, `_effect02` +0.5%→+5% Atk per enemy in range, `_effect03` +1%→+10%
  Atk while standing on Lava terrain — `precondition = 116` +
  `_preconValue = 6.0`, the stock "while on Lava terrain" mechanism). Effect IDs
  `0x10006101`–`0x10006109` and `0x1000610C`, plus the stock Stun row
  `17371177` reused in `_effect03`.

#### 70. `kitty_heros_mark` — Kitty's Hero's Mark "Molten Core" (`12.11`, 2.5.68)

- Implementation: [`core/kitty_heros_mark.py`](../core/kitty_heros_mark.py).
- Creates `creatureId 0x110061`, `soulgearId 0x11006110`; clones Momo's mark
  (`285507856` / `0x11048110`, *Rattling Clockwork*) icon and base stats into
  `soulgeartable*.unity3d` (8 locales, `partsType = 3`).
- `skilloverlaptable*.unity3d` group `20565` (10 rows targeting `0x100065`);
  set effects in `setitemtable*`, `skilldata*`, `skilleffecttable*` group
  `30065`, set skill `0xB12065`: with `>= 2` Lava heroes
  (`precondition = 27` `LavaMemeberIsGreaterThan`, `pv = 2.0`) grants +10% ATK
  (type 58) and +10% Final Skill Power (type 68) to all allies.
- Server `fwt_valid_soulgear_idx::kIds` cave `0xB2E0F4..0xB2E194` (160 B),
  chaining with Alex (12.03) and/or Sione (12.06). Client Lv 10 hook
  `0xB2E198..0xB2E630` installed at free epilogue word `0xAB32FC`:
  1. Hooks `Character::TakeSkill` (0.682 RVA `0x1F06D10`) so when Kitty casts
     any active skill (`0x100061`, `0x100062`, `0x100064`, `0x100065`) at
     enchant level `>= 10`, `GameStage::ChangeTileType` (`0x1657D8C`) converts
     the affected tiles to Lava (`MovingType.Lava = 6`) on `hitFrameNo == 0`.
     Counterattacks (`castPowerInfos[0].attackType == SkillAttackType.Counter = 3`)
     are skipped. For Skill 2 (`0x100062`) and Skill 3 (`0x100064`), a second
     `ChangeTileType` call resolves Kitty's live tile via
     `ICharacterAsset::get_tile` (`[caster + 0x28]`, direct `interfaceOffsets`
     lookup) and temporarily overrides `_skillEffectRange = 0, _skillEffectRangeType = 9`
     so the caster's own tile is also converted to Lava before restoring the
     original bytes.
  2. Hooks `GameRule::CalculateDirectionFactor` (`0x15E8EE0`) to grant Kitty
     Skill 2 (`0x100062`) the full back-attack direction bonus multiplier
     (paired with `GameRule::CheckDirectionFactorCondition` `0x15D91CC` and
     `GameRule::IsCastableSkillWithCoopPlay` `0x15D946C` in
     `core/kitty_awakening_native.py`). Cave usage `0xB2E198..0xB2E620`
     (1,160 B, 16 B free).

#### 71. `basic_skill_max` — Basic Skills 1-4 One-Click Max Upgrade (`13.06`, 2.5.65)

- Implementation: [`core/basic_skill_max.py`](../core/basic_skill_max.py);
  tests in [`tests/test_basic_skill_max.py`](../tests/test_basic_skill_max.py).
- Hooks `SKILL_LEVELUP_CREATURE` at `0x800E40` (call to
  `CreatureSkillStateAccess::level_up` at `0x8C4A54`) and the own-vs-perfect
  gene split at `0x8C4CF0` (continuations `0x8C4CF4` / `0x8C4CFC`) via the
  audited demangler-only cave `0xB3B608..0xB3BA84`
  (`FunctionEncoding::printRight`, 1,148 B).
- `FN_STATE_GENE_COUNT = 0xA284A0`. For basic skills 1–4
  (`skill_level_01..04`) a single upgrade advances as many consecutive steps
  toward level 10 as one selected gene type can afford; own-hero genes take
  priority whenever `own_balance >= cost[L]`, and Awake stays +1.

#### 72. `event_shop_always_open` — Event Shop Always Open (`08.13`, always-on)

- Implementation: `apply_event_shop_always_open()` /
  `inspect_event_shop_always_open()` in `core/core_patches.py`; the inspector
  report is registered in `core/patch_inspector.py` and the key is part of
  `BASELINE_BUGFIX_KEYS`.
- The embedded server's shop catalog carries a fixed event period:
  4,409 `"start_date":"2026-06-01 00:00:00"` rows and 4,356
  `"end_date":"2026-12-31 23:59:59"` rows. Once the device clock passed the
  end date, the Event Shop disappeared until the event cycle rotated.
- Byte-length-preserving replacements: `2026-06-01 00:00:00` ->
  `2000-01-01 00:00:00` and `2026-12-31 23:59:59` -> `2099-12-31 23:59:59`
  (the latter already appears in the binary as an unrestricted-period
  sentinel). No code cave or ELF address translation is involved; the strings
  live in `.rodata` within LOAD1 (offset == vaddr).
- The same timestamp lives in two more places that the period pass never
  touched: **35** `"expire_date":"2026-12-31 23:59:59"` rows inside the
  `mail_count_list` payloads (`m_kind` 0/1/2) and **4** bare copies left after
  the field-specific passes (four string-merged catalog fragments plus the
  `WORLDBOSS_RESULT_REPAIR` NUL-separated list value). All of them expire on
  2026-12-31, so the always-on pass rewrites the `expire_date` field and then
  sweeps whatever bare `2026-12-31 23:59:59` is still in the catalog. Measured
  on the reference `.so`: 4,409 start + 4,356 end + 35 mail expiry + 4 bare =
  **8,804** replacements, zero stale copies left and the file length unchanged.
- Other windows are untouched: the 498 `2017-04-05`/548 `2050-05-11`
  achievement period rows and the 28 hourly `2026-06-30 08:00`/`09:00`
  event rows. Purchase limits are untouched too; `event_limits_daily`
  (`02.05`) keeps the `limit_type` conversions and the daily counter hook.
- Reference count: 8,804 replaced rows; the patch is idempotent and listed in
  `IDEMPOTENT_PATCHES`.

#### 73. `endorsi_reflect_duration` — Endorsi Skill 2 Reflect Duration (`12.12`)

- Implementation: [`core/endorsi_reflect_duration.py`](../core/endorsi_reflect_duration.py);
  prepared in `core/apk_tooling.py` after every other skilldata mutation and
  verified by `inspect_endorsi_reflect_assets()` via the asset-only inspector
  specs.
- Stock `Compressed Shield` rows `1052739` and the costume variant `3149891`
  have `_turnEnd = 0`. The client prints the shared skill duration as
  `_turnEnd + 1` turns (tooltip token `@0-1`), so the 37.5% Damage Reflection
  buff lasted one turn. Setting `_turnEnd = 1` yields two turns without
  editing the localized `_tooltip` strings.
- Baseline validation per bundle: `_effect01` must be `19206208` / `19206210`
  (skill effect type 24, Reflect Damage), `_turnStart` must be 0, and
  `_turnEnd` must be 0 or 1. The effect table is unchanged: reflect effects
  have no duration field of their own, so the skill's turn window is the single
  source of truth. The 80% Charming debuff on the same skill therefore also
  lasts two turns.
- All 8 localized `skilldata*.unity3d` bundles are patched with
  `packer="original"` and re-encrypted with the original key/IV; each bundle
  is round-trip verified. `existing_replacements` is honoured so the patch
  composes with `alex_rebalance`, `sione_rebalance` and `kitty_rebalance`.

#### 74. `friend_delete_limit` — Unlimited Daily Friend Deletions (`08.14`, always-on)

- Implementation: [`core/friend_delete_limit.py`](../core/friend_delete_limit.py);
  `apply_friend_delete_limit()` / `inspect_friend_delete_limit()` and the
  `08.14` inspector report.
- The cap is client-side in `libil2cpp.so`. `FriendListItem::OnConfirmRemoveFriend`
  (RVA `0x1C3F834`) loads `LimitCountManager::GetLimitCount` (`0x19CD518`) for
  `LimitCountType::RemoveFriendCount = 7`; the count is compared against the
  inlined `GameDefs::MaxRemovalFriendCount = 5`:
  - `0x1C3F904`: `cmp w0, #5` (`0x7100141F`), then `b.lt 0x1C3F998` ->
    `b 0x159AB80` (`NetworkManager::SendRemoveFriend`), else
    `mov w1, #-0x74` (`ERROR_FRIEND_DELETE_MAX`);
  - `0x1C40938`: `cmp w20, #5` (`0x7100169F`) in
    `FriendMakeGUI::UpdateFriend` (friend-tab counter/button state).
  `LimitCountManager::ResetDaliyData+0x60` (`0x19CCEB8`) has the same
  immediate but iterates the limit-type table and is left untouched.
- `libil2cpp.so` ships with Covault-encrypted (zeroed) method bodies, so the
  rewrite is installed at runtime. The second `patch_words` call of
  `patch_offline_convenience_flow` (`0xAB0118`, originally `bl 0xAB575C`) now
  branches to a 212-byte wrapper in the 256-byte `parseName` free tail at
  `0xB2B650`. The wrapper first calls the friend-delete installer at
  `0xB3D544`, preserves its return value, loads the client base from
  `0xBE3798`, and installs the solo-story rank hook through the same
  `PATCH_IL2CPP_HELPER` (`0xAB575C`). The friend installer replays the
  original helper call and rewrites both comparison immediates to 500 through
  the helper, which fails closed per site when the runtime bytes differ.
- Friend-delete cave: `0xB3D544..0xB3D5E0` (156 B) inside the unused
  `itanium_demangle::FunctionType::printRight` body (1,208 B, demangler-only
  profile from `tools/dead_code_map.py`); registered in
  `validate_cave_layout()`. 500 is 100x the stock cap and fits the 12-bit
  `cmp` immediate.
- Solo-story rank correction (always on, not a separate option): the wrapper
  writes a 16-byte absolute trampoline (`ldr x16, #8; br x16; .quad body`)
  at client RVA `0x1AB6690`, the dead-member count in
  `ScoreManager.CalculateFinalScoreGrade`. `PATCH_IL2CPP_HELPER` verifies the
  stock words `0x4B1A0286, 0x4B1702C2, 0xAA1303E0, 0x2A1503E1`
  (`sub w6, w20, w26; sub w2, w22, w23; mov x0, x19; mov w1, w21`) before
  installing it. In the body, `x8` points at `DungeonManager.currentDungeonData`
  and `[x8+0x10]` is the dungeon id. For `0x121010`, `0x121011` and
  `0x121012` (Phamise stage 9-1 Normal/Hard/Hell, the scripted Hella-only
  battle) it sets `w6=0`; every other stage executes `sub w6, w20, w26`.
  Both paths then replay the remaining three displaced instructions and
  resume at client RVA `0x1AB66A0`. The wrapper cave occupies
  `0xB2B650..0xB2B750` (256 B reserved, 212 B used) and is registered in
  `validate_cave_layout()`. Unicorn tests cover the wrapper chain (friend
  installer call, helper arguments, stub words, return value and register/
  stack preservation) and the body decision for 9-1 and neighboring ids.
- Server side needs no change: `REQ_REMOVE_FRIEND` accepts every request and
  the embedded state counter is advanced by the client's confirmed deletions.
- Reference count: 2 (boot hook + code-cave group; the wrapper and friend
  installer are installed together and inspected individually). The patch is
  idempotent and listed in `IDEMPOTENT_PATCHES`.

#### 75. `guild_raid_set_buffs` — Guild Raid Set Buffs (`03.17`)

- Implementation: [`core/guild_raid_set_buffs.py`](../core/guild_raid_set_buffs.py);
  `prepare_guild_raid_set_buff_assets()` is dispatched from
  `core/apk_tooling.py` and verified by `inspect_guild_raid_set_buff_assets()`
  through the asset-only inspector specs.
- Datatable-only feature for the two Dark Fortress sets accepted in issue #15.
  `setitemtable*.unity3d` rows are unchanged; the existing set rows already
  point at the affected skill rows and carry the Dark Fortress precondition
  text. No native code, server table, DEX byte or code cave is involved.
- Hail to the Lord! (`3107`): `154145081` (type 68, 2-piece) changes from
  `0.03` to `0.05` Final Skill Power. `154145088` (type 17, 3-piece Attack)
  changes from `800.0` to `8000.0`, and `154145089` (type 135, 3-piece Guild
  Raid score) changes from `0.08` to `0.10`. All three keep target `0`, value
  type and the `_precondition = 74` / `_preconValue = 7.0` Dark Fortress gate.
  The stock Hail tooltips use placeholders, so no localized string changes are
  needed.
- Peace of Mind (`4113`): `155193478` (2-piece) is rewritten from stock type
  `56` (team Defense, `_parameterKind = 3`, `_effectOverlap = 5`,
  `_effectValue = 0.10`) to type `36` (`IgnoreDefenceRateBuff`),
  `_effectValueType = 4`, `_effectValue = 3.0` (30,000 Defense),
  `_parameterKind = 255`, `_effectOverlap = 1`, preserving the Dark Fortress
  precondition. `155193479` (3-piece, type 189, `_effectValue = 2.0`) is kept
  and validated. The Go Fishing reflection donor (`153101433`, type 24,
  `_effectValue = 0.4`) is absent from four sparse localized tables and has no
  Dark Fortress precondition, so a new row `155193482` is added to every
  localized effect table with the donor metadata (`B_SkillIcon_24`,
  `ETC_Buff_01`, `Reflect Damage`) and precondition `74` / `7.0`.
- Skill bindings: Peace 3-piece `12599409` keeps `_effect01 = 155193479` and
  gets `_effect02 = 155193482`; Hail `12595289` / `12595296` and Peace
  `12599408` keep their stock effect IDs. Peace tooltips are rewritten in the
  base (Korean), Chinese, English, Japanese, Thai and Vietnamese bundles; the
  German and Spanish bundles keep their stock `-1` placeholder token.
- All eight localized `skilleffecttable*.unity3d` and eight
  `skilldata*.unity3d` bundles are re-encrypted with the original key/IV using
  `packer="original"` and round-trip checked. Localized bundle detection,
  exact stock/target baselines, free-ID audit (`155193482`) and idempotence are
  covered by `tests/test_guild_raid_set_buffs.py` and its reference-APK
  integration test.
- Status: **Runtime pending** — build/inspector checks pass; device validation
  is still required before release (Hail 5%/8,000/10%, Peace 30,000 Defense
  ignore + 40% reflection + 2 turns, Dark Fortress-only gating and tooltips in
  the active locale).

#### 76. `hp_percent_buff_caps` — HP-Percent Buff Cap Multipliers (`13.07`)

- Implementation: [`core/hp_percent_caps.py`](../core/hp_percent_caps.py);
  `prepare_hp_percent_cap_assets()` is dispatched from `core/apk_tooling.py` and verified by
  `inspect_hp_percent_cap_assets()` through the asset-only inspector specs.
- Datatable-only feature for issue #14, using the flat-attribute rule agreed for issue #21
  (Attack ×25, Defense ×2) instead of the 500,000 / 15,000 / 12,000 numbers first proposed on the
  issue. No native code, server table, DEX byte or code cave is involved.
- Cap rows (`_maxParameterValue`) in all eight localized `skilleffecttable*.unity3d`:
  `37163009` (Lucas Skill 2, type 138) and `37031937` (Valkyrie Attack, type 136)
  15,000 -> 375,000; `37163010` (Pink Bean, 138), `37163012` (Dojin, 138) and `156242021`
  (set Attack, 138) 10,000 -> 250,000; `37097473` (Valkyrie Defense, 137) 5,000 -> 10,000;
  `156242020` (set Defense, 139) 6,000 -> 12,000. `37163011` (Lucas boss-only, 30,000) and
  `37228545` (unused -1) are asserted untouched.
- Playable-only: three clone rows keep the boss and Revenant Mace variants on the stock caps —
  `37163013` clones `37163009`, `37031938` clones `37031937`, `37097474` clones `37097473`.
  Skills `1050387` (`_effect02`) and `1050113` (`_effect01`, `_effect02`) are repointed, while
  `1083155` and `2299025` keep their stock bindings (asserted).
- Tooltips: the cap is literal text, so the affected descriptions are rewritten by value with each
  locale's own separator style — `1050387`, `1051025`, `1052785`, `1050113` plus the six set
  skills `12603459`, `12603460`, `12603671`, `12603672`, `12603689`, `12603696` (English and Thai
  `375,000` / `250,000` / `10,000` / `12,000`, the other authored locales plain digits). German
  and Spanish keep their `-1` placeholders, Thai ships `-1` for the two `Strange Vagabond` skills,
  and the Vietnamese table has no rows for the `Strange Vagabond` / `Summer Swimsuit` set skills.
- All eight localized `skilleffecttable*.unity3d` and eight `skilldata*.unity3d` bundles are
  re-encrypted with the original key/IV using `packer="original"` and round-trip checked.
  Free-ID audit (`37163013`, `37031938`, `37097474`) and idempotence are covered by
  `tests/test_hp_percent_caps.py` and its reference-APK integration test.
- Status: **Runtime pending** — build/inspector checks pass; device validation still required
  (3 / 7 / 11 HP Lv9 gems, plus the Summer Swimsuit Defense saturation).

#### 77. `equipment_flat_rebalance` — Equipment Set Flat-Attribute Rebalance (`03.18`)

- Implementation: [`core/equipment_flat_rebalance.py`](../core/equipment_flat_rebalance.py);
  `prepare_equipment_flat_rebalance_assets()` is dispatched from `core/apk_tooling.py` and verified by
  `inspect_equipment_flat_rebalance_assets()` through the asset-only inspector specs.
- Datatable-only feature for issue #21 (the inventory published on the issue is
  [FLAT_REBALANCE_EQUIPMENT_SETS.md](FLAT_REBALANCE_EQUIPMENT_SETS.md)). No native code, server table,
  DEX byte or code cave is involved.
- Rule: `new = ceil(current × multiplier × star factor / step) × step` in display units, with flat rows only (`_effectValueType` 1 raw and 4
  = ×10,000 points; percentage rows such as `APUpRate` 58 and `FinalDamageUpByRateBuff` 68 stay out).
  Multipliers: Attack ×25 (`APUpConst` 17, `APUpWithMovingConstBuff` 43, `APUpWithMovingConstUtility` 74,
  `StatUp` attack), HP ×28 (`HPUpConst` 26, `StatUp` HP), Defense ×2 (`DRUpConst` 23, `StatUp` defense),
  Crit rate ×2 (`CRUpConst` 15, `CRUpConstUtility` 70, `CRUpWithMovingConstBuff` 114, `StatUp` crit),
  Dodge ×2 (`DGRUpConst` 29, `StatUp` dodge), Hit rate ×1.5 (`HRUpConst` 80, `HRUpConstUtility` 81),
  MP ×3 (`MPUpConst` 88), MP regen ×3 (`MotRecover` 47, `StatUp` MP recovery), Final Skill Power ×50
  (`FinalDamageUpBuff` 69, the flat family only).
- Rounding: every patched value and stacking cap is rounded up after the multiplier × star factor in
  display units to the next multiple of 50, except Flat MP (`MPUpConst` 88) and MP regen (`MotRecover`
  47 and `StatUp` MP recovery, `_parameterKind` 1), which round up to the next multiple of 10
  (for example Born Assassin 2pc 11,887.50 -> 11,900; Primitive Vital Force 2pc 4,687.50 -> 4,700
  and cap 46,875 -> 46,900; Blue Moonlight Season 3pc 5,943.75 -> 5,950; Battle Priest 3pc MP
  56.25 -> 60; Witch's Tool 2pc MP regen 14.40 -> 20; Mantra of Awakening 2pc MP 9 -> 10 and cap 90).
  Standard attributes below 50 therefore step up to 50/100 (for example Hit rate 3★ rows); two 3★ Hit
  rows (200 and 300 stock) round back to their stock value.
- Star factor from the piece `_secretegrade` (issue #15 rule): 3★ and 4★ 0.60, 5★ 0.75, 6★ 1.00;
  Platinum and Soul Gear carry no tier and stay at 1.00.
- Scope: **378 rows in 266 sets** of all eight localized `skilleffecttable*.unity3d`, plus the **32**
  stacking caps (`_maxParameterValue`, the "(up to …)" text) which scale with their row.
- Shared rows: five effects are used by sets of different star tiers, so the stock row keeps the 6★
  value and the lower-tier set gets a clone (`161026100`-`161026104`): `156241968` and `156241969`
  (Shadow Ruler 5★ vs Nature's Wrath / White Snake Vengeance / Little Medic 6★), `156274690` and
  `156274691` (Spirited Officer / Lucid Officer 3★ vs Christmas Wonder 6★) and `158928897`
  (Dimension Conqueror 4★ vs Nature's Wrath 6★). The eight `skilldata*.unity3d` bundles repoint
  `12603440`, `12603441`, `12605698`, `12605699` and `12583040`, and the 6★ bindings (`12603664`,
  `12603543`, `12603666`, `12603525`, `12603526`, `12603657`) are asserted untouched.
- Text: every other set tooltip reads the number through the `{0}` placeholder and needs no edit. Two
  descriptions hardcode the cap and are rewritten: `12587074` (Primitive Vital Force, "up to
  1,000/2500" -> 46,900) and `12597286` (Irresistible Power, stale "3,200" -> 2,000).
- Left untouched by this rule: `154145088` (Hail to the Lord! 3pc Attack) and `155193478` (Peace of
  Mind 2pc Defense), which feature `03.17` owns with its own hand-tuned targets (8,000 Attack and
  the ignore-defense row), and `156274756` (Echo Assassin 2pc — the localized copies disagree, 0.1515 in
  base/chinese/english/japanese/vietnamese vs 1500 in german/spanish/thai, and the tooltip hardcodes
  1500), equipment base stats (`equiptable*`), random options (`randoptiontable*`) and percentage rows.
- German, Spanish and Thai ship without three of the rows and Vietnamese without eight; those
  absences are asserted instead of required. All sixteen bundles are re-encrypted with the original
  key/IV using `packer="original"` and round-trip checked; free-ID audit and idempotence are covered by
  `tests/test_equipment_flat_rebalance.py` and its reference-APK integration test.
- Status: **Runtime pending** — build/inspector checks pass; device validation still required (set
  3pc values, the 2-set stacking caps and one shared-row set per tier). The rounding
  (base 50; base 10 for Flat MP and MP regen) was added for the 2.5.73 release after the 2.5.72
  device validation run.

#### 78. `equipment_mastery_counter_rebalance` — Equipment Mastery & Counter-Attack Flat Rebalance (`03.19`)

- Implementation: [`core/equipment_mastery_counter_rebalance.py`](../core/equipment_mastery_counter_rebalance.py);
  `prepare_equipment_mastery_counter_rebalance_assets()` is dispatched from `core/apk_tooling.py` and
  verified by `inspect_equipment_mastery_counter_rebalance_assets()` through the asset-only inspector
  specs.
- Datatable-only feature for issue #23 (the inventory published on the issue is
  [FLAT_REBALANCE_MASTERY_COUNTER.md](FLAT_REBALANCE_MASTERY_COUNTER.md)). No native code, server table,
  DEX byte or code cave is involved.
- Rule: `new = ceil(current × 2 × star factor / 50) × 50` in display units. Families: Mastery
  (`_skillEffectType` 90), Counter-attack rate (83) and Counter-attack damage (85); all 27 rows are
  `_effectValueType` 4 (×10,000 points) and `_parameterKind` 255. Star factor from issue #15: 3★/4★ 0.60,
  5★ 0.75, 6★ 1.00; Platinum and Soul Gear (no tier) 1.00. The ×2 multiplier matches the Defense / Crit
  rate / Dodge tier of issue #21. The two percentage Counter-attack damage rows (Iron Fist from the East
  3pc 40%, Outer Space! 2pc 50%, `_effectValueType` 2) stay stock.
- Scope: **27 rows in 19 sets** across all eight localized `skilleffecttable*.unity3d` bundles, plus one
  stacking cap (`152047652` Super Ranger: Yellow 3pc Mastery, `_maxParameterValue` 1,000 -> 1,500).
  Row `152047700` is shared by three 6★ sets (Iron Fist from the East 2pc, Lady's Luck 3pc, Alluring
  Sorceress 3pc); because they share the same tier, one value serves all three and no clones or skill
  repoints are needed. Every locale ships all 27 rows with identical values, and no row is referenced by
  a non-set (monster/boss) skill.
- Tooltips read the values through `{0}`; no localized text needs editing (the Oblivious Past 3pc
  Counter-rate penalty is not shown in its tooltip).
- All eight bundles are re-encrypted with the original key/IV using `packer="original"` and round-trip
  checked; idempotence and the reference-APK round trip are covered by
  `tests/test_equipment_mastery_counter_rebalance.py` and its reference-APK integration test.
- Status: **Runtime pending** — build/inspector checks pass; device validation still required (one row
  per affected tier, the shared 6★ row and the Mastery cap).

#### 79. `set_ticket_completion` — Set Selection Ticket Completion (`03.20`)

- Implementation: [`core/set_ticket_completion.py`](../core/set_ticket_completion.py);
  `prepare_set_ticket_completion_assets()` is dispatched from `core/apk_tooling.py` after the
  per-entry asset pass (so it composes with `03.10`'s Sacred Lands rows) and is verified by
  `inspect_set_ticket_completion_assets()` through the asset-only inspector specs.
- Datatable-only feature for issues #19/#26; the inventory and icon rule are in
  [SET_TICKET_COMPLETION.md](SET_TICKET_COMPLETION.md).
- Code namespace: the set-ticket lists (`10001`-`10006`, `10010`, `10011`, `10013`) store the set
  group id as **BCD-hex** (`5005` -> `0x5005` = 20485); piece lists (`10007`-`10009`, `10012`) use
  direct equipment ids. The inspection resolves all 13 lists against `setitemtable`/`equiptable`.
- Audit: the 105 named sets without a known acquisition source split into 24 standard sets
  (11 ★4, 13 ★5, 2 ★6) and 81 hero-exclusive sets (1 ★4, 11 ★5, 69 ★6, `_setPreconditionid == 101`).
  Issue #26's icon-art rule removes four standard cut-content groups (`1106`, `2107`, `3119`,
  `4801`); the all-shop rule removes `1504` Here Comes the Super Rookie! (sold in the Gemstone
  Shop); the three sets with no shop row at all (`4107`, `5141`, `5142`) moved into this default
  scope, leaving **27 standard** sets. The stock ticket lists contain no precondition-101 rows.
- Scope: the 27 standard groups are added to both matching ticket lists (event and regular):
  `10001`/`10004` for ★4, `10002`/`10005` for ★5 and `10003`/`10006` for ★6 — **54 new rows**
  in `equipselectlist.unity3d`, appended in group-id order; existing rows are preserved. `3118`
  Take Care of Summer stays in scope because its stock Event Shop summer rows are replaced by
  feature `02.12` Gemstones. The six remaining hero-exclusive sets are added only by opt-in
  feature `03.22` (see §81), which is excluded from `--all`. Retired ID `03.25` is never reused.
- The bootstrapped `equipselectlist.unity3d` critical hash is recomputed by the existing
  `ResourceContract` path and written to the DEX; no dedicated DEX byte edit is required.
- `Sacred Lands` (4028) is not listed: feature `03.10` and the server rotation already cover it.
  The one ★3 set and the no-tier (Platinum / Soul Gear) groups are out of scope. Event shops and
  achievements are still unmapped, so the audit is a floor for those sources. Server-side summon
  pools are extended separately by feature `03.23` (§82), including the three remaining non-hero
  ★6 rotation sets; the 69 audited missing ★6 sets are hero-exclusive and stay out of both the
  tickets and the rotation.
- Equipment Book visibility is handled separately by feature `03.21`; the server `equip_books`
  list is only the per-player ownership history, not the book catalogue. See §80.
- Tests: `tests/test_set_ticket_completion.py` (unit tests + reference-APK round-trip and
  icon-art checks). Status: **Runtime pending** — build/inspector checks pass; device validation
  still required (one ★4 and one ★5 standard set selected from each tier and full set grant;
  hero-exclusive and book validation are covered under §81 and §80).

#### 80. `equipment_book_all_sets` — Equipment Book Hidden-Set Visibility (`03.21`)

- Implementation: [`core/equipment_book_visibility.py`](../core/equipment_book_visibility.py);
  `prepare_equipment_book_visibility_assets()` is dispatched from `core/apk_tooling.py` and verified
  by `inspect_equipment_book_visibility_assets()` through the asset-only inspector specs.
- The Equipment Book UI is populated from client tables and hides a set when its row in
  `equiphidetable.unity3d` has `_collection = 1` (`GameRule.isHideEquipmentSet`). The reference
  table has 74 set rows (BCD set codes in `_equipId`, `_type = 1`, `_loading = 1`) and 10 rows with
  `_collection = 1`: `4358` (1106 Survival of the Fittest), `8455` (2107 Archangel's Light),
  `12569` (3119 Soul of the Wasteland), `12616` (3148 Black Snake's Hunting), `14337` (3801
  Warrior's Mindset), `16393` (4009 Undaunted Fighter), `16648` (4108 Essentials of Rest), `16659`
  (4113 Peace of Mind), `18433` (4801 unnamed) and `20496` (5010 Raboff's Great Strategy).
- Issue #26 cut-content rule: `1106`, `2107`, `3119`, `3148` and `4801` have no icon bundle for any
  item and **stay hidden** (`_collection = 1`). The feature clears `_collection` to 0 only on the
  five icon-bearing hidden sets (`3801`, `4009`, `4108`, `4113`, `5010`), preserving `_type`,
  `_loading`, row order and every other row. The inspector fails closed if an icon-less row is
  un-hidden. The full inventory is [EQUIPMENT_BOOK_HIDDEN_SETS.md](EQUIPMENT_BOOK_HIDDEN_SETS.md).
- No server change is needed; the server `equip_books` list is the per-player ownership history,
  not the master catalogue. `equiphidetable.unity3d` is not one of the three DEX critical-hash
  files; the normal resource contract still records the rewritten archive. Tests:
  `tests/test_equipment_book_visibility.py` (unit + reference-APK round-trip) plus the shared
  icon-art test in `tests/test_set_ticket_completion.py`. Status: **Runtime pending** — build and
  inspector checks pass; device validation still required to confirm the five visible sets appear
  in the in-game book.

#### 81. `hero_exclusive_set_tickets` — Hero-Exclusive Set Ticket Completion (`03.22`)

- Implementation: [`core/hero_exclusive_set_tickets.py`](../core/hero_exclusive_set_tickets.py);
  `prepare_hero_exclusive_set_tickets_assets()` is dispatched from `core/apk_tooling.py` after
  the 03.20 preparation (composing with its `existing_replacements`) and is verified by
  `inspect_hero_exclusive_set_tickets_assets()` through the asset-only inspector specs.
- Scope: the all-shop rule narrows the opt-in hero-exclusive scope to **6 icon-bearing sets with
  no Premium Shop or other shop source**: `2105` (★4); `3504`/`3505`/`3507`/`3521`/`3522`
  (★5). The three sets with no shop row at all (`4107`, `5141`, `5142`) already moved into the
  default `03.20` scope, leaving 6 hero-exclusive sets here. Hero-exclusive means
  `setitemtable._setPreconditionid == 101`, with texts such as "Ildo only" or "Taehwa only".
  `3148` has no icon art; `4106` is ★3 and has no ★3 ticket tier; the other hero-exclusive
  groups keep their Premium Shop, Gemstone Shop or coin-shop source.
- Adds the six groups to the matching set-selection ticket lists (`10001`/`10004` for ★4,
  `10002`/`10005` for ★5) as BCD-hex group codes: **12 new rows** on top of the 03.20 rows when
  both features are enabled. Existing rows and row order are preserved.
- **Opt-in:** the CLI flag `--hero-exclusive-set-tickets` is not OR-ed with `--all`; the GUI toggle
  `var_hero_exclusive_set_tickets` defaults to off. This preserves the stock ticket lists, which
  contain no precondition-101 rows. The feature can be combined with `--all` explicitly.
- No server change; the DEX `equipselectlist` critical-hash contract follows the resource archive.
  Tests: `tests/test_hero_exclusive_set_tickets.py` (unit, CLI `--all` exclusion, reference-APK
  round-trip and 03.20+03.22 composition). Status: **Runtime pending** — build/inspector checks
  pass; device validation still required (one hero-exclusive set per tier selected from the
  matching ticket list).

#### 82. `summon_pool_completion` — Server Summon Pool Completion (`03.23`, issue #24)

- Implementation: [`core/summon_pool_completion.py`](../core/summon_pool_completion.py); native
  SO-only feature included in `--all` (`--summon-pool-completion`), verified by
  `inspect_summon_pool_completion()` and the `summon_pool_completion` report.
- The stock pools are static `FwtSummonPoolRow` tables (40 bytes/row: weight, category, rotation,
  special flag and three equip-code pointers) copied into the static normal (144-row) and bonus
  (84-row) vectors by `grant_set_equip_summon_json` (`0x9A6918`). Two hooks immediately after
  those vector constructors (`0x9A6A28` bonus branch, `0x9A6FFC` normal prologue) enter a shared
  append routine that allocates a larger buffer, copies the stock rows, appends the new rows and
  updates the vector object. Code cave `0xB3C220..0xB3C638` (`parseQualifiedType`), data cave
  `0xB3D5E0..0xB3D9FC` (free tail of `FunctionType::printRight`).
- Scope: **24 missing non-hero icon-bearing sets** (7 ★4: `2501`, `2504`, `2505`, `3508`,
  `4503`, `5503`, `5504`; 17 ★5: `1502`, `1503`, `1505`, `1506`, `1507`, `2106`, `2503`, `3118`,
  `3501`, `3503`, `3801`, `4009`, `4108`, `4502`, `4504`, `5107`, `5502`) in both pools,
  plus **3 non-hero ★6 sets** missing from the rotation (`5505` Oblivious Past, `5506` Progressive
  Present, `5507` Changing Future). Every precondition-101 hero-exclusive set, the five
  icon-less cut sets and the Gemstone Shop set `1504` Here Comes the Super Rookie! are excluded.
  The rotation is pair-based: 58 stock pairs become 60 with `(5505, 5506)` and `(5507, 5505)`;
  all existing pairs are preserved and `5505` occupies one extra slot. The 69 audited missing ★6
  sets are all hero-exclusive and stay out.
- Rotation hook: the `fwt_six_star_rotation_pairs` PLT stub at `0xB46160` (`adrp x16, #0xBE3000`)
  is replaced by a branch to the wrapper at `0xB3C3E4`. The wrapper calls the unmodified stock
  function at `0xA82678`, copies its 58-pair result into a 60-pair allocation, appends the two
  pairs (32 B at `0xB3C5C0`) and returns the enlarged vector. All callers use this PLT stub;
  there are no direct calls to `0xA82678`.
- Data cave: 24 x 16-byte descriptors (`<3 signed code-string deltas from the data cave>`,
  category) followed by two 24 x 4-byte weight arrays. Equip-code strings already exist in
  `.rodata`; `ldrsw` resolves their ASLR-relative addresses at runtime, so no new relocations or
  ELF size changes are needed.
- Weights: each category's current total (stock or the 70/20/10 / 50/30/20 profile) is preserved;
  existing rows are scaled proportionally and the 24 new rows receive the average share. Running
  `apply_summon_rates()` after the hook includes the appended rows, so a second full pass is a
  no-op and combined totals remain exactly 500,000/300,000/200,000 (or 700,000/200,000/100,000).
- Inspector: `expected_feature_keys()` maps `summon_pool_completion`; `inspect_native_so()` adds
  the appended weights to the summon-rate totals and checks both pool hook branches, the rotation
  PLT hook, the cave code/descriptors, the pair data and all 48 positive appended weights.
- CLI/GUI/catalog: `--summon-pool-completion`, `var_summon_pool_completion` (default on, in
  `--all`), feature ID `03.23`. Tests: `tests/test_summon_pool_completion.py` (scope, cave
  emulation via Unicorn, reference-APK appends, weight totals, profile composition/idempotence and
  icon/hero/star audit). Status: **Runtime pending** — device validation still required (a ★4,
  a ★5, a legacy ★5 and one of the new ★6 rotation sets must be pulled from normal and bonus
  summons).


#### 83. `three_star_set_ticket` — ★3 Set Selection Ticket (`03.26`)

> **Withdrawn in 2.5.75.** Feature `03.27` (Equipment Maze: equipment only, full tier pools) made
> the ★3 tier obtainable, so the ticket was taken out of `--all` and then out of the build
> entirely: the Friendship Point row `69960` keeps its stock 200 Soul Stones, package
> `100511`'s component row `490004` keeps the ★4 ticket (`10004`) and the ★3 list `10014`
> plus its description rows are no longer written.  Two facts killed it: the server
> whitelist never listed `10014` (every claim failed, see `#### 85`), and
> `selector_quality("10014")` falls through to quality 1 instead of the ★3 quality 2.

- Implementation: removed in `2.5.75` (`core/three_star_set_ticket.py` no longer exists; see
  [`CHANGELOG.md`](../CHANGELOG.md) for the withdrawal record). The attempt was abandoned because the
  server whitelist never listed `10014` and the client selector resolved it as quality 1; the ID is
  retired and never reused.
- Missing tier: the stock ticket tiers start at ★4 (`equipselectdata` lists `10001`-`10006`, piece
  tickets `10007`-`10009`, ToD/Noblesse `10010`-`10013`); the 47 **★3** groups
  (`equiptable._secretegrade == 0`) had no ticket list at all. Scope is every ★3 group with icon art
  (all 47 do), including the hero-exclusive `4106` Black Dragon's Armament III (Thanatos only, the
  last source-less group of the issue #26 audit).
- Client tables: list **`10014`** gets 47 rows in `equipselectlist.unity3d`, inserted with
  `_insert_ticket_row` so the list is stored in descending slot blocks (V 9 rows, IV 10, III 9, II 9,
  I 10) exactly like the stock ticket lists; `equipselectdata.unity3d` and
  `equipselectdataenglish.unity3d` each gain the list `10014` description row (`_equipSelectType` 1,
  `_iconImage` `15#UI_75_5000_4`, title/desc in Korean and English respectively). The slot tiers are
  read from `equiptable.unity3d` at patch time (`load_set_slot_map`), never hardcoded.
- Shop offer: the catalog contains no live ticket product (every `item_category` 50 row sits inside a
  package with all prices `-1`) and rows cannot be added or resized, so a **listed** row is hijacked:
  the **Friendship Point** offer that sold 200 Soul Stones for 100 friendship points — row `69960`
  (idx `432480`, `shop_kind` 6, `tab_id` 1305, `display_order` `"11"`, `item_count` 200,
  `item_category` 17, `item_code` `"150001"`, `price_friendship_point` 1000 — the client shows it
  divided by ten, i.e. **100 FP**, and `limit_type`/`limit_max` 255 = unlimited). It becomes
  a `shop_kind` 7 **package** offer: `package_code` `"100511"`, `item_category` 255, `item_code` `"-1"`,
  `item_count` 1, `shop_name` `★3` ×5 and `display_image` `15#UI_75_5000_4`; tab, display order and limit
  stay, and
  `price_friendship_point` is pinned to 100 (the always-on 90% campaign-shop discount
  (`02.04`) cuts the stock 1000 to 100 before this patch runs; the client renders the field as it
  is, so 100 is what the Soul Stone cost on screen. The record is 778 bytes before and after (5 bytes of padding inside the JSON object), so the
  compiled catalog keeps its exact length.
- **Why a package**: a direct (`shop_kind` 6) row with `item_category` 50 was accepted by the client
  and charged the currency ("ticket acquired") but granted **nothing** — no mail, no inventory item. The
  proven delivery path is the package one (`append_named_package_reward_mails_json`, used by every
  pack), so the offer becomes a package pointing at `100511`, whose single component row `490004`
  (only product: the inactive pre-registration reward `71123`) is rewritten from the ★4 set ticket into
  the ★3 one: `item_code` `"10004"` -> `"10014"` and `shop_name` `★4 세트 선택권` -> `★3 세트 선택권`
  (both 21 bytes). The component row exists in both shop payloads, so three records are rewritten in
  total (`EXPECTED_PATCH_COUNTS["three_star_set_ticket"] = 3`).
- **Why the label is `★3`**: that row's name is only 12 bytes per language slot, the ticket icon costs
  15 and the `package_code` 6, so `★3 Set Selection Ticket` (25 bytes) cannot fit. The description
  stays `-1`, like every other row in that tab; the full name is still used in the ticket window
  (`equipselectdataenglish._title`).
- **Why not the scroll row**: the first 2.5.75 build hijacked the duplicate Slot III Equipment Summon
  Scroll offer `41302`; it carries `tab_id` `-1` and the shop window only lists rows whose `tab_id` is
  a real `shoplisttable` id (1,859 stock rows share that hidden state), so no tab ever showed it.
- Package repoint: package `100018` (idx `18`, content `["10033","60009","41302","41302","41302"]`,
  used only by the inactive Christmas package 3 offer `70018`) has its three content slots repointed
  to `40302` in the same pass, so no pack changes what it grants. `EXPECTED_PATCH_COUNTS` carries
  `"three_star_set_ticket": 3` (one offer row plus the two copies of the package row in the `.rodata`
  catalog); the option is listed in `IDEMPOTENT_PATCHES` and added to the
  `english_localization` `check_expected` exclusion list (the rewritten row has no Hangul, so the
  English catalog pass skips two arrays it used to translate).
- The offer keeps the stock sell window (no date field is touched here): the always-on
  `event_shop_always_open` pass (`08.13`, §72) already moves the catalog period to `2099-12-31`.
- Tests: `tests/test_three_star_set_ticket.py` (47-group scope, BCD-hex codes, slot-block order,
  description rows in both locales, byte budget of the shop row, package repoint, idempotence and the
  reference `.so` stock/patched classification). Status: **Runtime pending** — build and inspector
  checks pass; device validation still required (the offer must appear in the shop, the purchase must
  deliver the `★3 세트 선택권` item, and the ticket window must list the 47 ★3 sets with working
  paging).

#### 84. `equipment_maze_drops` — Equipment Maze Drops: Equipment Only (`03.27`)

- Implementation: [`core/equipment_maze_drops.py`](../core/equipment_maze_drops.py);
  `apply_equipment_maze_drops()` rewrites the ten **Equipment Maze** stage rows (786-795) and the
  embedded `equipreward` weight tables 47-56, `inspect_equipment_maze_drops()` verifies both halves,
  and `tools/gen_equipment_maze_pool.py` renders/re-checks the baked pool from the client datatables.
- Scope: the ten **Equipment Maze** dungeons 1-10 (`dungeonreward` rows 786-795, room ids
  7409680..7409920, `_rewardEquipTable` 47..56, `_rewardItemChance` 750, `_rewardEquipChance` 150).
  The stage row is 35 ints at `0x71D900` (140 bytes): item weight at index 26, equip weight at
  index 10, equip table at index 11. The ten rows get `-1` / `1000`; the number of reward slots
  (`5 - score_type`) is untouched.
- Tier pools: floor pairs share a star tier (47/48 ★1, 49/50 ★2, 51/52 ★3, 53/54 ★4, 55/56 ★5) and
  each of the two tables of a tier carries the whole tier: ★1 90 pieces (45 common + 45 Platinum),
  ★2 90, ★3 780, ★4 855, ★5 990 — 2,805 pieces, 5,610 `equipreward` rows. Common gear
  (`_secretegrade` 255, `_setgroupid` -1) is starred by `_equipGrade`; the Platinum line and set
  pieces are starred `_secretegrade + 3`. Excluded: the 85 hero-exclusive set groups
  (`setitemtable._setPreconditionid == 101`), the rule 03.20/03.22 use.
- Quality weights: 46,303 / 1,933 / 97 / 13 / 7 (the proportions the stock maze tables use for
  qualities 1-3, extended to all five). `_quality` is bits 8..11 of `_equipId` on all 5,865
  `equiptable` rows (`quality_from_code()`), so `MAZE_POOL_CODES` stores bare codes.
- Row budget: the pool needs no extra slot. `dungeonreward` starts with 25 referenced weight tables
  (810 rows) and the server's embedded shop rows, runtime shop weights 7/12 and alchemy tables
  102-111 add more protected rows; after excluding every table referenced by server data or code,
  7,038 rows remain free. The pool takes 5,610 of them, keeps the maze tables' own rows first and
  leaves every other protected table byte-identical (including Tower of Dawn shop weights 33..41).
  Measured on the reference library: 5,620 changes (10 stage rows + 5,610 pool rows), second pass 0,
  `inspect_equipment_maze_drops()` True, 0 rows changed outside the maze tables.
- Wiring: `PatchOptions.equipment_maze_drops`, `--equipment-maze-drops`, `--all` includes it,
  `EXPECTED_PATCH_COUNTS["equipment_maze_drops"] = 5620`, `IDEMPOTENT_PATCHES`, the `inspect_native_so`
  block and `expected_feature_keys` entry, GUI catalog row `03.27`. `no_equip_drops` keeps its
  `EQUIP_DROP_EXEMPT_STAGES` exemption for these ten rows, so both options combine.
- Tests: `tests/test_equipment_maze_drops.py` (tier mapping, hero-exclusive exclusion, baked pool
  shape and digest against the client datatables, reference-library apply/idempotence, options +
  inspector + expected keys, and the `01.03` + `03.27` combination). Status: **Runtime pending** —
  build and inspector checks pass; device validation still required (a clear of Equipment Maze 1-1
  and of a ★5 floor must drop equipment only, and the drops must cover the tier's full pool).

#### 85. `set_ticket_whitelist` — Set Tickets Redeem Every Listed Set (`03.28`)

- Implementation: `apply_set_ticket_whitelist()` in `core/core_patches.py` (single-site patch,
  `SET_TICKET_WHITELIST_SITE = 0xA3FB60`).
- Root cause found on device: claiming a select-type mail (`item_type` 50) calls
  `fwt_equip_select_entry_enabled(ticket_id, selection)` (`0xA3FB60`, reached through the PLT stub
  `0xB46D30` → GOT `0xBDDC50`) before granting anything.  The helper is a **compiled whitelist**: an
  `if (ticket_id == "10001") return selection == "1005" || ...` chain per stock ticket
  (`10001`..`10013`) generated in `fwt_equip_select_rules.generated.hpp` from the stock ticket rows.
  Every set `03.20`/`03.22` add to a list is absent from it, so the claim of exactly those sets
  answered `ReadMailFailure::invalid_selection` while sets the player already owned passed.  The ★3
  list `10014` was absent from the whitelist altogether (and `selector_quality` would have granted
  quality 1 instead of 2: `10001`/`10004`/`10007` → 3, `10002`/`10005`/`10008` → 4,
  `10003`/`10006`/`10009`-`10013` → 5, everything else → 1).
- Patch: replace the prologue `stp x29, x30, [sp, #-0x20]! ; stp x20, x19, [sp, #0x10]`
  (`fd7bbea9f44f01a9`) with `mov w0, #1 ; ret` (`20008052c0035fd6`).  The client list becomes
  authoritative; the grant side is unchanged — `selector_group_equipment_codes` still expands the
  group (every `equiptable` group, five qualities, `fwt_selector_groups.generated.hpp`) and a
  selection that does not expand still ends in `invalid_selection`, so no item can be invented.
- Wiring: permanent (no `PatchOptions` field, CLI flag or GUI toggle); applied unconditionally in
  every build.  `EXPECTED_PATCH_COUNTS["set_ticket_whitelist"] = 1`, `IDEMPOTENT_PATCHES`,
  `core/permanent_features.py`, an `inspect_native_so` block plus the always-on inspector entry and
  the GUI catalog row `03.28`.
- Tests: `tests/test_set_ticket_whitelist.py` (site constants, the stock whitelist checked against
  `source/libfwt_local_server_v1574_source.zip` proving the added groups are missing while the stock
  rows are present, reference-library apply/idempotence, options + inspector + expected keys).
  Status: **Runtime pending** — build and inspector checks pass; device validation still required
  (claim a ★4 ticket set that has no other source, e.g. `2501`, and a ★5 one, e.g. `3504`).

#### 86. `alchemy_points_half` — Alchemy Recycle Points Halved (`03.29`)

- Implementation: [`core/alchemy_points_half.py`](../core/alchemy_points_half.py);
  `apply_alchemy_points_half()` halve both point tables, `inspect_alchemy_points_half()` verifies
  them.
- Why: recycling (`EQUIPMENT_DISASSEMBLE`) turns each item into alchemy points of item
  `1114112 + grade` — `kBase[grade][quality]` plus the set-piece `kBonus` — and `03.01`
  (`recycle_six_star`) makes every reward a 6★ piece, so eight recycled 6★ pieces came back as
  about five.  Nothing had touched the points: `kBase` gives a ★6 quality-5 piece 1,463 points
  against a `kMaxPoint[5]` threshold of 2,362 (one reward per 1.6 pieces), the badge bar
  `kMaxCount[5]` = 12 adds a set reward every twelfth, and `kAlchemyPresentationRewardLimit` = 5
  caps one request at five rewards.
- Patch: both tables are `static constexpr` data in `.rodata`, floor-halved in place — `kBase`
  `0x674E48` (36 int64) and `kBonus` `0x674F68` (144 int64); 125 of the 180 slots change, zeros
  stay zero.  A ★6 quality-5 piece now gives 731 points → the same 8× 6★ batch yields ~2 rewards
  instead of ~5.  `kMaxPoint` `0x675558`, `kMaxCount` `0x675588` and the reward weights are
  untouched.
- Wiring: `PatchOptions.alchemy_points_half`, CLI `--alchemy-points-half`, `--all` includes it,
  `EXPECTED_PATCH_COUNTS["alchemy_points_half"] = 125`, `IDEMPOTENT_PATCHES`, an `inspect_native_so`
  block plus `expected_feature_keys` entry and the GUI catalog row `03.29`.
- Tests: `tests/test_alchemy_points_half.py` (table shape, halved values, thresholds untouched,
  reference-library apply/idempotence, options + inspector + expected keys).  Status: **Runtime
  pending** — recycling a batch of 6★ pieces on device must return about half the pieces.

#### 89. `fast_inventory_expansion` — Fast Inventory Expansion (`03.30`)

- Implementation: [`core/fast_inventory_expansion.py`](../core/fast_inventory_expansion.py);
  `apply_fast_inventory_expansion()` rewrites six validated instruction blocks and
  `inspect_fast_inventory_expansion()` verifies them.
- Patch (stock `libfwt_local_server.so`, no code cave):
  - `0x88C4C4` (inside `inventory_expansion_next_capacity`) replaces the 5-slot
    divisor/multiply arithmetic with `min(100 * max(buy_count, 1), remaining)` slots.
  - `0x7EEBDC` changes both Rune price immediates from 40/50 to 100 crystals.
  - `0x7F470C` changes the successful Rune next-capacity calculation from
    `100 + stage * 10` to the stock 200 cap.
  - `0x7EFB64` changes the Friend price from `stage * 5` to 100 crystals.
  - `0x7F5CFC` changes the Friend capacity from the stock +5 computation to
    `min(current + 100, 500)`.
  - `0x7EFB1C` NOPs the Friend expected-code equality branch. The stock helper jumps to
    the repeatable `160010` once capacity reaches 95, while the client's +100
    progression requests `160002`, `160003`, ...; stage validation, the single-purchase
    check, the non-empty-expected check and the 500 cap remain.
- Caps stay stock: Equipment 1,000, Monster 600, Rune 200, Friend 500. The stock shop-list
  generator already contains the complete expansion table (100 Equipment, 100 Monster,
  10 Rune and 10 Friend rows), so no table or code-cave change is required.
- Client UI: this is a server-side change only. The stock client's expansion labels and
  static ShopData price fields are not rewritten; the server deducts 100 crystals per
  purchase. This matches the private 03.30 server-side purchase behavior.
- Wiring: `PatchOptions.fast_inventory_expansion`, CLI `--fast-inventory-expansion`,
  `--all` includes it, GUI default on, `EXPECTED_PATCH_COUNTS["fast_inventory_expansion"] = 6`,
  `IDEMPOTENT_PATCHES`, an `inspect_native_so` block plus `expected_feature_keys` entry and
  the GUI catalog row `03.30`.
- Tests: `tests/test_fast_inventory_expansion.py` (Keystone assembly, stock cap table,
  Unicorn block semantics, CLI/`--all`, reference apply/idempotence, inspector and
  invalid-site atomicity). Status: **Build/inspector validated; device validation pending**
  — build and inspect an APK, buy each expansion once and check +100 slots for 100 crystals
  up to the caps, and verify all five Friend purchases reach 500.


## 87. 2.5.75 — ticket slot-block ordering and the opt-in ToD rotation (03.24)

- `03.20`/`03.22` insert rows with `_insert_ticket_row` so `equipselectlist` keeps its
  descending `_equipGrade` blocks; `load_set_slot_map` reads the slot tier from
  `equiptable.unity3d` (`_setgroupid` -> `_equipGrade`); `slot_blocks_are_descending`
  is enforced in `prepare_set_ticket_completion_assets`,
  `prepare_hero_exclusive_set_tickets_assets`, `inspect_set_ticket_completion_assets`
  and `inspect_hero_exclusive_set_tickets_assets`.
- `core/summon_pool_completion.py` gained `include_rotation` (default `True`) across
  `build_code_fragments`, `_expected_hooks`, `summon_pool_completion_active`,
  `apply_summon_pool_completion` and `inspect_summon_pool_completion`. With the flag
  off, `apply_*` returns 2 instead of 3 and leaves `ROTATION_PLT_STUB` untouched
  (`ROTATION_WRAPPER_VADDR`/`ROTATION_PAIR_DATA_VADDR` stay unused inside the same cave).
- New option `PatchOptions.tod_hell_six_star_sets` (feature `03.24`,
  `--tod-hell-six-star-sets`, not part of `--all`), validated to require
  `summon_pool_completion`. `EXPECTED_PATCH_COUNTS` now carries
  `"summon_pool_completion": 2` and `"tod_hell_six_star_sets": 1`; both are listed in
  `IDEMPOTENT_PATCHES`.
- Scope table changes: `MISSING_SETS_BY_STAR` 24 -> 27 sets (54 rows) and
  `HERO_EXCLUSIVE_SETS_BY_STAR` 9 -> 6 sets.


## 88. 2.5.75 — the ★3 set selection ticket (`03.26`)

- New module `core/three_star_set_ticket.py`: `prepare_three_star_set_ticket_assets()` adds list
  `10014` (47 ★3 set groups, BCD-hex codes, descending slot blocks via `_insert_ticket_row`) and
  the two description rows; `apply_three_star_set_ticket_shop()` sells the ticket in the
  **Friendship Point** shop — the 200 Soul Stone row `69960` becomes a `shop_kind` 7 package offer
  (`100511`, 100 friendship points, unlimited) and the two copies of package `100511`'s component
  row `490004` move from the ★4 ticket to the ★3 one (`item_code` `"10014"`) — three records in
  total, byte length preserved, delivered by mail.  (The first 2.5.75 build hijacked the duplicate
  Slot III Equipment Summon Scroll offer `41302` instead; it carries `tab_id` `-1`, so no shop tab
  ever listed it — see `#### 83`.)  `inspect_three_star_set_ticket_assets()` /
  `inspect_three_star_set_ticket_shop()` verify both halves.
- Wiring: `PatchOptions.three_star_set_ticket`, CLI `--set-three-star-ticket`,
  `--all` includes it, `EXPECTED_PATCH_COUNTS["three_star_set_ticket"] = 3`,
  `IDEMPOTENT_PATCHES`, the `english_localization` `check_expected` exclusion list,
  `expected_datatables` (three bundles), `needs_resource_archive_patch`, the mixed
  `.so`+assets inspector entry and the GUI catalog row `03.26`.
- Version files: `core/version.py`, `pyproject.toml`, the README version line and the
  `FEATURE_CATALOG.md` header were all brought to `2.5.75` (the first 2.5.75 build left
  `pyproject.toml` and the README on 2.5.74).
- Shop expiry: an earlier note in this release claimed the catalog expires after 2026. That was
  wrong — the always-on `event_shop_always_open` (`08.13`, §72) already rewrites the 4,409
  `start_date` and 4,356 `end_date` copies of the stock period to `2000-01-01` / `2099-12-31`. The
  audit that found the mistake also found **39 copies it did not cover** (35 `expire_date` rows in
  the `mail_count_list` payloads and 4 bare timestamp copies); the same always-on pass now sweeps
  them, 8,765 -> 8,804 replacements. The ★3 ticket offer therefore does not need a sell-window
  patch of its own.


## 89. 2.5.75 — Equipment Maze drops: equipment only, full star-tier pools (`03.27`)

- New module `core/equipment_maze_drops.py`. The ten **Equipment Maze** dungeons (1-10, `dungeonreward`
  rows 786-795, room ids 7409680..7409920) are the game's equipment source, yet the stock stage rows
  carry `_rewardItemChance` 750 against `_rewardEquipChance` 150 — five reward slots in six hand out an
  upgrade item. `apply_equipment_maze_drops()` sets `_rewardItemChance` -> `-1` and
  `_rewardEquipChance` -> `1000` on those ten rows (stage table `0x71D900`, 35-int rows, item weight at
  index 26, equip weight at index 10) and rewrites the `_rewardEquipTable` weight tables 47..56 to the
  floor's full star-tier pool. The number of reward slots (`5 - score_type`) is untouched.
- Tier mapping: common gear (`_secretegrade` 255 with `_setgroupid` -1) is starred by `_equipGrade`
  (★1..★5); the Platinum line (`_secretegrade` 255 inside a set group) and set pieces are starred
  `_secretegrade + 3`, so only ★3..★5 set tiers exist. Tables 47/48 carry ★1, 49/50 ★2, 51/52 ★3,
  53/54 ★4 and 55/56 ★5.
- Pool per tier — every piece in all five qualities: ★1 90 pieces (45 common + 45 Platinum), ★2 90,
  ★3 780, ★4 855, ★5 990 = 2,805 pieces, written into two weight tables per tier = **5,610** rows of
  the embedded `equipreward` table at `0x639760` (13,011 rows of 12-byte
  `(weight_no, weight_value, equip_code)`, byte-identical to the client `equipreward.unity3d`). The only
  exclusion is the **hero-exclusive** set groups (`setitemtable._setPreconditionid == 101`, 85 groups)
  — the same rule 03.20/03.22 use.
- Quality weights keep the proportions the stock maze tables already use for qualities 1-3
  (46,303 / 1,933 / 97 of 48,333) extended to all five: **46,303 · 1,933 · 97 · 13 · 7**.
  `_quality` is carried in bits 8..11 of `_equipId` on every one of the 5,865 `equiptable` rows, so
  `MAZE_POOL_CODES` stores bare codes and `quality_from_code()` derives the weight.
- Row budget: the pool needs no extra slot. `dungeonreward` points at 25 weight tables (810 rows) of
  the 13,011; embedded shop rows (`gacha_weight_no`/`gacha_weight_10`), runtime shop weights 7/12
  and alchemy tables 102-111 are protected too, leaving 7,038 free rows. The pool takes 5,610 of
  them, keeps the maze tables' own rows first and leaves every other protected table byte-identical.
  Measured on the reference library: 5,620 changes (10 stage rows + 5,610 pool rows), second pass 0,
  `inspect_equipment_maze_drops()` True, 0 rows changed outside the maze tables.
- The pool is **baked**: the reference library carries no equipment table, and the unreferenced
  equipreward rows
  mention only 2,145 of the 2,805 pool codes (1,314 are absent from every `equipreward` row). The
  constant comes from the client `equiptable`/`setitemtable` through
  `tools/gen_equipment_maze_pool.py --apk <base.apk>` (`--check` re-verifies it against the archive);
  `build_maze_pool()` keeps the derivation path the tests compare against
  (`maze_pool_digest()` = `100ef58712b8681f7fc70fe43991fc1b4f67d72b1fcb4da7407e5bf0f7013be6`).
- Wiring: `PatchOptions.equipment_maze_drops`, CLI `--equipment-maze-drops`, `--all` includes it,
  `EXPECTED_PATCH_COUNTS["equipment_maze_drops"] = 5620`, `IDEMPOTENT_PATCHES`, the `inspect_native_so`
  block plus `expected_feature_keys` entry and the GUI catalog row `03.27`.
- Interaction with `01.03`: `no_equip_drops` skips the ten maze rows (`EQUIP_DROP_EXEMPT_STAGES`), so
  both can be on — 421 redistributed rows plus the maze's 10 stage rows and 5,610 pool rows — and the
  maze keeps its equipment drop either way. Tests: `tests/test_equipment_maze_drops.py`.


## 90. 2.5.75 — set tickets redeem every listed set (`03.28`) and the ★3 ticket withdrawal

- **Withdrawn: the ★3 set selection ticket (`03.26`).** The Equipment Maze (`03.27`) now drops ★1-★5
  gear, so the ★3 tier needs no ticket: the Friendship Point row `69960` is the stock 200 Soul Stones
  again (`shop_kind` 6, `item_category` 17, `item_code` `150001`, `item_count` 200,
  `price_friendship_point` 1000, which the client shows as 100 under the 90% campaign-shop discount),
  package `100511`'s component row `490004` keeps the ★4 ticket (`item_code` `10004`,
  `★4 세트 선택권`) and the ★3 list `10014` plus its two description rows are no longer written.  The
  campaign-shop discount inspector is back to its stock 94-row count (it had been excluding `69960`),
  the ★3 content-row translation left the English map, and `EXPECTED_PATCH_COUNTS`,
  `IDEMPOTENT_PATCHES`, the GUI/CLI entries, `expected_datatables` and the inspector all dropped the
  feature.  The retired ID `03.26` is reserved against reuse.
- **New: `03.28` — set tickets redeem every set their client list shows.** Device report: a ★4 ticket
  (and a ★5 one) refused a set the player did not own, and worked for sets already owned; the ★3
  ticket refused every set.  Cause: `fwt_equip_select_entry_enabled` (`0xA3FB60`) is a **compiled
  whitelist** generated from the stock ticket rows (`fwt_equip_select_rules.generated.hpp`), so the
  rows `03.20`/`03.22` add were never in it (and `10014` did not exist there at all).  `02.28`-style
  table edits cannot fix code, so the helper's prologue is replaced with `mov w0, #1 ; ret`: the
  client list becomes authoritative and the grant path still validates that the selection expands
  into real equipment.  Details in `#### 85`.
- Both were found by playing the 2.5.75 re-cut: the Equipment Maze drop tested correct (every reward
  slot rolled gear from the tier pool), which is what retired the ★3 ticket.


## 91. 2.5.75 — alchemy recycle points halved (`03.29`)

- Device report: recycling fed itself.  With `03.01` (`recycle_six_star`) every alchemy reward is a
  6★ piece, and a recycled ★6 quality-5 item gave 1,463 alchemy points against a 2,362 threshold, so
  eight recycled 6★ pieces returned about five.
- `core/alchemy_points_half.py` floor-halves the two `static constexpr` point tables in place —
  `kBase` (`0x674E48`, 36 int64) and the set-piece `kBonus` (`0x674F68`, 144 int64), 125 of 180
  slots.  Thresholds (`kMaxPoint` `0x675558`, `kMaxCount` `0x675588`) and the reward weights are
  untouched, so the same batch now yields ~2 rewards.
- Wiring: `03.29`, `--alchemy-points-half`, in `--all`, `EXPECTED_PATCH_COUNTS` 125, idempotent,
  inspector block, GUI row.  Details in `#### 86`.

## Hero flat bonuses (13.08, issue 22)

The `--hero-flat-rebalance` option (included in `--all`) changes 82 fixed bonuses in the eight localized effect tables. It preserves each locale's original inputs, including the Vietnamese variation of 22482967. Scale base and positive stacking caps in display units, rounding upward to a multiple of 50 (10 for MP and regeneration). Scale per-level growth without the display ceiling. The exact roster and multipliers are in [the inventory](FLAT_REBALANCE_HERO_SKILLS.md).

The 71 shared effects get independent copies for playable skills. Since 54 skills themselves have both player and enemy owners, 67 non-player creatures are redirected to copies of their previous skill definitions (Lucas 6★ `1246998` is playable after issue #13 and keeps its original skill IDs so the passive UI/server level table and Lucas Rebalance remain aligned). This preserves the original playable skill IDs. Verify the three tables per locale as a set. Reject unknown value and binding fingerprints, ID collisions or partial profiles. Existing text literals are unchanged; validated on emulator in the 2.5.76 release build.

## 4★/5★ equipment transcend to +26 (`03.31`, issue #18)

`core/transcend_4_5_star.py` updates `transcendtable.unity3d` and `transcendenchant.unity3d` inside `assets/fwt_resources_v1.zip`:

- `transcendtable.unity3d` (6 rows): `_equipType == 1` with `_secretGrade == 1` (4★) and `2` (5★) raise `_transcendMax` from `10` to `16`. 3★ (`0`: `10`), 6★ (`3`: `16`), and Runes (`_equipType == 2`: `2`) stay unchanged.
- `transcendenchant.unity3d` (1,944 → 3,132 rows): clones all 594 6★ (`_secretgrade == 3`) rows for levels `16..26` into `_secretgrade == 1` (`×0.60`) and `_secretgrade == 2` (`×0.75`), rounding integer columns (`_ap`, `_hp`, `_cp`) to nearest integer and float columns (`_mastery`, `_cr`, `_dr`, `_dgr`, `_hr`, `_car`, `_cadr`) to 4 decimals packed as `float32`. This preserves the stock `+11..+15` tier ratios and monotonic `4★ <= 5★ <= 6★` progression.
- `transcendovertable.unity3d` (11 rows) is keyed solely by level (`15..25` → `16..26`) and needs no edit. Server validation (`TRANSCEND_EQUIPMENT` / `normalize_equipment_row_json`) already gates transcendence by `quality == 5` and `kEquipmentEnhancementHardMax == 26` regardless of star tier. Validated on Android emulator in the 2.5.77 release build (no extra client `libil2cpp.so` gate blocked +16..+26).

## Lucas Awakening, Rebalance and Hero's Mark (`12.13`–`12.15`, issue #13)

`core/lucas_awakening_assets.py`, `core/lucas_rebalance.py`, `core/lucas_heros_mark.py` and `core/lucas_awakening.py` implement issue #13 across all eight locale bundles and the embedded server:

- **Awakening (`12.13`)**: `0x130715 -> 0x130716` Paper donor rule (`1249317`, Blue Awakening Stones `2228277` ×160); six-star `_skill4 = 0x100716`; 27 UnityFS tables (creature, skill, effect, rebirth, skillleveltable, skillfxdata); server rebirth/backwalk/skill ID/cost stubs in cave `0xB2E630..0xB2E880` with scratch `0xBE6C50..0xBE6CB0`, chaining after Alex/Sione/Kitty.
- **Rebalance (`12.14`)**: 24 localized skill/effect/overlap bundles. Damage rows 16848466/67/68 scale from Lv1 bases 1.00/1.21/1.39 to max 1.60/1.80/2.05 at Lv10 via `_effectValueFactor`; Skill 1 tooltip tokens map `@4-3@0-1` so its description renders. The new effects `0x10071105` (S1 ignore Def), `0x10071107` (S3 ignore Def), `0x10071109` (Attack rate 1.3%→4% per Infected), `0x1007110A` (Yuri-style passive Defense aura: `SkillEffectType 132`, `_effectTarget=3`, `_precondition=97`, `_preconValue=1.0`, `_effectValueType=2`, −0.25, icon `D_SkillIcon_33`), `0x1007110B` (infection-helper link clone targeted at Caster), `0x1007110C`/`0x1007110D` (3+-Infected-gated aura helper links for the normal and wing-Lv10 paths) and `0x1007110E` (Caster-targeted zombie clone) drive the rebalance. Ally infection reuses the single stock Lucas marker `36769794` (`0x2311002`, `_effectTarget=0`) so precondition 150 counts every Infected unit; Skill 2, Skill 3, the Awakening skill and linked passive helper `1050389` use `_skillTarget=6`. Skill 2 DoT `17174625` is pinned to `_effectTarget=3` (Enemy) so infected allies never take damage; Skill 3 copies Woryeong Skill 2 geometry `(4,13)/(4,19)` and its Defense-down `20189256` is unconditionally applied (`_precondition=255`, `_effectTarget=3`) to every enemy in the area. The Passive keeps the stock Caster target (`_skillTarget=0`) and Ara `(2,10)/(2,10)` geometry so the Caster-targeted HP/Attack buffs and both StartTurn helper links still apply when enemies start far away; the passive engine only tags targets inside its effect range at application time, so a `Square_Self`/Opponent passive missed later-approaching enemies. Slot 4 links to the 1-tile Defense aura helper `1050391` through a passive-applied link with `_precondition=150`, `_preconValue=3.0` and marker `36769794`, so `SetStigmaCount` updates the link's condition count and the helper only casts while 3 or more units are Infected. The aura effect keeps `_precondition=97` (`ActivateNearCastInSquare`, `_preconValue=1.0`) and a 1-tile `Square_Self` helper geometry, so `SkillEffectType 132` −25% Defense applies to enemies within 1 tile; a precondition-150 aura was deliberately avoided because the engine scales such effect values by `conditionCount / preconValue`. Helper `1050389` now carries only the 2-tile Infection marker. At Soul Gear wing Lv10, overlap group `4406` replaces passive slot 4 with a second 3+-Infected link to helper `1050392`, which carries the same 1-tile aura plus the 5-Infected zombie effect; both aura helpers use `_turnEnd=0` (one-turn statuses), so the aura and zombie expire with the gated helper cast; the wing helper carries only the aura and 5-Infected zombie. The passive tooltip restores the 3+ Infected requirement for the 1-tile −25% Defense aura and keeps the dynamic HP/Attack tokens. Effect 37163009 becomes the conditional Party max-HP Attack buff; effect 25694248 cap becomes 0.40; the original effect 38211586 requires 5 Infected (the helper uses clone `0x1007110E`). Soul Gear wing group `4406` descriptions (`_desEquip`/`_desSkilldata`) now show per-Infected HP/Attack bonuses with exact `@2-2@3-2` tokens and the 5-Infected requirement; the Attack slot uses percent display mode 2. Composes with `hp_percent_buff_caps` (it clones 37163009 to 37163013 and raises the cap to 375,000).
- **Hero's Mark (`12.15`)**: 40 localized bundles for soulgear mark `0x13071110` ("Kraaagrr?"), overlap group `20566` on Skill 2 (`_effect02`/`_effect04` extra values), set group `30066`, set skill `11557013`, set effects `0x10071120` (precondition 125 / two Balance heroes, +10% Final Skill Power) and `0x10071121` (`SkillEffectType 36` party `IgnoreDefenceRateBuff`, condition 125, `_effectValueType=4`, value 0.40 = ignore 4,000 enemy Defense, stacks with Defense reductions), and server kIds stubs in cave `0xB2E880..0xB2E920`. The mark reuses Jenny Cowgirl's stock "Wild West Girl" mark icon `UI_Icon_Markofhero_WesternGirl_01` (bundle `files/Resources/illust/soulgear/soulgear_theme_100/ui_icon_markofhero_westerngirl_01.unity3d`); no custom icon bundle is added. The earlier cloned `UI_Icon_Markofhero_Lucas_01` bundle was removed because it kept the Woryeong skill icon bundle's internal CAB name (`CAB-764e4817ca0790c46a5a32069015384d`) and Unity rejected it as a duplicate bundle (`AssetBundle 'Memory'`). The Awakening skill `0x100716` still uses `_iconName = "SkillIcon_Woryeong_00"`.
- **Awakening (`12.13`)**: Awake damage/Final Skill Power/damage-taken effects scale from Lv1 floors 330%/55%/22% to Lv10 maxima 450%/100%/40% via `_effectValueFactor` (damage uses `_effectValueType=2`); tooltip tokens `@4-3@2-3@3-3` display current level values.
- **Runtime status-value hook (rebuild #10)**: `core/lucas_rebalance_native.py` adds a post-Covault installer at `0xAB32F0` (stock `bl fclose` `0xB46330`, resumed at `0xAB32F4`) that installs a 4-word absolute stub at client RVA `0x1984D20` (`StatusEffect.finalEffectValueRatio`). The payload returns `1.0` for exactly the stock S2 buff `37163009`, its HP-cap clone `37163013`, and the zombie clone `0x1007110E`. It reads `StatusEffect.statusEffectData` at `+0x38` (confirmed by the client's `get_statusEffectData` getter) and `SkillEffectTable._skillEffectId` at `+0x10`. The 2.5.80 installer bug stored the stub payload address at `sp+0x70` while `patch_words` copies the 16-byte buffer at `sp+0x60`, so the stub literal held the payload's first two instructions and `br x16` jumped to garbage on the first battle-start `finalEffectValueRatio` call (fault `0xdead1007`; issue #35 and the Guild Raid reproduction). The installer now stores the address at `sp+0x68`; verified on MuMu on 2.5.81. every other status replays the four displaced prologue instructions and continues at `0x1984D30`. This fixes the engine limitation where active Buff/Debuff statuses never receive `SetStigmaCount` updates: S2's conditional Party buff and the wing helper's 5-Infected Zombie now apply their real value while cast gating still uses the real Infected count in the caster's Passive statuses. The installer/cave lives in `0xB31BF8..0xB31F4C` (295 B used, 557 B free) inside the dead demangler function `parseSubobjectExpr`, chained after multi-extraction's `0xAB32EC` hook. Tooltip fixes: S2 states that enemies and allies are infected and uses `{2}`/`@1-3` for the dynamic Lv1–Lv10 DoT percentage (40%→51.7%) for 2 turns; S1 states the target must already be Infected for Confusion. Hero's Mark overlap rows use exact `@4-2@2-2` tokens (1.5%→15% damage, 0.5%→5% added max-HP Attack percentage points); the wing uses `@2-2@3-2` per-Infected HP/Attack wording.

## Tower of Heaven weekly clear reset (`17.02`)

`core/tower_weekly_reset.py` fixes the client-side dead stage doors caused by
Tower of Heaven's clear list never expiring:

- **Root cause**: the offline server stores `tower_heaven_clear_dungeons` rows
  with the fixed `event_no` `260701` and filters them only by that number. Once
  the 30 floors are cleared, every future week still returns all 30 rows, so
  `TowerOfDawnElement` builds every floor as Cleared and clicking the stage
  door sends no request (verified in the client log: no
  `REQ_START_TOWER_HEAVEN` after tapping floor 1).
- **Week stamp**: `0xB29B74..0xB29CEC` (376 B, dead `parseEncoding` tail after
  08.12's cave) holds two generated helpers. `tower_week_event_filter` replaces
  the stock `int_field(row, "event_no", 260701)` tests at
  `0x939770` (`tower_heaven_clear_dungeons_json`) and `0x935EE8`
  (`tower_heaven_clear_stage_numbers_json`) and returns 260701 only when the
  row's `week_no` equals `(time(NULL) + 259200) / 604800` (Monday 00:00 UTC
  week). `tower_stamp_and_upsert` wraps the
  `upsert_object_by_key` call at `0x833FB8` in
  `REQ_GAME_RESULT_TOWER_HEAVEN`, stamps `"week_no":<week>` into the new clear
  row through `set_top_level_value`, then runs the stock upsert.
- **Existing saves**: old rows have no `week_no`, so they are filtered out
  immediately and floor 1 becomes Current again without deleting the save;
  clearing floors in the current week stores stamped rows so progression works
  normally until the next Monday 00:00 UTC reset (Sunday 21:00 in the game's
  UTC-3 reset timezone, matching the Guild Raid / World Boss / Battle of Honor
  weekly reset).
- **PLT**: `time` uses the verified `time@plt` slot `0xB46170` (GOT
  `0xbdd670`), never the neighboring `fwt_six_star_rotation_pairs` slot.

## Tower of Heaven / Tower of Dawn bot-rank delay (`17.01`, issue #13 follow-up)

`core/tower_ranking_delay.py` keeps the Tower of Heaven and Tower of Dawn (Infinity) ranking lists free of bots until the last day of their period:

- **Why the bots appear**: `tower_heaven_ranking_page_json` (`0x938488`) and `infinity_rank_page_json` (`0x94F5B4`) build their ranking pages from `top_ranking_opponents()` (`0xA7201C`), which returns the 1,000 static `fwt_pvp_opponents::rows` entries. The same call is used by `infinity_local_wire_rank` (`0x950894`). The `REQ_LORDS_RANK` (`0x950948`) and combat-power (`0x951280`) rankings are intentionally left untouched.
- **Patched call sites**: `0x9384B8` (Tower of Heaven page), `0x94F5EC` (Infinity page), and `0x9508B8` (Infinity local rank) become `bl` stubs in `0xB2E920..0xB2E9E0` (192 B total: 88 B week stub + 104 B month stub), using dead `itanium_demangle` bytes up to `0xB2EA8C`. `0x950948` (inside `top_level_ranking_rows_json`) stays stock; an earlier draft hooked it by mistake.
- **Date gates**: the week stub calls `time@plt` (`0xB46170`, GOT `0xbdd670`) and `gmtime_r@plt` (`0xB46080`, GOT `0xbdd5f8`) and forwards to stock `top_ranking_opponents()` only when `tm_wday == 0` (Sunday UTC; the server's weekly cycle resets Monday 00:00 UTC, the same epoch-based boundary used by the Arena week code). The month stub calls `time + 86400` and forwards only when tomorrow's `tm_mday == 1`, so the bot list appears on the last UTC day of every 28/29/30/31-day month (matching `normalize_infinity_yymm`'s `gmtime_r` UTC month). On every other day the stub returns an empty `std::vector` (all three pointers zero), so Tower of Heaven shows no bot list and Infinity shows only the player's registered local rank (if any).


## Gem Upgrade +/- button controls (`05.06`, issue #20)

`core/gem_upgrade_controls.py` adds native client hooks to the 0.682
`UpgradeGems` window without changing the server protocol or datatables. The
feature is enabled by `--gem-upgrade-buttons` and included in `--all`.

- **Minus at zero:** `UpgradeGems.OnMinusClicked` (`0x184ACC0`) normally
  skips the click when `m_btnMinus._state != 1`, and
  `UpdateCountDisplay` sets that state off whenever `count == 0`.
  The installer NOPs the state-guard branch at `0x184AD58` (stock word
  `0x54000161`) and replaces the four words at `0x184AD5C` with an absolute
  stub to `payload_on_minus`. The payload reads `m_upgradeData` at
  `UpgradeGems + 0x90`, `UpgradeData.count` at `+0x20` and
  `UpgradeData.maxCount` at `+0x10`: if `count == 0` it loads `maxCount`
  instead of decrementing, then resumes at `0x184AD70`. `UpdateCountDisplay`
  is untouched, so `m_btnUpgrade` remains gated by the real count.
- **Hold to repeat:** `UpgradeGems.OnEnable` (`0x1849D64`) caches the
  `GameObject` pointers for `m_btnPlus` (`+0x48`) and `m_btnMinus`
  (`+0x50`) by calling `Component.get_gameObject` (`0x27F56FC`);
  `OnDisable` (`0x184A380`) clears the cache. `UIEventListener.OnPress`
  (`0x215E348`) equates the pressed listener's `GameObject` with those
  pointers and arms mode 1 (plus) or 2 (minus) on press, clearing the mode on
  release. `UICamera.Update` (`0x1CBC974`) counts frames while armed: it
  repeats after 18 frames (about 300 ms at 60 FPS), then every 3 frames for up
  to 30 repeats (accelerating to every frame afterward). Plus stops at
  `maxCount`. Minus stops at 1 so the release click performs the ordinary
  1 -> 0 decrement; holding minus from 0 wraps to `maxCount` first. Each
  increment/decrement calls `UpgradeGems.UpdateCountDisplay` (`0x184ABC4`).
- **Runtime installer:** a free `bl patch_words` call in
  `patch_offline_convenience_flow` at `0xAB0148` is replaced with a call to
  the installer at `0xB38800`, which saves the original patch helper's
  arguments, reads the client base from `IL2CPP_BASE_CACHE` (`0xBE3798`),
  briefly mprotects the three client page ranges to RWX, validates and writes
  the six sites through `patch_words` (`0xAB575C`), stores the idempotence
  magic in scratch, restores the pages to RX, then tail-calls the stock
  `patch_words` helper so the boot flow continues unchanged.
- **Caves and scratch:** payloads use the dead demangler functions
  `0xB3C9A0..0xB3CCB0` (736 B of 784 B) and `0xB38800..0xB38AFC` (724 B of
  764 B); installer tables carry the exact expected words and fail closed on
  any mismatch. The 64-byte runtime state lives at `0xBE6CC0..0xBE6D00`; the
  final RW `PT_LOAD.p_memsz` is extended to `0xBE6D00` (within both the 4 KiB
  and 16 KiB page boundaries). Both cave ranges and the scratch slot are
  registered in `validate_cave_layout()`.
- **Verification:** Capstone, Unicorn installer/payload simulations and
  reference-ELF apply/inspect/idempotence tests live in
  `tests/test_gem_upgrade_controls.py`.
