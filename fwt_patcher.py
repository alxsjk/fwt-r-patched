#!/usr/bin/env python3
"""FWT Reborn - Offline Client Patcher & Modding Suite.

Entry point supporting both Graphical Desktop App (Tkinter) and Headless CLI
for autonomous APK patching, feature injection, 16 KB alignment, signing,
and savegame backup/restore via ADB.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import ipaddress
import os
import sys
from collections.abc import Callable
from dataclasses import fields
from datetime import datetime
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _load_env_file() -> None:
    """Loads the local .env for CLI runs (not at import time).

    Importing this module from tests must not mutate os.environ with the
    developer's FWT_DEBUG/device/keystore settings.
    """
    try:
        from dotenv import load_dotenv

        load_dotenv(PROJECT_ROOT / ".env", override=False)
    except ImportError:
        pass

from core.apk_tooling import (
    AdbHelper,
    describe_missing_packaging_tools,
    locate_tools,
    repack_and_sign_apk,
)
from core.core_patches import (
    DEV_OUTPUT_SUFFIX,
    DevOptions,
    PatchOptions,
    is_dev_output_path,
    validate_patch_options,
)
from core.patch_inspector import (
    InspectionReport,
    detect_cave_overlap,
    inspect_apk,
    inspect_native_so,
    verify_report,
)
from core.version import APP_NAME, APP_VERSION, versioned_output_path


def _configure_console() -> None:
    """Avoid UnicodeEncodeError on Windows cp1252 consoles (e.g. --help, ★)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with contextlib.suppress(AttributeError, ValueError):
                reconfigure(errors="replace")


def parse_lan_endpoint(value: str) -> tuple[str, int]:
    """Parses ``IP[:PORT]`` and validates it before any build starts."""
    cleaned = value.strip()
    if not cleaned:
        raise argparse.ArgumentTypeError("LAN endpoint cannot be empty")
    if ":" in cleaned:
        host, port_text = cleaned.rsplit(":", 1)
        try:
            port = int(port_text)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"invalid LAN port: {port_text!r}") from exc
    else:
        host, port = cleaned, 8010
    try:
        ipaddress.IPv4Address(host)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid IPv4 address: {host!r}") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError(f"LAN port out of range (1..65535): {port}")
    return host, port


def _cli_text(text: object) -> str:
    """ASCII-safe rendering for legacy Windows consoles."""
    return str(text).replace("★", "*").replace("…", "...")


def _backup_path() -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return PROJECT_ROOT / "backups" / f"fwt_server_state_v1_{ts}.json"


def _resolve_device(adb: AdbHelper, requested: str | None) -> tuple[str | None, str]:
    devices = adb.list_devices()
    if not devices:
        return None, "No ADB devices connected (check the USB cable or Wi-Fi ADB)."
    ready = [d for d in devices if d["state"] == "device"]
    if requested:
        if requested.startswith("-") or any(ch.isspace() for ch in requested):
            return None, f"Invalid device id {requested!r}."
        match = next((d for d in devices if d["id"] == requested), None)
        if match is None:
            known = ", ".join(f"{d['id']} ({d['state']})" for d in devices)
            return None, f"Device {requested!r} not found. Connected: {known}"
        if match["state"] != "device":
            return None, (
                f"Device {requested!r} is {match['state']}; accept the RSA prompt "
                "or reconnect it before installing."
            )
        return requested, ""
    if len(ready) == 1:
        return ready[0]["id"], ""
    if len(ready) > 1:
        known = ", ".join(d["id"] for d in ready)
        return None, f"Multiple devices connected ({known}); pass --device explicitly."
    known = ", ".join(f"{d['id']} ({d['state']})" for d in devices)
    return None, f"No ready ADB device. Connected: {known}"


def _print_inspection(rep, target_path: Path) -> None:
    print(f"\n--- Inspection Report: {target_path.name} ---")
    print(f"Size: {rep.file_size_mb:.1f} MiB")
    print(f"Reference SO Clean: {rep.is_pristine_reference}")
    print(f"Reference DEX Clean: {rep.is_pristine_dex}")
    print(f"SO SHA-256: {rep.so_sha256}")
    print(f"DEX SHA-256: {rep.dex_sha256}")
    print(f"DEX Checksums: {rep.dex_checksum_valid} ({_cli_text(rep.dex_checksum_details)})")
    print(f"16 KB Alignment: {rep.alignment_16k} ({_cli_text(rep.alignment_details)})")
    print(f"Signature: {_cli_text(rep.signature_details)}")
    print(f"Legacy cave overlap: {rep.cave_overlap}")
    print("\nFeatures:")
    for feat in rep.features.values():
        status_tag = "[ACTIVE]  " if feat.active else "[INACTIVE]"
        print(
            f"  {status_tag} {_cli_text(feat.name)}: "
            f"{_cli_text(feat.status)} ({_cli_text(feat.details)})"
        )
    print("--------------------------------------------------\n")


def _has_selected_feature(opts: PatchOptions) -> bool:
    """Return True if at least one patch feature or dev instrumentation flag is enabled."""
    return opts.has_selected_feature()


def resolve_feature_enabled(args: argparse.Namespace, field: str) -> bool:
    """Return whether a default feature is enabled by ``--all`` or its own flag."""
    return bool(args.all or getattr(args, field))


