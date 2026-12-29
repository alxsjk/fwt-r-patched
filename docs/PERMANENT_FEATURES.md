# Permanent gameplay fixes (always on)

`core/permanent_features.py` is the single manifest for corrections that are
baked into every FWT Reborn build.  They are applied unconditionally and have
no CLI flag, GUI variable or `PatchOptions` field.  Keeping them in one list
makes it possible to carry the same corrections into a future rebuilt base
APK instead of re-patching them from the public patcher.

## Included in this round

The following fixes were converted from optional toggles in the same 2.5.78
working line.  All were already enabled by `--all` and by the default GUI, so
the full-feature APK is byte-equivalent to the previous default; minimal and
opt-out builds now receive the fixes too.

| ID | Feature | Category | Why permanent |
|---|---|---|---|
| 03.03 | `equipment_lock_fix` | Bug fix | The option handler re-rolled the whole set before reading `lock_list`; locked lines survived only when the same lock list was sent twice. |
| 03.28 | `set_ticket_whitelist` | Compatibility fix | The compiled server whitelist rejected sets the client's own ticket list displayed, including sets added by ticket-completion features. |
| 07.01 | `battle_arena_fix` | Bug fix | Battle Arena/PvP team saves failed on the server because eight client members were validated as eight leaders and the handler rejected the real request schema. |
| 07.02 | `battle_arena_save_fix` | Bug fix | A failed IL2CPP type check left the Arena team manager null, so the Save button threw a silent `NullReferenceException`. |
| 07.05 | `guild_raid_score_fix` | Bug fix | Guild Raid scores above signed 32-bit did not load/settle; the client restores the full 64-bit score. |
| 07.10 | `guild_raid_skill_turn_gate` | Behavior fix | Stock auto-cast could fire the same reserved Guild Raid lord skill again in one turn when the gauge refilled; it is now limited to once per turn. |
| 07.14 | `guild_raid_mercenary_gems` | Bug fix | The client's synthetic negative `equip_idx` on a Guild Raid mercenary hid socketed gems from `GetBonusAttributes`, zeroing all nine gem attributes. |

The earlier always-on fixes remain in the same manifest:

- 08.03 `no_win_box` — hide phantom Coocoo win boxes;
- 08.06 `hero_exp_cap` — EXP overflow clamp and Limit Break floor;
- 08.07 `convert_hex_guard` — non-hex inventory-row guard (KB-001);
- 08.08 `dungeon_recom_info` — safe empty recommendation response;
- 08.09 `riddle_merc_cancel_fix` — VIP Mystery Dungeon cancel-ticket fix;
- 08.10 `dungeon_retreat_fix` — defeat/retreat result no longer returns the
  misleading "Not enough Crystals" error;
- 08.11 `expedition_resend_fix` — re-sending an expedition no longer fails
  with the false "mercenary in use" error (the expedition correction cited
  by the user was already permanent);
- 08.12 `daily_reset_battle_fix` — battles crossing the daily/weekly reset
  settle cleanly;
- 08.13 `event_shop_always_open` — the Event Shop period no longer expires;
- 08.14 `friend_delete_limit` — the client's 5/day removal cap is raised to
  500.

## Deliberately not permanent (for now)

- **07.09 `guild_raid_protection_persist`** remains an option.  It changes
  Absolute Protection from the stock one-hit shield to a shield that lasts
  every hit until turn expiry.  The turn-expiry guards are a bug fix, but
  the removal of per-hit consumption is a power change and needs an explicit
  product decision before it is removed from the toggle list.
- **02.04 `event_gene_unlimited`** is a mixed feature: the 98×/10× gene packs
  are an economy option, while the Unknown Paradise 6105/6103 lock fix is a
  real bug fix.  The two must be split into separate features before the lock
  fix can be made permanent.
- All multiplier/reward options (`campaign_xp`, `campaign_gold`,
  `no_equip_drops`, `expedition_bonus`, Guild Raid reward ×10 and the rest),
  content additions, rebalances, QoL shortcuts and cheats stay optional.

## CLI/GUI/API impact

- The seven converted options were removed from `PatchOptions`; passing their
  old flags (`--equipment-lock-fix`, `--battle-arena-fix`, etc.) is no longer
  accepted.  `--all` and `--ark-hard-hell`/other flags are unaffected.
- The feature catalog keeps the stable IDs and shows these entries as
  `Always on / Built-in fix / None / Always`.  GUI checkboxes for them are
  gone; the group view renders them as always-on labels.
- The build identity parser ignores the legacy option keys from older 2.5.78
  APKs so older builds can still be inspected.  An old minimal build that
  omitted one of these fixes now fails release verification for the missing
  permanent feature, as intended.

## Future base-APK rebuild

When the base APK is rebuilt from the local-server/client sources:

1. Implement the equivalent of every `PERMANENT_FEATURES` entry in the base
   source (or its generated server tables) and validate the same behavior.
2. Remove the corresponding runtime cave/hook from the public patch path only
   when the base build makes it redundant; keep the IDs in the manifest as
   historical permanent features for inspection and release notes.
3. Re-run the parity check between `core/permanent_features.py`, the feature
   catalog and `expected_feature_keys()`; the test suite fails if a permanent
   feature loses its `always on` catalog label or its inspector expectation.
