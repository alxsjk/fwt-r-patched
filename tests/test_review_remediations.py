"""Regression tests for the v2.5.78 code-review remediations."""

from __future__ import annotations

import hashlib
import json
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_cli_parser_help_imports_without_optional_asset_dependencies() -> None:
    script = """
import importlib.abc
import sys

BLOCKED = {"keystone", "capstone", "elftools", "UnityPy", "cryptography", "PIL"}


class Blocker(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCKED:
            raise ImportError(f"blocked optional dependency: {name}")
        return None


sys.meta_path.insert(0, Blocker())
import fwt_patcher

parser = fwt_patcher.build_parser()
assert "--check-tools" in parser.format_help()
print("ok")
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_dev_output_marker_uses_boundary_not_substring(tmp_path: Path) -> None:
    from core.core_patches import is_dev_output_path

    assert is_dev_output_path("my-device.apk") is False
    assert is_dev_output_path("app-developer.apk") is False
    assert is_dev_output_path("FWT-x-dev.apk") is True
    assert is_dev_output_path("FWT-x-dev-2.5.78.apk") is True
    assert is_dev_output_path(tmp_path / "FWT-Reborn-Patched-2.5.78-release.apk") is False


def test_smali_const_wide_uses_long_suffix_above_32_bit_range() -> None:
    from core.dex_smali import _replace_const_wide_literal

    for value in (0x8000_0000, 0x1_0000_0000):
        upgraded = _replace_const_wide_literal(
            "    const-wide/32 v0, 0x33e23c58\n", "0x33e23c58", value
        )
        assert upgraded.strip() == f"const-wide v0, 0x{value:x}L"


def test_shop_contents_price_state_detects_stock_discounted_and_unknown() -> None:
    from core.apk_tooling import _shop_contents_price_state

    stock = [{"_content": 2, "_purchaseNum": 3000}]
    discounted = [{"_content": 2, "_purchaseNum": 300}]
    unknown = [{"_content": 2, "_purchaseNum": 123}]
    assert _shop_contents_price_state(stock, 2) is False
    assert _shop_contents_price_state(discounted, 2) is True
    assert _shop_contents_price_state(unknown, 2) is None
    assert _shop_contents_price_state([], 2) is None


def test_rune_upgrade_profile_rejects_partial_patch() -> None:
    from core.apk_tooling import RUNE_UPGRADE_CLIENT_STOCK, _rune_upgrade_profile_from_rows

    def _row(level: int, patched: bool) -> dict[str, object]:
        stock_failures, stock_costs = RUNE_UPGRADE_CLIENT_STOCK[level]
        failures: tuple[int, ...] = stock_failures
        costs: tuple[int, ...] = stock_costs
        row: dict[str, object] = {"_baseRuneEnchant": level, "_goldCost": 0}
        if patched:
            failures = (0,) * 6
            costs = tuple(value // 10 for value in costs)
        for index, (failure, cost) in enumerate(zip(failures, costs, strict=True), start=1):
            row[f"_failProb{index}"] = failure
            field = "_goldCost" if index == 1 else f"_goldCost{index}"
            row[field] = cost
        return row

    all_stock = [_row(level, False) for level in (12, 13, 14)]
    all_patched = [_row(level, True) for level in (12, 13, 14)]
    partial = [_row(12, False), _row(13, True), _row(14, False)]
    assert _rune_upgrade_profile_from_rows(all_stock)[0] == "stock"
    assert _rune_upgrade_profile_from_rows(all_patched)[0] == "patched"
    assert _rune_upgrade_profile_from_rows(partial)[0] is None


def test_shifted_pt_load_inspection_reads_raw_offsets() -> None:
    from core.core_patches import ELF_SEGMENTS
    from core.fast_inventory_expansion import PATCH_SITES
    from core.patch_inspector import inspect_native_so

    shift = 0x10000
    header = bytearray(64 + 56 * len(ELF_SEGMENTS))
    header[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<H", header, 18, 183)
    struct.pack_into("<Q", header, 32, 64)
    struct.pack_into("<HH", header, 54, 56, len(ELF_SEGMENTS))
    max_end = 0
    for index, (start, end, bias) in enumerate(ELF_SEGMENTS):
        dest = start - bias
        file_offset = dest + (shift if bias else 0)
        struct.pack_into(
            "<IIQQQQQQ",
            header,
            64 + index * 56,
            1,
            5,
            file_offset,
            start,
            0,
            end - start,
            end - start,
            1,
        )
        max_end = max(max_end, file_offset + end - start)
    raw = bytearray(max_end)
    # Header/segment 1 content (the ELF header lives at the start of segment 1).
    raw[: len(header)] = header
    for site in PATCH_SITES:
        bias = 0
        for start, _end, seg_bias in ELF_SEGMENTS:
            if site.vaddr >= start:
                bias = seg_bias
        canonical_off = site.vaddr - bias
        raw_off = canonical_off + (shift if bias else 0)
        raw[raw_off : raw_off + len(site.target)] = site.target
    reports = inspect_native_so(bytes(raw))
    assert reports["fast_inventory_expansion"].active is True


def test_validate_force_rejects_reference_only_flags_early() -> None:
    from core.core_patches import PatchOptions, validate_patch_options

    for opts in (
        PatchOptions(basic_skill_max=True, allow_unknown=True),
        PatchOptions(rune_reveal=True, allow_unknown=True),
        PatchOptions(equipment_guaranteed_10=True, allow_unknown=True),
    ):
        with pytest.raises(ValueError, match="cannot be used with --force"):
            validate_patch_options(opts)


def test_cli_standalone_mode_conflicts() -> None:
    import fwt_patcher

    parser = fwt_patcher.build_parser()
    assert fwt_patcher._standalone_mode_conflict(
        parser.parse_args(["--uninstall", "--all"]), parser
    )
    assert fwt_patcher._standalone_mode_conflict(
        parser.parse_args(["--restore", "save.json", "--all"]), parser
    )
    assert fwt_patcher._standalone_mode_conflict(
        parser.parse_args(["--uninstall", "--restore", "save.json"]), parser
    )
    assert fwt_patcher._standalone_mode_conflict(
        parser.parse_args(["--uninstall", "--install", "--all"]), parser
    ) is None
    assert fwt_patcher._standalone_mode_conflict(
        parser.parse_args(["--uninstall"]), parser
    ) is None


def test_adb_package_state_uses_pm_list_packages() -> None:
    from core.apk_tooling import AdbHelper

    adb = AdbHelper("adb")
    calls: list[list[str]] = []
    outputs = ["package:com.nexon.fwar\n", ""]

    def fake_run_cmd(args: list[str], timeout: int = 30) -> tuple[int, str, str]:
        del timeout
        calls.append(args)
        return 0, outputs.pop(0), ""

    adb.run_cmd = fake_run_cmd  # type: ignore[method-assign]
    assert adb.package_state("serial") == "installed"
    assert adb.package_state("serial") == "not_installed"
    assert all("list" in args for args in calls)
    assert all("path" not in args for args in calls)


def test_repack_refuses_dev_input_as_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import core.apk_tooling as apk_tooling
    from core.apk_tooling import ToolPaths, repack_and_sign_apk
    from core.core_patches import PatchOptions

    monkeypatch.setattr(apk_tooling, "ensure_local_keystore", lambda *_args: None)
    apk = tmp_path / "dev-input.apk"
    with zipfile.ZipFile(apk, "w") as archive:
        archive.writestr("lib/arm64-v8a/libfwt_local_server.so", b"so")
        archive.writestr("classes8.dex", b"dex")
        archive.writestr("assets/fwt_re_patched_build_type.txt", b"dev")
    tools = ToolPaths(zipalign="zipalign", apksigner="apksigner", keytool="keytool")
    with pytest.raises(RuntimeError, match="dev build"):
        repack_and_sign_apk(
            apk,
            tmp_path / "release.apk",
            PatchOptions(align_16k=False),
            tools,
            tmp_path / "key.jks",
        )


def test_dev_log_limit_requires_dev_master_switch() -> None:
    from core.core_patches import DevOptions

    with pytest.raises(ValueError, match="dev master switch"):
        DevOptions(enabled=False, log_body_limit=2048).validate()


def test_plaintext_datatable_needs_no_aes_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.apk_tooling import _decrypt_datatable, _encrypt_datatable

    for name in (
        "FWT_DATATABLE_CRYPT_KEY",
        "FWT_DATATABLE_CRYPT_IV",
        "FWT_DATATABLE_CRYPT_KEY_REVERSED",
        "FWT_DATATABLE_CRYPT_IV_REVERSED",
    ):
        monkeypatch.delenv(name, raising=False)
    payload = b"UnityFS\x00plaintext-bundle"
    clear, key, iv = _decrypt_datatable(payload)
    assert (clear, key, iv) == (payload, "", "")
    assert _encrypt_datatable(clear, key, iv) == payload


def test_rewrite_zip_entries_is_atomic_on_failure(tmp_path: Path) -> None:
    from core.apk_tooling import _rewrite_zip_entries_to_file

    source = tmp_path / "source.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("a.txt", b"old")
    output = tmp_path / "output.zip"
    output.write_bytes(b"PREVIOUS-GOOD")
    with pytest.raises(ValueError, match="missing expected"):
        _rewrite_zip_entries_to_file(source, {"missing.txt": b"new"}, output)
    assert output.read_bytes() == b"PREVIOUS-GOOD"
    # Rewriting in place is also safe (temp file + atomic replace).
    _rewrite_zip_entries_to_file(source, {"a.txt": b"new"}, source)
    with zipfile.ZipFile(source) as archive:
        assert archive.read("a.txt") == b"new"


def test_sione_and_kitty_asset_modules_fail_closed_on_empty_archive() -> None:
    import contextlib
    import io

    from core.kitty_awakening_assets import inspect_kitty_awakening_assets
    from core.kitty_rebalance import inspect_kitty_rebalance_assets
    from core.sione_awakening_assets import inspect_sione_awakening_assets
    from core.sione_heros_mark import inspect_sione_heros_mark_assets

    empty = zipfile.ZipFile(io.BytesIO(), "w")
    try:
        for inspector in (
            inspect_sione_heros_mark_assets,
            inspect_sione_awakening_assets,
            inspect_kitty_awakening_assets,
            inspect_kitty_rebalance_assets,
        ):
            with contextlib.suppress(KeyError, ValueError):
                assert inspector(empty) is False
    finally:
        empty.close()


def test_sione_heros_mark_apply_is_idempotent_on_reference(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    from core.sione_heros_mark import apply_sione_heros_mark_native

    so, _dex = reference_buffers
    once = apply_sione_heros_mark_native(so, so)
    twice = apply_sione_heros_mark_native(so, once)
    assert twice == once


def test_kitty_heros_mark_apply_is_idempotent_on_reference(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    from core.kitty_heros_mark import apply_kitty_heros_mark_native

    so, _dex = reference_buffers
    once = apply_kitty_heros_mark_native(so, so)
    twice = apply_kitty_heros_mark_native(so, once)
    assert twice == once


def test_sione_kitty_asset_mutators_reject_preexisting_rows() -> None:
    from core.kitty_awakening_assets import KITTY_FIVE
    from core.kitty_awakening_assets import _mutate_rebirth as kitty_rebirth
    from core.kitty_rebalance import _lv_curve, _s2_slots
    from core.sione_awakening_assets import SIONE_FIVE
    from core.sione_awakening_assets import _mutate_rebirth as sione_rebirth
    from core.sione_heros_mark import _mutate_soulgear

    with pytest.raises(ValueError, match="Preexisting Sione"):
        sione_rebirth([{"_creatureId": SIONE_FIVE}], "test.unity3d")
    with pytest.raises(ValueError, match="Preexisting Kitty"):
        kitty_rebirth([{"_creatureId": KITTY_FIVE}], "test.unity3d")
    with pytest.raises(ValueError, match="Missing Evan"):
        _mutate_soulgear([], "test.unity3d")
    low, step = _lv_curve((0.01, 0.1))
    assert low == pytest.approx(0.01)
    assert step > 0
    assert set(_s2_slots()) >= {"_effect01", "_effect02", "_effect03", "_effect04"}


def test_register_release_self_heals_stale_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tools import register_release

    apk = tmp_path / "FWT-Reborn-Patched-2.5.78-release.apk"
    apk.write_bytes(b"apk")
    digest = hashlib.sha256(apk.read_bytes()).hexdigest()
    monkeypatch.setattr(register_release, "OUTPUT", tmp_path)
    monkeypatch.setattr(register_release, "REGISTRY", tmp_path / "releases.json")
    monkeypatch.setattr(register_release, "TABLE", tmp_path / "RELEASES.md")
    entry = {
        "date": "2026-12-28 20:00",
        "version": "2.5.78",
        "kind": "release",
        "file": "FWT-Reborn-Patched-2.5.78-release.apk",
        "bytes": 3,
        "sha256": digest,
        "features": ["all"],
        "notes": "line1\nline2|pipe",
    }
    (tmp_path / "releases.json").write_text(
        json.dumps({"releases": [entry]}), encoding="utf-8"
    )
    monkeypatch.setattr(register_release, "load_registry", lambda: [entry])
    monkeypatch.setattr(register_release, "validate_release_apk", lambda *_a, **_k: None)
    monkeypatch.setattr(sys, "argv", ["register_release.py", str(apk)])
    register_release.main()
    table = (tmp_path / "RELEASES.md").read_text(encoding="utf-8")
    assert "line1 line2\\|pipe" in table