def build_patch_options_from_args(
    args: argparse.Namespace,
    *,
    dev_options: DevOptions | None = None,
) -> tuple[PatchOptions, DevOptions]:
    """Builds PatchOptions and DevOptions from parsed CLI arguments."""
    lan_redirect = args.lan is not None
    lan_ip, lan_port = args.lan if args.lan else ("127.0.0.1", 8010)

    # Classic summon profile handling.
    if args.summon_rates:
        summon_70_20_10 = True
        summon_50_30_20 = False
    elif args.summon_50_30_20 or args.all:
        summon_70_20_10 = False
        summon_50_30_20 = True
    else:
        summon_70_20_10 = False
        summon_50_30_20 = False

    # --all uses the server-side half debit.
    stamina_half = bool(args.stamina_cost_half or args.all)

    # The 90% limit-break discount and the flat price are mutually exclusive;
    # --all ships the flat price unless --limit-break-cost-tenth is requested.
    limit_cost_tenth = bool(args.limit_break_cost_tenth)
    limit_cost_fixed = bool(args.limit_break_cost_fixed or (args.all and not limit_cost_tenth))

    if dev_options is None:
        dev_options = DevOptions(
            enabled=args.dev,
            keep_version=args.dev_keep_version,
            log_dispatch=args.dev_log,
            log_body_limit=args.dev_log_limit,
            log_commands=args.dev_log_commands,
            hit_counters=args.dev_counters,
            build_marker=args.dev_marker,
            handler_timing=args.dev_timing,
            log_responses=args.dev_log_response,
            dev_endpoint=args.dev_endpoint,
        )
    dev_options.validate()

    opts = PatchOptions(
        campaign_gold=(args.all or args.campaign_gold),
        campaign_xp=(args.all or args.campaign_xp),
        no_equip_drops=(args.all or args.no_equip_drops),
        equipment_maze_drops=(args.all or args.equipment_maze_drops),
        tower_ranking_delay=(args.all or args.tower_ranking_delay),
        tower_weekly_reset=(args.all or args.tower_weekly_reset),
        gene_priority=(args.all or args.gene_priority),
        summon_rates=summon_70_20_10,
        summon_rates_50_30_20=summon_50_30_20,
        summon_pool_completion=(args.all or args.summon_pool_completion),
        tod_hell_six_star_sets=bool(args.tod_hell_six_star_sets),
        expedition_bonus=(args.all or args.expeditions),
        english_localization=(args.all or args.english),
        event_discount=(args.all or args.event_discount),
        event_gene_unlimited=(args.all or args.event_gene_unlimited),
        event_limits_daily=(args.all or args.event_limits_daily),
        mythical_stone_shop=(args.all or args.mythical_stone_shop),
        gemstone_shop=(args.all or args.gemstone_shop),
        premium_shop_rebalance=(args.all or args.premium_shop_rebalance),
        costume_shop_discount=(args.all or args.costume_shop_discount),
        hero_shop_offers=(args.all or args.hero_shop_offers),
        surprise_transcendence_package=(args.all or args.surprise_transcendence_package),
        event_perfect_gene_1000=(args.all or args.event_perfect_gene_1000),
        alex_awakening=(args.all or args.alex_awakening),
        alex_rebalance=(args.all or args.alex_rebalance),
        sione_awakening=(args.all or args.sione_awakening),
        sione_rebalance=(args.all or args.sione_rebalance),
        kitty_awakening=(args.all or args.kitty_awakening),
        kitty_rebalance=(args.all or args.kitty_rebalance),
        lucas_awakening=(args.all or args.lucas_awakening),
        lucas_rebalance=(args.all or args.lucas_rebalance),
        lucas_heros_mark=(args.all or args.lucas_heros_mark),
        endorsi_reflect_duration=(args.all or args.endorsi_reflect_duration),
        hero_flat_rebalance=resolve_feature_enabled(args, "hero_flat_rebalance"),
        hp_percent_buff_caps=(args.all or args.hp_percent_buff_caps),
        equipment_flat_rebalance=(args.all or args.equipment_flat_rebalance),
        equipment_mastery_counter_rebalance=(
            args.all or args.equipment_mastery_counter_rebalance
        ),
        set_ticket_completion=(args.all or args.set_ticket_completion),
        hero_exclusive_set_tickets=bool(args.hero_exclusive_set_tickets),
        alchemy_points_half=(args.all or args.alchemy_points_half),
        fast_inventory_expansion=resolve_feature_enabled(args, "fast_inventory_expansion"),
        sia_difficulty_consistency=resolve_feature_enabled(
            args, "sia_difficulty_consistency"
        ),
        phamise_hard_hell=resolve_feature_enabled(args, "phamise_hard_hell"),
        ark_hard_hell=resolve_feature_enabled(args, "ark_hard_hell"),
        equipment_book_all_sets=(args.all or args.equipment_book_all_sets),
        transcend_4_5_star_26=(args.all or args.transcend_4_5_star_26),
        costume_packages_all=(args.all or args.costume_packages_all),
        recycle_six_star=(args.all or args.recycle_six_star),
        energy_flask_x10=(args.all or args.energy_flask_x10),
        energy_flask_5h=(args.all or args.energy_flask_5h),
        max_stamina_999k=(args.all or args.max_stamina_999k),
        story_skip_button=(args.all or args.story_skip_button),
        option_max_attributes=(args.all or args.option_max_attributes),
        trait_max_quality=(args.all or args.trait_max_quality),
        trait_allow_duplicates=(args.all or args.trait_allow_duplicates),
        trait_multi_unique=(args.all or args.trait_multi_unique),
        trait_immunity_weight_x2=(args.all or args.trait_immunity_weight_x2),
        merlin_auto_support=(args.all or args.merlin_auto_support),
        rune_box_random_type=(args.all or args.rune_box_random_type),
        rune_box_random_roll=(args.all or args.rune_box_random_roll),
        equipment_single_mod_stone=(args.all or args.equipment_single_mod_stone),
        equipment_percent_options=(args.all or args.equipment_percent_options),
        equipment_upgrade_10_guarantee=(
            args.all or args.equipment_upgrade_10_guarantee
        ),
        limit_break_cost_tenth=limit_cost_tenth,
        limit_break_cost_fixed=limit_cost_fixed,
        limit_break_step_10=(args.all or args.limit_break_step_10),
        soulgear_enchant_always=(args.all or args.soulgear_enchant_always),
        rune_quality_factor=(
            args.rune_quality_factor
            if args.rune_quality_factor is not None
            else (10 if args.all else 0)
        ),
        rune_option_quality=(args.all or args.rune_option_quality),
        rune_upgrade_discount=(args.all or args.rune_upgrade),
        gold_cylinder_x10=(args.all or args.gold_cylinder_x10),
        mana_cylinder_x10=(args.all or args.mana_cylinder_x10),
        event_coin_x10=(args.all or args.event_coin_x10),
        guild_raid_fire_support=(args.all or args.guild_raid_fire_support),
        guild_raid_protection_persist=(args.all or args.guild_raid_protection_persist),
        guild_raid_set_buffs=(args.all or args.guild_raid_set_buffs),
        alex_heros_mark=(args.all or args.alex_heros_mark),
        sione_heros_mark=(args.all or args.sione_heros_mark),
        kitty_heros_mark=(args.all or args.kitty_heros_mark),
        mp_gem_bonus=bool(args.mp_gem_bonus),
        awake_animation_clips=(args.all or args.awake_animation_clips),
        basic_skill_max=(args.all or args.basic_skill_max),
        rune_reveal=(args.all or args.rune_reveal),
        rune_max_upgrade=(args.all or args.rune_max_upgrade),
        rune_guaranteed_15=bool(args.rune_guaranteed_15),
        equipment_guaranteed_10=(args.all or args.equipment_guaranteed_10),
        soulgear_enhance_max=(args.all or args.soulgear_enhance_max),
        soulgear_upgrade_max=(args.all or args.soulgear_upgrade_max),
        costume_enchant_max=(args.all or args.costume_enchant_max),
        costume_upgrade_max=(args.all or args.costume_upgrade_max),
        guild_raid_skills_max=(args.all or args.guild_raid_skills_max),
        guild_raid_boss_no_counter=(args.all or args.guild_raid_boss_no_counter),
        # Opt-in only: this zeroes the boss's DR (damage reduction / defence) stat,
        # NOT its debuff resistance. It was mislabelled as "debuff resist" and was
        # part of --all by mistake, which made Guild Raid bosses take +11%..+33%
        # more damage. Debuff resistance is effect type 127 (see the
        # guild_raid_boss_no_resist feature), a different thing entirely.
        guild_raid_boss_no_debuff_resist=bool(args.guild_raid_boss_no_debuff_resist),

        guild_raid_boss_no_immunities=(
            args.all or args.guild_raid_boss_no_immunities
        ),
        guild_raid_boss_no_resist=(args.all or args.guild_raid_boss_no_resist),
        single_black_hammer=(args.all or args.single_black_hammer),
        equipment_tier_upgrades=(args.all or args.equipment_tier_upgrades),
        multi_extraction_expanded=(args.all or args.multi_extraction_expanded),
        single_gem_fang=(args.all or args.single_gem_fang),
        upgrade_no_fail_above_20=(args.all or args.upgrade_no_fail),
        sacred_lands_restore=(args.all or args.sacred_lands_restore),
        coocoo_exp_x2=(args.all or args.coocoo_exp_x2),
        coocoo_level_x2=(args.all or args.coocoo_level_x2),
        ship_parts_90_off=(args.all or args.ship_parts_90_off),
        worldboss_full_ship_repair=(args.all or args.worldboss_full_ship_repair),
        crystal_skill_90_off=(args.all or args.crystal_skill_90_off),
        gem_mining_x10=(args.all or args.gem_mining_x10),
        gem_mining_types=(args.all or args.gem_mining_types),
        gem_level6=(args.all or args.gem_level6),
        gem_upgrade_gold_half=(args.all or args.gem_upgrade_gold_half),
        gem_upgrade_controls=(args.all or args.gem_upgrade_buttons),
        stamina_cost_half=stamina_half,
        stamina_potion_1000=(args.all or args.stamina_potion_1000),
        campaign_shop_discount=(args.all or args.campaign_shop_discount),
        mode_drops_x10=(args.all or args.mode_drops_x10),
        devil_boost_x10=(args.all or args.devil_boost_x10),
        guild_raid_mercenary=(args.all or args.guild_raid_mercenary),
        guild_raid_reward_x10=(args.all or args.guild_raid_reward_x10),
        lan_redirect=lan_redirect,
        server_ip=lan_ip,
        server_port=lan_port,
        align_16k=not args.no_16k,
        allow_unknown=args.force,
        dev=dev_options,
    )
    return opts, dev_options


