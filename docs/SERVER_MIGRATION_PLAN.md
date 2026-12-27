# Server migration plan for 2.5.77

**Proposed experimental build** · Based on 2.5.76 · Target client 0.682 offline v1574

The first priority is to reproduce and fix the locked Event Shop. The second is to evaluate the equipment lock change independently. The third is to classify the remaining features before moving any more of them into C++. A version number describes a target. It does not establish that any test has passed.

## Starting point

| Area | Evidence from 2.5.76 | Still unknown |
| --- | --- | --- |
| Native server | Two clean builds matched. Against the reference, the reviewed section table pointer and non-runtime metadata differed. Only the 06.01 credit was compiled from modified source in the private hybrid. | How each future source edit affects remaining patches |
| Energy Flask (06.01) | The tester received 1,000 stamina. Isolated compiled credit matched the single-site control relative to each baseline. | XP, claim counters, eligibility and restart behavior in isolated runs |
| Equipment lock (03.03) | The first source trial reduced library size by 104 bytes. The integrated APK retained the working binary patch. | Whether the candidate can preserve behavior and safely coexist with other options |
| Event Shop (08.13) | The lock appeared on the emulator. Both 2.5.75 and 2.5.76 passed the static period check. | First affected version and exact condition that closes the shop |
| Hero skills (13.08, [issue 22](https://github.com/alxsjk/fwt-r-patched/issues/22)) | 82 effects across 67 skills and 53 heroes. All 24 deployed tables matched the APK. Initial playtesting was positive. | Selected combat comparisons, stacking and growth |
| Recovery | A previous snapshot was rehearsed and the existing save survived an in-place update and restart. | A fresh recovery point including subsequent play |

The public patcher still uses its existing reference-based pipeline. The private source experiment is separate. This branch includes the opt-in hero feature. It does not include the proprietary server source, a compiled server or a public hybrid builder.

## Execution order

1. Establish a new recovery point and freeze the comparison inputs (T001–T002).
2. Diagnose event 278 before choosing a fix (T003–T006). Inventory work (T010) can proceed alongside read-only diagnosis.
3. Run isolated lock trials (T007–T009) on restored state. Keep the shop and lock candidates separate until each verdict is recorded.
4. Reconcile feature dependencies (T011), build a combined candidate (T012) and run regression checks (T013–T015).
5. Review evidence and decide whether to proceed to 2.5.78 (T016). Keep 2.6.0 as a separate release decision.

### A. Recovery and attribution

- **T001.** Record the exact Git revision, toolchain, input hashes, enabled options, app version, certificate, ABI, timezone and installed library digest. Confirm the intended disposable emulator. Stop the app for a consistent snapshot. Back up the APK, installed library, internal data and external save mirror off-device. Verify content, ownership, modes and labels, then rehearse recovery in a disposable location. Stop before mutation if any check fails.
- **T002.** Rebuild twice from separate clean inputs. Compare hashes, ELF headers, loader mappings, dependencies, relocations, exports, initialization and every loaded byte. Document non-runtime metadata separately. The previous header exception applies only to the reviewed pair. Reject a new unexplained difference. Reproduce the 2.5.75 native profile and preserve 2.5.76 as the integrated control. Restore the same starting snapshot for each paired trial, using compatible saves per version. Never downgrade a live save.

### B. Event Shop investigation and acceptance

The catalog contains dates through 2099. The server also substitutes dates when building the event coin table and shop list. The existing broad replacement changes both stored data and some lookup literals. A static match alone cannot show which dates reach the client.

The tile was locked around 23:25 UTC−03 on December 24, 2026. UTC was already December 25. The predicted event window ran from December 10 at 00:00 to December 25 at 00:31 in event wall time. The observed lock preceded that predicted end. The date boundary is a hypothesis. Verify actual responses before selecting a cause.

- **T003.** Compare 2.5.75 and 2.5.76 under the same fixture. Record event 278 in `GET_EVENT_COIN_EVENT_TABLE` and its applicable rows in `GET_SHOP_LIST`. Capture sanitized start and end times, UTC, device and account offsets, event clock, refresh tokens, full versus compact response, active event order, visible tile, ability to enter and offer count. Check the first full reply after login and subsequent refreshes. Never infer closure from an intentionally empty compact list.
- **T004.** Reproduce the following matrix using controlled offline fixtures. Use injected time in isolated tests. Leave the user's clock and current save unchanged. Include an ordinary mid-cycle control.

| Dimension | Cases | Required observation |
| --- | --- | --- |
| Clock | UTC−03, UTC, UTC+09 | Compare UTC midnight with event midnight and the account clock |
| Boundary | One second before, exactly at and one second after each cutoff | Include the 15-day rollover, 31-minute overlap end and original year-end expiry |
| Session | Fresh login, warm cache, continuous session, restart | Event 278 remains selectable with offers after refresh |
| Economy | Below quota, at quota, next eligible reset | Correct price, balance, count and single reset. No charge on rejection |
| Isolation | Set equipment rotation, other events, mail and achievement periods | No unrelated date, visibility or reward changes |

- **T005.** Identify the first divergence. If event dates are wrong, correct the event-specific source path. If the list is stale, correct invalidation or ordering. If both replies are correct, isolate the client eligibility check in a separate study. Keep daily quotas and seasonal progression independent. Avoid another blanket date replacement. Resolve overlap with 08.13 before composing patches. Preserve its stable ID and always-on status.
- **T006.** Add a failing regression case against an affected control and run it against the fix. Check visible entry and offers in addition to payloads. Verify economic transitions with disposable fixtures. A locked tile, accidental unlimited purchases, missing evidence or unexplained differences block acceptance. Restore and verify the snapshot after each trial.

### C. Equipment locks

- **T007.** Produce an isolated 03.03 control using the original patch and a clean pilot-off control. Test the comparison harness with a changed locked line, an extra preliminary roll, an unexpected charge and the wrong input profile. Each must fail.
- **T008.** Compile a single-roll candidate without the shop fix. Explain the 104-byte difference by comparing segments, symbols and remaining patch sites. Map virtual addresses per `PT_LOAD` and verify each original instruction or literal. Never reuse a previous file offset, force a mismatch or pad the file merely to recover its length. Reject unverified layouts. If necessary, keep the prior binary mechanism and label the source migration incomplete.
- **T009.** Run at least 30 successful transitions per supported lock count per environment, covering every legal position and changes between positions. Include zero locks, maximum legal locks, insufficient funds, invalid requests and restart. Record locked values, eligible rerolls, roll count, cost, balances, response and persisted result. Compare invariants across random outcomes. Require zero lock violations, extra rolls or unexplained charges. Verify recovery.

### D. Migration inventory and composition

- **T010.** Enumerate every stable ID in the [catalog](FEATURE_CATALOG.md), including alternatives, always-on fixes, retired entries and opt-ins. For each, record current implementation, owner (server, client, asset, mixed or unknown), dependencies, shared locations, option conflicts, independent verifier, acceptance test, rollback and proposed disposition. Reconcile against the CLI, GUI, patch counts and inspector. Unknown entries remain pending.
- **T011.** Prioritize isolated server candidates such as campaign rewards, event coin gains and alchemy costs after documenting dependencies. Keep the client stamina cap (06.12) and hero tables (13.08) separate. Review mixed features such as set-ticket eligibility (03.28) with their client lists. A candidate can retire a binary edit only after checking every dependent feature and shared range in the [cave inventory](CODE_CAVES.md). Assign one writer per change and reject overlapping edits.
- **T012.** Build the private candidate from pinned inputs using the existing full profile, `--all --dev --hero-flat-rebalance` and the previous explicit selections. Keep instrumentation off. Reconcile every option against 2.5.76. Do not apply a second binary edit to migrated logic. Require deterministic output, a clean second pass and independent inspection. Check signed manifest, package identity, update compatibility, certificate, ZIP integrity, DEX, uncompressed libraries, ELF alignment and both Android page and 16 KB ZIP alignment after signing.

### E. Regression and decision

- **T013.** Pair isolated 06.01 with the original single-feature control. Exclude 06.11 and 06.12 for isolation, then repeat with the combined profile. Check free +1,000 versus stock +100, XP, levels, overcap, timing edges, counter changes, duplicate claims, paid eligibility and restart. Use disposable fixtures for charge cases.
- **T014.** Verify the 82 hero effects across eight locales, including the Vietnamese variance. Compare shared and hero-only bonuses at equal skill levels, growth and caps, an unchanged percentage effect and a non-player owner. Check visible inventory, equipment, save, login and laboratory across restart. Record stale tooltip text separately.
- **T015.** Run compileall, Ruff, mypy, GUI parity, unit coverage, APK-backed integration and private fixture tests. Record skips with reasons. Verify inspector failures on incompatible inputs. Use instruction assertions and emulation when native hooks change. Repeat the accepted baseline and pilots on physical hardware only with separate authorization and rehearsed recovery. Report emulator and physical results independently.
- **T016.** Publish a sanitized decision record to the branch only when requested. Include the tested profile, scope, pending cases, reproducer, result by environment and rollback verdict. Keep all raw evidence private.

| Outcome | Decision |
| --- | --- |
| Event lock persists, save recovery fails, costs drift or a patch site is unverified | Stop, restore and investigate. No promotion. |
| Shop passes but source locks fail | Keep the verified binary fix for an explicitly partial experiment. Leave the lock milestone open. |
| Both pilots pass in isolation and combined on the emulator | Consider a 2.5.78 reproducibility and regression candidate. Record physical testing separately. |
| Proposed 2.6.0 | Require reproducible packaging, profile parity, physical validation for device claims, distribution scope review and explicit release approval. |

## Source-Migration Progress (2.5.76 Experimental)

All viable server-side features, static tables, English localization strings,
and native client hook installers have been migrated into the private C++
local-server build lab for the 2.5.76 experimental line, eliminating legacy
binary patches against `libfwt_local_server.so` (`legacy_bytes = 0`).

| Milestone | Scope | Verification Status |
| --- | --- | --- |
| Waves 1–9 | Core economy, progression, laboratory, dungeon, rune, gem, equipment lock (`03.03`), and Event Shop (`08.13`) C++ migrations | Compiled and audited in the private lab; intermediate `wave6-shopfix` build tested on emulator |
| Wave 10A | Remaining pure-server logic (campaign drop hooks, hero EXP cap, dungeon recommendations, daily reset fix, mode drops x10, self-mercenary server half) | Compiled and audited (`PT_LOAD p_align >= 16384`, matching `DT_NEEDED`) |
| Wave 10B | Static JSON tables, shop definitions, English localization entries, and localization gate bypasses | Compiled and audited (all 232 `shop_list` and 153 `active_shop_list` entries mapped, zero Hangul remaining) |
| Wave 11A | Server QoL logic (rune reveal/max upgrade, basic skill max, guaranteed +10 equipment, soulgear/costume max, arena fix, Guild Raid score sentinel, hex guard filter) | Compiled and audited (17/17 checks passed) |
| Wave 11B1 | Fast inventory expansion ([issue 27](https://github.com/alxsjk/fwt-r-patched/issues/27), `03.30`: +100 slots for 100 crystals up to stock caps across Equipment 1,000 / Monster 600 / Friend 500 / Rune 200; Rune 500-slot cap reverted to stock 200) plus 6 pure word-patch client hooks | Compiled and audited |
| Wave 11B2 (`wave11b2b-full`) | All 3 Awakenings and 3 Hero's Marks migrated to generated C++ tables; remaining client IL2CPP runtime detours compiled as symbolic ARM64 assembly with a W^X-compliant (`RW` → `RX`) replay pool; includes Guild Raid self-mercenary (`07.03` unconditional projection with full `all_costumes`/`all_soulgears`) and mercenary gems (`07.14` `ret`-terminated `grmg_a` replay slot) fixes | Compiled and audited (`13,370,576` B, `-9,160` B vs clean baseline, `legacy_bytes = 0`, 48/48 symbols, 12/12 table/marker checks, `PT_LOAD p_align >= 16384`, matching `DT_NEEDED`) |
| Final 2.5.76 Release APK | Packaged with unmodified `wave11b2b-full` `libfwt_local_server.so` (`ZIP_STORED`), matching 106-feature DEX and UnityFS datatables (`--all --hero-flat-rebalance`, no `-dev` suffix, release identity) | Signed (`v1`/`v2`), 16 KB page-aligned (`zipalign -c -P 16 4`), and validated on Android 15 emulator (`versionName=0.682-2.5.76`, `identity=release`, `debuggable=0`) |
| 2.5.77 Release APK (`wave11b2b-full` fixes + `03.31`) | Fixed 4 C++ migration regressions (Event Shop 2099 window, `fwt_android_jni.cpp` English UI strings including `Change Rotation`, Single Dragon Fang all-3-holes + client gate `0x01DCACEC`, and `use_skill3_anim=True` custom awakening cut-ins) and added `03.31` (issue #18: 4★/5★ transcend to +26 at 60%/75% scaling, 1,188 rows) | Signed (`v1`/`v2`/`v3`), 16 KB page-aligned (`zipalign -c -P 16 4`), and validated on Android emulator (`versionName=0.682-2.5.77`, `identity=release`, `libfwt_local_server.so` `ZIP_STORED`) |

### Issue Tracking Summary

- **Closed**: [#15](https://github.com/alxsjk/fwt-r-patched/issues/15) (Guild Raid set buffs, summon pool & ticket completion, and 4★/5★ transcend to +26; #17 remains open for the new 6★ set), [#18](https://github.com/alxsjk/fwt-r-patched/issues/18) (`03.31` 4★/5★ transcend to +26 in v2.5.77), [#22](https://github.com/alxsjk/fwt-r-patched/issues/22) (`13.08` opt-in flat hero skill rebalance in v2.5.76), [#24](https://github.com/alxsjk/fwt-r-patched/issues/24) (summon pool completion and 6-star rotation pairs), [#25](https://github.com/alxsjk/fwt-r-patched/issues/25) (rune option quality archival check), [#26](https://github.com/alxsjk/fwt-r-patched/issues/26) (cut-content icon-less set exclusion), and [#27](https://github.com/alxsjk/fwt-r-patched/issues/27) (`03.30` fast inventory expansion +100 slots up to stock caps; Rune 500-slot cap reverted to stock 200).

### Next Steps

- 2.5.76 emulator validation passed (Guild Raid self-mercenary + mercenary gems, fast inventory expansion up to stock caps with Rune cap reverted to stock 200, and release packaging). Branch merged into `main` and tagged `v2.5.76`.

## Repository and release boundaries

Follow the [patch specification](PATCH_SPEC.md) and [development build rules](DEV_BUILD.md). Keep private source, saves, native artifacts, signing inputs, logs and environment files out of Git. Preserve reference checks, centralized option validation, stable IDs and CLI/GUI parity. No change to the production builder, no new tag and no distribution are part of this plan. Inventory expansion and rune capacity from [issue 27](https://github.com/alxsjk/fwt-r-patched/issues/27) remain separate.