def run_cli(
    args: argparse.Namespace,
    *,
    options_modifier: Callable[[PatchOptions], PatchOptions] | None = None,
) -> int:
    tools = locate_tools()
    adb = AdbHelper(tools.adb)

    # 0. Toolchain preflight
    if args.check_tools:
        print("FWT Reborn tool check")
        print(f"  zipalign : {tools.zipalign or 'MISSING'}")
        print(f"  apksigner: {tools.apksigner or 'MISSING'}")
        print(f"  keytool  : {tools.keytool or 'MISSING'}")
        print(f"  adb      : {tools.adb or 'not found (optional for APK-only builds)'}")
        missing_modules: list[str] = []
        for module in ("dotenv", "UnityPy", "cryptography", "PIL", "elftools", "capstone", "keystone"):
            present = importlib.util.find_spec(module) is not None
            if not present:
                missing_modules.append(module)
            print(f"  python {module:<12}: {'installed' if present else 'MISSING'}")
        if tools.has_packaging_tools and not missing_modules:
            print("Packaging tools: READY")
            return 0
        if not tools.has_packaging_tools:
            print(describe_missing_packaging_tools(tools), file=sys.stderr)
        if missing_modules:
            print(
                "Missing Python dependencies: "
                + ", ".join(missing_modules)
                + " (install with: pip install '.[assets]')",
                file=sys.stderr,
            )
        return 1

    # 1. Inspection mode
    if args.inspect:
        target_path = Path(args.inspect).expanduser()
        print(f"Inspecting APK: {target_path}...")
        rep = inspect_apk(target_path)
        if not rep.is_valid_apk:
            print(f"Error: {rep.error_message or rep.alignment_details}", file=sys.stderr)
            return 1
        _print_inspection(rep, target_path)
        return 0

    # 1b. Standalone .so inspection
    if args.inspect_so:
        target_path = Path(args.inspect_so).expanduser()
        if not target_path.is_file():
            print(f"Error: shared library not found at {target_path}", file=sys.stderr)
            return 1
        so_bytes = target_path.read_bytes()
        print(f"\n--- Native SO Report: {target_path.name} ---")
        print(f"Size: {len(so_bytes) / (1024 * 1024):.1f} MiB")
        print(f"SO SHA-256: {hashlib.sha256(so_bytes).hexdigest()}")
        print(f"Legacy cave overlap: {detect_cave_overlap(so_bytes)}")
        print("\nFeatures:")
        for feat in inspect_native_so(so_bytes).values():
            status_tag = "[ACTIVE]  " if feat.active else "[INACTIVE]"
            print(
                f"  {status_tag} {_cli_text(feat.name)}: "
                f"{_cli_text(feat.status)} ({_cli_text(feat.details)})"
            )
        print("--------------------------------------------------\n")
        return 0

    # 2. Save backup mode
    if args.backup:
        dev_id, error = _resolve_device(adb, args.device)
        if not dev_id:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        backup_path = _backup_path()
        print(f"Backing up savegame from {dev_id} to {backup_path}...")
        ok, msg = adb.backup_save(dev_id, backup_path)
        if ok:
            print(f"Success: {msg}")
            return 0
        print(f"Error: {msg}", file=sys.stderr)
        return 1

    # 3. Restore mode (standalone)
    if args.restore and not args.install:
        dev_id, error = _resolve_device(adb, args.device)
        if not dev_id:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        ok, msg = adb.restore_save(dev_id, Path(args.restore).expanduser())
        if ok:
            print(f"Success: {msg}")
            return 0
        print(f"Error: {msg}", file=sys.stderr)
        return 1

    # 4. Uninstall mode (standalone)
    if args.uninstall and not args.install:
        dev_id, error = _resolve_device(adb, args.device)
        if not dev_id:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        ok, msg = adb.uninstall_apk(dev_id)
        if ok:
            print(f"Success: {msg}")
            return 0
        print(f"Error: {msg}", file=sys.stderr)
        return 1

    # 5. Patch & Build mode
    def _resolve_cfg_path(raw: str | None, env_key: str, default_rel: str) -> Path:
        val = (raw or os.environ.get(env_key) or default_rel).strip()
        p = Path(val).expanduser()
        return p if p.is_absolute() else (PROJECT_ROOT / p)

    input_apk = _resolve_cfg_path(args.input, "FWT_SOURCE_APK", "source/fwt_0.682_offline_v1574.apk")
    output_apk = versioned_output_path(
        _resolve_cfg_path(args.output, "FWT_OUTPUT_APK", "output/FWT-Reborn-Patched.apk"),
        dev=args.dev,
    )
    if output_apk.suffix.lower() != ".apk":
        print("Error: the output file must have the .apk extension.", file=sys.stderr)
        return 2

    if args.dev:
        if not is_dev_output_path(output_apk):
            suggested = output_apk.with_name(
                f"{output_apk.stem}{DEV_OUTPUT_SUFFIX}{output_apk.suffix}"
            )
            print(
                "Error: a dev build must be written to a '*"
                f"{DEV_OUTPUT_SUFFIX}.apk' file so it can never be mistaken for a "
                f"release. Try: {suggested}",
                file=sys.stderr,
            )
            return 2
        print(
            "*** DEV BUILD: reverse-engineering instrumentation enabled — "
            "do not distribute this APK ***"
        )
    if input_apk.resolve() == output_apk.resolve():
        print("Error: input and output APK paths are identical.", file=sys.stderr)
        return 1
    if not input_apk.is_file():
        print(f"Error: Input APK not found at {input_apk}", file=sys.stderr)
        return 1

    try:
        opts, dev_options = build_patch_options_from_args(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if options_modifier is not None:
        opts = options_modifier(opts)

    try:
        validate_patch_options(opts)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if not _has_selected_feature(opts):
        print(
            "Error: no patch features selected. Pass --all, at least one "
            "feature flag, or a dev instrumentation flag with --dev (see --help).",
            file=sys.stderr,
        )
        return 2

    keystore_path = _resolve_cfg_path(args.keystore, "FWT_KEYSTORE", "keystore/fwt_reborn_lan.jks")

    print(f"Building patched APK: {input_apk.name} -> {output_apk.name}")
    non_feature = {"lan_redirect", "server_ip", "server_port", "align_16k", "allow_unknown", "dev"}
    enabled_features: list[str] = []
    for item in fields(opts):
        if item.name in non_feature:
            continue
        val = getattr(opts, item.name)
        if isinstance(val, bool) and val:
            enabled_features.append(item.name)
        elif not isinstance(val, bool) and isinstance(val, int) and val > 0:
            enabled_features.append(f"{item.name}={val}")
    print(
        f"Options ({len(enabled_features)} feature(s)): "
        f"{', '.join(enabled_features) or 'none'} | "
        f"lan={opts.lan_redirect} ({opts.server_ip}:{opts.server_port}), "
        f"16k={opts.align_16k}, force={opts.allow_unknown}, "
        f"dev={dev_options.enabled} "
        f"[{','.join(dev_options.instrumentation()) or 'no instrumentation'}]"
    )

    dev_id = None
    if args.install or args.uninstall:
        dev_id, error = _resolve_device(adb, args.device)
        if not dev_id:
            print(f"Error: {error}", file=sys.stderr)
            return 1

    if args.install and dev_id and not args.no_backup:
        state = adb.package_state(dev_id)
        if state == "installed":
            print(f"Pre-install backup from {dev_id}...")
            ok, msg = adb.backup_save(dev_id, _backup_path())
            if not ok:
                print(
                    "Error: pre-install backup failed; aborting installation.\n"
                    f"{msg}\n"
                    "Use --no-backup only if you accept the risk of losing the save.",
                    file=sys.stderr,
                )
                return 1
            print(f"Backup OK: {msg}")
        elif state == "unknown":
            print(
                "Error: could not determine whether the package is installed "
                "(adb/device error); refusing to install without a verified backup. "
                "Reconnect the device or pass --no-backup explicitly.",
                file=sys.stderr,
            )
            return 1
        else:
            print("Package is not installed yet; skipping pre-install save backup.")

    staged_reports: list[InspectionReport] = []

    def _verify_staged_apk(staged_apk: Path) -> list[str]:
        print("Verifying generated APK...")
        report = inspect_apk(staged_apk)
        staged_reports.append(report)
        return verify_report(report, opts)

    try:
        patch_result = repack_and_sign_apk(
            input_apk=input_apk,
            output_apk=output_apk,
            options=opts,
            tools=tools,
            keystore_path=keystore_path,
            log_fn=print,
            verification_fn=_verify_staged_apk,
        )
    except Exception as exc:
        print(f"Error: patching failed: {exc}", file=sys.stderr)
        return 1

    print("Applied patch counts:")
    for name, count in patch_result.counts.items():
        print(f"  {name}: {count}")
    for warning in patch_result.warnings:
        print(f"WARNING: {warning}", file=sys.stderr)

    if staged_reports:
        report = staged_reports[-1]
    else:
        # Replacement/test implementations may not call verification_fn; keep
        # the post-build gate for those callers as well.
        print("Verifying generated APK...")
        report = inspect_apk(output_apk)
        problems = verify_report(report, opts)
        if problems:
            print("Error: generated APK failed verification:", file=sys.stderr)
            for problem in problems:
                print(f"  - {problem}", file=sys.stderr)
            return 1
    print(
        f"Verification passed: {sum(1 for f in report.features.values() if f.active)} "
        f"active feature report(s), 16KB={report.alignment_16k}, "
        f"signed={report.is_signed}, DEX checksums={report.dex_checksum_valid}"
    )

    # Only remove the installed package after a verified build exists.
    if args.uninstall and dev_id:
        print(f"Uninstalling {dev_id} package...")
        ok, msg = adb.uninstall_apk(dev_id)
        if not ok:
            print(f"Error: {msg}", file=sys.stderr)
            return 1
        print(f"Uninstall OK: {msg}")

    if args.install and dev_id:
        print(f"Installing {output_apk.name} to {dev_id}...")
        ok, msg = adb.install_apk(dev_id, output_apk, log_fn=print)
        if not ok:
            print(f"Error: {msg}", file=sys.stderr)
            return 1
        print(msg)

    if args.restore and args.install and dev_id:
        ok, msg = adb.restore_save(dev_id, Path(args.restore).expanduser())
        if not ok:
            print(f"Error: {msg}", file=sys.stderr)
            return 1
        print(f"Restore OK: {msg}")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="FWT Reborn - Offline Client Patcher & Modding Suite",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--gui", action="store_true", help="Launch Graphical User Interface (default if no args)")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {APP_VERSION}")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check-tools", action="store_true", help="Check Python dependencies, Android SDK Build-Tools and JDK tools, then exit")
    modes.add_argument("--inspect", type=str, help="Inspect specified APK and display patch report")
    modes.add_argument("--inspect-so", type=str, help="Inspect a standalone libfwt_local_server.so")
    modes.add_argument("--backup", action="store_true", help="Backup savegame from connected ADB device")
    parser.add_argument("--restore", type=str, metavar="JSON", help="Restore a savegame JSON (requires root; combine with --install to restore after build)")
    parser.add_argument("--uninstall", action="store_true", help="Uninstall com.nexon.fwar (wipes app data; combine with --install to reinstall)")
    parser.add_argument("--device", type=str, help="Target ADB device ID (e.g. 192.0.2.10:5555)")
    parser.add_argument("--input", "-i", type=str, help="Base input APK path")
    parser.add_argument("--output", "-o", type=str, help="Destination patched APK path")
    parser.add_argument("--keystore", type=str, help="Signing keystore path (default: keystore/fwt_reborn_lan.jks)")

    # Features
    parser.add_argument("--all", action="store_true", help="Enable all custom gameplay and localization patches (uses 50/30/20 summon and the 50%% server-side stamina debit; combine with --summon-rates for 70/20/10)")
    parser.add_argument(
        "--dev",
        action="store_true",
        help=(
            "Dev build master switch: enables reverse-engineering instrumentation "
            "and forces a *-dev.apk output (never distribute a dev build)"
        ),
    )
    parser.add_argument(
        "--dev-keep-version",
        action="store_true",
        help="Do not append '-dev' to android:versionName (keeps it identical to "
        "the release, for builds whose version string the game validates)",
    )
    parser.add_argument(
        "--dev-log",
        action="store_true",
        help="Log every embedded-server request/response to logcat (tag FWTR-DEV)",
    )
    parser.add_argument(
        "--dev-log-limit",
        type=int,
        default=1024,
        metavar="BYTES",
        help="Max bytes logged per message; 0 logs whole bodies (default 1024)",
    )
    parser.add_argument(
        "--dev-log-commands",
        type=str,
        default="",
        metavar="CSV",
        help=(
            "Reserved offline command filter (not implemented in-cave yet; the build "
            "logs all commands and warns)"
        ),
    )
    parser.add_argument(
        "--dev-counters",
        action="store_true",
        help="Track per-patch execution counters",
    )
    parser.add_argument(
        "--dev-marker",
        action="store_true",
        help="Log the build marker (version + short hash) at boot",
    )
    parser.add_argument(
        "--dev-log-response",
        action="store_true",
        help="Log the response body of every command (needs the dispatcher exit hook)",
    )
    parser.add_argument(
        "--dev-timing",
        action="store_true",
        help="Log slow embedded-server handlers (cntvct_el0 timing)",
    )
    parser.add_argument(
        "--dev-endpoint",
        action="store_true",
        help="Expose a DEV_DUMP command on the embedded server",
    )
    parser.add_argument("--campaign-gold", action="store_true", help="Enable 10x Campaign Gold & Drops")
    parser.add_argument("--campaign-xp", action="store_true", help="Enable 10x Campaign XP")
    parser.add_argument("--no-equip-drops", action="store_true", help="Remove equipment from stage drops and redistribute their weight to other drops")
    parser.add_argument(
        "--equipment-maze-drops",
        action="store_true",
        help="Equipment Maze 1-10 drops only equipment, from the full star-tier pool (every piece of the tier, hero-exclusive sets excluded) via the embedded equipreward table (03.27)",
    )
    parser.add_argument(
        "--tower-ranking-delay",
        action="store_true",
        help="Hide the Tower of Heaven and Tower of Dawn bot rankings until the last day of the week/month (UTC): Tower of Heaven bots appear on Sunday, Tower of Dawn bots on the last day of the month (17.01, included in --all)",
    )
    parser.add_argument(
        "--tower-weekly-reset",
        action="store_true",
        help="Reset Tower of Heaven floor clears every Monday 00:00 UTC so floor 1 is enterable again each week (17.02, included in --all)",
    )
    parser.add_argument("--gene-priority", action="store_true", help="Enable Hero Gene Drop Priority")
    summon = parser.add_mutually_exclusive_group()
    summon.add_argument("--summon-rates", action="store_true", help="Enable 70/20/10 Summon Rates (70%% 4*, 20%% 5*, 10%% 6*)")
    summon.add_argument("--summon-50-30-20", action="store_true", help="Enable 50/30/20 Summon Rates (50%% 4*, 30%% 5*, 20%% 6*)")
    parser.add_argument(
        "--tod-hell-six-star-sets",
        action="store_true",
        help="Add the three Tower-of-Dawn-exclusive 6-star sets (5505/5506/5507) to the "
        "six-star rotation catalogue (03.24). Opt-in, requires --summon-pool-completion, "
        "NOT included in --all.",
    )
    parser.add_argument("--summon-pool-completion", action="store_true", help="Append the 24 missing non-hero 4-star/5-star sets (7 + 17) to the normal and bonus server summon pools (03.23)")
    parser.add_argument("--expeditions", action="store_true", help="Enable 10x Expedition Rewards")
    parser.add_argument("--english", action="store_true", help="Enable English Localization")
    parser.add_argument("--event-discount", action="store_true", help="Enable 90%% Event Shop Discount")
    parser.add_argument("--event-gene-unlimited", action="store_true", help="Set hero-gene packs to 98x Event / 10x Honor+Ancient with a 232/day limit and fix the Unknown Paradise 6105 unlimited lock (02.04)")
    parser.add_argument("--event-limits-daily", action="store_true", help="Convert event-limited shop items (limit_type=3) to daily limits")
    parser.add_argument("--mythical-stone-shop", action="store_true", help="Add Mythical Stone to the Event Shop and increase the Balance Jade daily limit")
    parser.add_argument("--hero-shop-offers", action="store_true", help="Offer Evan and Alex genes and increase the Honor Shop diamond bundle")
    parser.add_argument("--surprise-transcendence-package", action="store_true", help="Offer 10 Ultimate and 10 Universal Transcendence Tickets for 500 diamonds in Surprise Sale package 2")
    parser.add_argument("--event-perfect-gene-1000", action="store_true", help="Sell 10 daily bundles of 100 Perfect Genes (1,000/day) in the Event Shop")
    parser.add_argument("--gemstone-shop", action="store_true", help="Replace the 3 Take Care of Summer pieces with Red/Green/Blue Gemstones (5 coins, 100/day) and fix Limited Edition order 21..30")
    parser.add_argument("--premium-shop-rebalance", action="store_true", help="Scale Starter Special Lv.6 Gem packs x10 (30/pack) and rebalance active packages across the 4 Premium Shop tabs")
    parser.add_argument("--costume-shop-discount", action="store_true", help="90%% crystal discount on all Costume Shop items including Lord costumes")
    parser.add_argument("--alex-awakening", action="store_true", help="Enable Alex's original Awakening and Destiny Lance")
    parser.add_argument("--alex-rebalance", action="store_true", help="Rebalance Alex Skills 1-3, Passive, and Destiny Lance 1-cell Thornbush")
    parser.add_argument("--alex-heros-mark", action="store_true", help="Give Alex a Hero's Mark (The Unbroken Lance): Destiny Lance +25%% per mark level and first-turn cast at Lv10; team-wide set effects")
    parser.add_argument("--sione-awakening", action="store_true", help="Enable Sione's original Awakening and Your worst nightmare")
    parser.add_argument("--sione-rebalance", action="store_true", help="Rebalance Sione's Passive (30k Attack stack) and add Poison terrain advantage")
    parser.add_argument("--sione-heros-mark", action="store_true", help="Give Sione a Hero's Mark (Black Bride's Book): Skill 1 +4%%-40%% and >=2 Scissors party set effects")
    parser.add_argument("--kitty-awakening", action="store_true", help="Enable Kitty's original Awakening (Overdrive Cannonball, Rock/Red stones, 6★ stat growth)")
    parser.add_argument("--endorsi-reflect-duration", action="store_true", help="Endorsi's Skill 2 (Compressed Shield) Damage Reflection lasts 2 turns instead of 1 (12.12)")
    parser.add_argument("--hero-flat-rebalance", action="store_true", help="Rescale flat bonuses for 53 heroes while preserving enemy skills (13.08, included in --all)")
    parser.add_argument("--hp-percent-buff-caps", action="store_true", help="Raise the caps of the %%HP Attack/Defense buffs with the flat-attribute rule (Attack x25, Defense x2: 375,000 / 250,000 / 10,000 / 12,000) (13.07)")
    parser.add_argument("--equipment-flat-rebalance", action="store_true", help="Rebalance every equipment set flat bonus with the issue #21 multipliers and the star factor (Attack x25, HP x28, Defense/Crit/Dodge x2, Hit x1.5, MP and MP regen x3, Final Power x50; 3/4-star 0.60, 5-star 0.75, 6-star 1.00), rounded up to the next multiple of 50 (Flat MP and MP regen: next multiple of 10) (03.18)")
    parser.add_argument("--equipment-mastery-counter-rebalance", action="store_true", help="Rebalance the remaining flat set bonuses (Mastery, Counter-attack rate and Counter-attack damage x2 times the star factor), rounded up to the next multiple of 50: 27 rows in 19 sets and 1 cap (03.19)")
    parser.add_argument("--set-ticket-completion", action="store_true", help="Add the 27 icon-bearing sets with no shop or other acquisition source (7 x 4-star, 18 x 5-star, 2 x 6-star) to the matching Event and Set Selection Ticket lists 10001-10006; hero-exclusive sets are opt-in via --hero-exclusive-set-tickets (03.20)")
    parser.add_argument("--alchemy-points-half", action="store_true", help="Halve the alchemy points a recycled equipment gives (kBase/kBonus tables at 0x674E48/0x674F68): with recycle_six_star the loop returned ~5 six-star pieces per 8 recycled, this cuts it to ~2 (03.29)")
    parser.add_argument("--fast-inventory-expansion", action="store_true", help="Grant +100 inventory slots per purchase for 100 crystals up to the stock caps: Equipment 1,000, Monster 600, Rune 200, Friend 500 (03.30, included in --all)")
    parser.add_argument("--sia-difficulty-consistency", action="store_true", help="Normalize Sia Hard/Hell rewards, CP/levels and Geumhwa first clears/monster composition to the complete-island package (15.01, included in --all)")
    parser.add_argument("--phamise-hard-hell", action="store_true", help="Keep the solo Hella stage 9-1 at stock strength and add the island's 16 Hard/Hell stages, 132 monsters, 16 client map bundles, routes, rewards and first clears (15.02, included in --all)")
    parser.add_argument("--ark-hard-hell", action="store_true", help="Add Normal/Hard/Hell for the first continent (Ark): 123 stages, 246 difficulty rows and rewards, routes, first clears, and reuse the Normal map for the missing difficulty bundles while scaling enemies and drops (16.01, included in --all)")
    parser.add_argument("--hero-exclusive-set-tickets", action="store_true", help="Add the 6 hero-exclusive (single-hero) icon-bearing sets with no Premium Shop or other shop source (1 x 4-star, 5 x 5-star) to the matching Event and Set Selection Ticket lists; opt-in and NOT included in --all (03.22)")
    parser.add_argument("--equipment-book-all-sets", action="store_true", help="Clear the collection-hide flag in equiphidetable for the 5 icon-bearing sets (leaving the 5 icon-less cut-content sets hidden) so they are listed in the Equipment Book (03.21)")
    parser.add_argument("--transcend-4-5-star-26", action="store_true", help="Allow 4-star and 5-star equipment to transcend from +15 to +26 by raising transcendtable _transcendMax to 16 and cloning the 594 6-star +16..+26 transcendenchant rows at stock 60%%/75%% scaling (1,188 added rows) (03.31)")
    parser.add_argument("--kitty-rebalance", action="store_true", help="Rebalance Kitty Skills 1-3, Passive (+0.5%%-5%% Atk/enemy, +1%%-10%% on Lava terrain, 2%%-20%% MAX HP heal every turn) and add Lava terrain advantage")
    parser.add_argument("--kitty-heros-mark", action="store_true", help="Give Kitty a Hero's Mark (Molten Core): >=2 Lava party +10%% ATK & +10%% Final Skill Power; Lv10 turns all Kitty skills' tiles into Lava")
    parser.add_argument("--lucas-awakening", action="store_true", help="Enable Lucas's original Awakening (Waaagaaarrrrr, Paper/Blue stones, 6-star stat growth)")
    parser.add_argument("--lucas-rebalance", action="store_true", help="Rebalance Lucas Skills 1-3 and Passive (160%%/180%%/205%% max damage scaling to Lv10, 2,000/5,000 flat defense ignore with 2+/4+ Infected, Woryeong Skill 2 geometry on Skill 3, enemy/ally infection, party max-HP Attack buff at 3+ Infected, 25%% enemy Defense down within 1 tile at 3+ Infected, 5-Infected wing zombie)")
    parser.add_argument("--lucas-heros-mark", action="store_true", help="Give Lucas a Hero's Mark (Kraaagrr?): Skill 2 +1.5%%-15%% damage and +0.5%%-5%% max-HP Attack buff; >=2 Balance party +10%% Final Skill Power and ignore 4,000 enemy Defense")
    parser.add_argument("--mp-gem-bonus", action="store_true", help="Enable Max MP bonus from MP gems via StatContainer.GetMaxMPBonusConstant client hook (opt-in; not included in --all)")
    parser.add_argument("--awake-animation-clips", action="store_true", help="Inject donor simplified Awake animations (Paladin_Skill3 / Scione_Skill3 / AndroidGirl_Skill3) for Alex, Sione and Kitty")
    parser.add_argument("--basic-skill-max", action="store_true", help="Basic skills 1-4 advance toward Lv. 10 in one click using one gene type per request")
    parser.add_argument("--rune-reveal", action="store_true", help="Newly granted 4★ runes arrive at Pink +12 with all 4 random attributes immediately revealed (1★–3★ stay stock)")
    parser.add_argument("--rune-max-upgrade", action="store_true", help="Normal gold rune upgrade jumps straight to 5★ +15 with forced success (guaranteed upgrade stays +12)")
    parser.add_argument("--rune-guaranteed-15", action="store_true", help="Guaranteed rune upgrade (+12 button) jumps straight to 5★ +15 instead of +12 (opt-in; not included in --all)")
    parser.add_argument("--equipment-guaranteed-10", action="store_true", help="Equipment Guaranteed Enhancement reaches +10 in one click instead of stopping at +9")
    parser.add_argument("--soulgear-enhance-max", action="store_true", help="Soul Gear Enhance jumps to +10 in one click, charging total remaining gold + Soul Stones")
    parser.add_argument("--soulgear-upgrade-max", action="store_true", help="Soul Gear Upgrade jumps to level 5 in one click at first-step price")
    parser.add_argument("--costume-enchant-max", action="store_true", help="Costume Enchant jumps to +10 in one click at first-step price")
    parser.add_argument("--costume-upgrade-max", action="store_true", help="Costume Upgrade jumps to level 5 in one click at first-step price")
    parser.add_argument("--costume-packages-all", action="store_true", help="Give one copy of each eligible owned costume from packages 3 and 4, up to ten times daily per package")
    parser.add_argument(
        "--recycle-six-star",
        action="store_true",
        help=(
            "Recycling keeps the native equipment reward and grants a 6★ "
            "piece (grade 5 + secret grade 3); included in --all"
        ),
    )
    parser.add_argument("--energy-flask-x10", action="store_true", help="Energy Flask awards 1000 stamina instead of 100 (keeps the 12-15h and 18-21h windows)")
    parser.add_argument("--energy-flask-5h", action="store_true", help="Extend Energy Flask claim windows from 3 hours to 5 hours (12:00-17:00 and 18:00-23:00)")
    parser.add_argument("--max-stamina-999k", action="store_true", help="Raise client MaxStamina cap from 30,000 to 1,048,576 (>999,999)")
    parser.add_argument("--story-skip-button", action="store_true", help="Show the native dungeon Skip button during Story (SubScenario) dialogues")
    parser.add_argument("--option-max-attributes", action="store_true", help="Option-change potions roll with the maximum quality bias (best attributes)")
    parser.add_argument("--trait-max-quality", action="store_true", help="Hero Trait (potential) rolls always land on the highest grade (pink / grade 5) while keeping attribute odds")
    parser.add_argument("--trait-allow-duplicates", action="store_true", help="Allow rolling hero Trait types already saved in other slots (e.g. multiple +Crit Rate slots)")
    parser.add_argument("--trait-multi-unique", action="store_true", help="Prevent multi-roll hero Trait batches from returning duplicate attribute types in the same roll list")
    parser.add_argument("--trait-immunity-weight-x2", action="store_true", help="Double immunity Trait roll weights in Slots 3, 4, and 5 (20,000 vs 10,000 normal stats)")
    parser.add_argument("--rune-box-random-type", action="store_true", help="The 4-star random rune box rolls any of the three basic rune types instead of a single rejected one")
    parser.add_argument("--soulgear-enchant-always", action="store_true", help="Gold-paid soulgear enchant succeeds every time (soulgear upgrade has no roll)")
    parser.add_argument("--equipment-single-mod-stone", action="store_true", help="Charge one Modification Stone per equipment option change regardless of locked lines")
    parser.add_argument("--equipment-percent-options", action="store_true", help="Remove flat equipment option rolls; only percentage options (+X%%) are drawn")
    parser.add_argument("--equipment-upgrade-10-guarantee", action="store_true", help="Make the +9 -> +10 equipment upgrade succeed on the first attempt")
    parser.add_argument("--rune-box-random-roll", action="store_true", help="Rune box draws its slot and type randomly again (the dev's deterministic roll is kept for grade/quality and the fourth attribute)")
    parser.add_argument("--rune-quality-factor", type=int, default=None, metavar="N", help="Scale rune attribute mastery bias by N (450 * N, capped at 10000) and exclude fixed-value attributes; N=0 disables both changes")
    parser.add_argument("--rune-option-quality", action="store_true", help="Rune rolls always use the maximum Lord mastery weight row")
    parser.add_argument("--rune-upgrade", action="store_true", help="Rune upgrades +12..+15 always succeed and cost a tenth of the gold")
    parser.add_argument("--gold-cylinder-x10", action="store_true", help="Gold Cylinder yields 10x gold per collection")
    parser.add_argument("--mana-cylinder-x10", action="store_true", help="Mana Stone Compactor yields 10x mana per charge")
    parser.add_argument("--event-coin-x10", action="store_true", help="Enable 10x Event Coin Drop on Campaign Stages")
    parser.add_argument("--campaign-shop-discount", action="store_true", help="Enable 90%% discount across campaign shops (Honor, Ancient Coins, Guild Raid, Unknown Paradise, and Friend Shop)")
    parser.add_argument("--mode-drops-x10", action="store_true", help="Enable 10x drops across 6 game modes (Unknown Paradise, Battle of Honor, Dimension Breakthrough, Pit of Nephthys, Sky Library, Lost Island); Battle of Honor rank points are fixed at 100 on victory")
    parser.add_argument("--devil-boost-x10", action="store_true", help="Multiply the Devil's Soul EXP-synthesis boost by 10 (2x -> 20x)")
    parser.add_argument("--guild-raid-mercenary", action="store_true", help="Allow selecting own mercenary with equipment and stats in Guild Raid")
    parser.add_argument("--guild-raid-reward-x10", action="store_true", help="Multiply the Guild Raid daily/weekly rank reward mails (items + gold) by 10")
    parser.add_argument(
        "--guild-raid-fire-support",
        action="store_true",
        help="Make Fire Support deal 100%% maxHp to minions and auto-cast only once at least one minion is present on the map when reserved",
    )
    parser.add_argument(
        "--guild-raid-skills-max",
        action="store_true",
        help="Max the other 3 Guild Raid skills (1M Shelling boss dmg, 100%% 1-hit DR/HP/MP, 20 debuffs dispelled)",
    )
    parser.add_argument(
        "--guild-raid-boss-no-counter",
        action="store_true",
        help="Set Guild Raid boss counterattack rate to 0%% (down from 300 / 3%%)",
    )
    parser.add_argument(
        "--guild-raid-boss-no-debuff-resist",
        action="store_true",
        help="Set Guild Raid boss DR (damage reduction / defence) to 0%% across all spawn levels; this is NOT debuff resistance",
    )
    parser.add_argument(
        "--guild-raid-boss-no-immunities",
        action="store_true",
        help="Remove Decrease Defense, HP%% DMG, and Weakening immunities from all Guild Raid bosses",
    )
    parser.add_argument(
        "--guild-raid-boss-no-resist",
        action="store_true",
        help="Zero the Guild Raid bosses' debuff resistance (effect 127, id 36179971) so non-immune debuffs always land",
    )
    parser.add_argument(
        "--guild-raid-protection-persist",
        action="store_true",
        help="Make Absolute Protection reduce every hit on protected allies until its turn expiry instead of only the first hit",
    )
    parser.add_argument(
        "--guild-raid-set-buffs",
        action="store_true",
        help=(
            "Buff Hail to the Lord! (2pc 5%% Final Skill Power; 3pc 8,000 Attack "
            "and 10%% Guild Raid score) and Peace of Mind (2pc ignores 30,000 "
            "enemy Defense; 3pc keeps +2 turns and adds 40%% reflection), both "
            "Dark Fortress-only"
        ),
    )
    parser.add_argument("--single-black-hammer", action="store_true", help="Use 1 black hammer per +16..+26 transcendence attempt")
    parser.add_argument("--equipment-tier-upgrades", action="store_true", help="Use one hammer to complete an equipment transcendence tier")
    parser.add_argument("--multi-extraction-expanded", action="store_true", help="Multi Extraction: add 4-star/5-star grade rows and Unique/Legendary quality rows, raise the batch cap from 25 to 99")
    parser.add_argument("--single-gem-fang", action="store_true", help="Use 1 Dragon Fang to open all 3 equipment gem slots at once")
    parser.add_argument("--upgrade-no-fail", action="store_true", help="Make equipment upgrades above +20 always succeed (no insurance card needed)")
    parser.add_argument("--sacred-lands-restore", action="store_true", help="Restore the Sacred Lands set: fix its client grade and add it to the set selection tickets")
    limit_break_group = parser.add_mutually_exclusive_group()
    limit_break_group.add_argument("--limit-break-cost-tenth", action="store_true", help="Reduce hero limit break (Awake) gold and material cost by 90%%")
    limit_break_group.add_argument("--limit-break-cost-fixed", action="store_true", help="Charge a flat 1,000,000 gold and 100 Balance Jade for every hero limit break (overrides the 90%% discount)")
    parser.add_argument("--limit-break-step-10", action="store_true", help="Open +10 levels per hero limit break up to Lv 120 (70->80->90->100->110->120)")
    parser.add_argument(
        "--merlin-auto-support",
        action="store_true",
        help="When Merlin is in Slot 1 in Auto Mode, cast Magic infusion on reachable allies whose Awakening skill cooldown is 1 (prioritizes skills over bonus cells, strongest-Awakening tie-break)",
    )
    parser.add_argument("--coocoo-exp-x2", action="store_true", help="Always apply the x2 EXP bonus when leveling heroes with coocoos")
    parser.add_argument("--coocoo-level-x2", action="store_true", help="Double the coocoo levels dropped by the 30 Coocoo Garden / Pit of Nephthys stages (final stage 220 -> 440)")
    parser.add_argument(
        "--ship-parts-90-off",
        "--ship-parts-half",
        dest="ship_parts_90_off",
        action="store_true",
        help="Reduce Unknown Paradise battleship part gold upgrade costs by 90%% (--ship-parts-half is kept as a legacy alias)",
    )
    parser.add_argument("--crystal-skill-90-off", action="store_true", help="Reduce Unknown Paradise core crystal upgrade costs by 90%% (50 -> 5 Kraken Scales)")
    parser.add_argument("--worldboss-full-ship-repair", action="store_true", help="Restore full ship HP on successful Unknown Paradise repair")
    parser.add_argument("--gem-mining-x10", action="store_true", help="Award 10 gems per paid gem-mining roll (20 crystals), same gem type")
    parser.add_argument("--gem-level6", action="store_true", help="Gems obtained or bought in the lobby gem screen are level 6 instead of level 1")
    parser.add_argument("--gem-mining-types", action="store_true", help="Restrict gem-mining rolls to MP, Counter Rate, Counter Damage, Dodge and Hit Rate")
    parser.add_argument("--gem-upgrade-gold-half", action="store_true", help="Halve the gold fee charged by lobby gem upgrades")
    parser.add_argument("--gem-upgrade-buttons", action="store_true", help="Gem Upgrade +/- buttons: hold to repeat and minus from 0 jumps to the maximum gem count (issue #20)")
    parser.add_argument("--stamina-cost-half", action="store_true", help="Server-side 50%% dungeon stamina debit (used by --all; the client may still display/validate the full cost)")
    parser.add_argument("--stamina-potion-1000", action="store_true", help="Make normal Stamina Potions restore 1000 points instead of max stamina")
    parser.add_argument("--lan", type=parse_lan_endpoint, metavar="IP[:PORT]", help="Redirect loopback to LAN server (e.g. 192.0.2.20:8010)")
    parser.add_argument("--no-16k", action="store_true", help="Disable 16 KB page-alignment (use 4 KB)")
    parser.add_argument("--install", action="store_true", help="Install patched APK to device via ADB after building")
    parser.add_argument("--no-backup", action="store_true", help="Skip the automatic pre-install save backup (dangerous)")
    parser.add_argument("--force", action="store_true", help="Allow patching a non-reference APK (advanced, unsafe)")

    return parser


def _launch_gui() -> int:
    try:
        from gui.main_window import MainWindow
    except Exception as exc:
        print(f"Error: could not start GUI: {exc}", file=sys.stderr)
        return 1
    try:
        app = MainWindow(project_root=PROJECT_ROOT)
        app.mainloop()
    except Exception as exc:
        print(
            f"Error: could not start GUI: {exc} "
            "(is a graphical display available? Use the CLI flags for headless builds.)",
            file=sys.stderr,
        )
        return 1
    return 0


_STANDALONE_MODE_DESTS = frozenset({
    "help",
    "restore",
    "uninstall",
    "device",
    "gui",
    "version",
    "check_tools",
    "inspect",
    "inspect_so",
    "backup",
})


def _standalone_mode_conflict(args: argparse.Namespace, parser: argparse.ArgumentParser) -> str | None:
    """Refuses build/feature flags combined with standalone --uninstall/--restore."""
    if not ((args.uninstall or args.restore) and not args.install):
        return None
    if args.restore and args.uninstall:
        return "--restore and --uninstall cannot be combined without --install."
    for action in parser._actions:
        dest = action.dest
        if dest in _STANDALONE_MODE_DESTS:
            continue
        value = getattr(args, dest, None)
        if value != action.default and value not in (None, False, ""):
            flag = "--" + dest.replace("_", "-")
            mode = "--restore" if args.restore else "--uninstall"
            return (
                f"{flag} cannot be combined with standalone {mode}; "
                f"add --install to rebuild and install the APK."
            )
    return None


def main() -> int:
    _configure_console()
    _load_env_file()
    parser = build_parser()
    if len(sys.argv) == 1:
        return _launch_gui()

    args = parser.parse_args()
    conflict = _standalone_mode_conflict(args, parser)
    if conflict:
        print(f"Error: {conflict}", file=sys.stderr)
        return 2
    if not args.device:
        args.device = os.environ.get("FWT_DEVICE") or None
    if args.gui:
        if len(sys.argv) > 2:
            parser.error("--gui cannot be combined with other options")
        return _launch_gui()

    try:
        return run_cli(args)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        if os.environ.get("FWT_DEBUG"):
            raise
        return 1


if __name__ == "__main__":
    sys.exit(main())
