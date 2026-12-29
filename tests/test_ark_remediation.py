"""Unit and reference-APK checks for Feature 16.01 (Ark Hard/Hell)."""
from __future__ import annotations

import io
import struct
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core import ark_remediation as ark
from core import sia_remediation as sia
from core.core_patches import (
    EXPECTED_PATCH_COUNTS,
    IDEMPOTENT_PATCHES,
    PatchOptions,
    apply_all_patches,
    validate_cave_layout,
)
from core.patch_inspector import expected_feature_keys, inspect_native_so


def _reward_normal() -> dict[str, Any]:
    return {
        "_dgId": 0x101010,
        "_mainRewardCreaturerexp": 100,
        "_mainRewardPlayerexp": 10,
        "_rewardManastoneMin": 2,
        "_rewardManastoneMax": 4,
        "_rewardEnergy": 1,
        "_rewardItemChance": 35,
        "_rewardItemTable": 16,
    }


def test_stage_ids_use_decimal_digits_and_energy_curve() -> None:
    assert len(ark.ARK_COMBAT_STAGE_IDS) == 123
    assert len(set(ark.ARK_COMBAT_STAGE_IDS)) == 123
    assert ark._ark_stage_id(0x101, 1) == 0x101010
    assert ark._ark_stage_id(0x101, 9) == 0x101090
    assert ark._ark_stage_id(0x101, 10) == 0x101100
    assert ark._ark_stage_id(0x101, 12) == 0x101120
    assert ark._ark_stage_id(0x111, 3) == 0x111030
    assert all(ark._ark_energy_stage(0x105, stage) for stage in (4, 8, 12))
    assert not ark._ark_energy_stage(0x105, 1)
    assert ark._ark_energy_stage(0x111, 3)
    assert ark._ark_stage_number(0x101011) == 1
    assert ark._ark_stage_number(0x101121) == 12


def test_ark_reward_package_matches_sia_curve() -> None:
    normal = _reward_normal()
    hard = ark._ark_expected_reward_row(normal, 0x101041, 1, 4, 0x101)
    assert hard["_mainRewardCreaturerexp"] == 3100
    assert hard["_mainRewardPlayerexp"] == 20
    assert hard["_rewardManastoneMin"] == 4
    assert hard["_rewardManastoneMax"] == 8
    assert hard["_rewardEnergy"] == 2
    assert hard["_rewardItemChance"] == 24
    assert hard["_rewardItemTable"] == 114

    hell = ark._ark_expected_reward_row(normal, 0x111032, 2, 3, 0x111)
    assert hell["_mainRewardCreaturerexp"] == 5100
    assert hell["_mainRewardPlayerexp"] == 30
    assert hell["_rewardEnergy"] == 2
    assert hell["_rewardItemChance"] == 28
    assert hell["_rewardItemTable"] == 114

    non_boss = ark._ark_expected_reward_row(normal, 0x102011, 1, 1, 0x102)
    assert non_boss["_rewardEnergy"] == 1
    assert non_boss["_rewardItemChance"] == 24


def test_ark_monster_curve_treats_negative_rates_as_default() -> None:
    normal_sentinel = {
        "_monsterId": (0x101010 << 8) | 1,
        "_level": 3,
        "_hpRate": -1.0,
        "_apRate": -1.0,
    }
    target = {"_monsterId": (0x101011 << 8) | 1}
    fallback = ark._ark_monster_fallback([normal_sentinel])
    by_ordinal = {1: normal_sentinel}
    hard = ark._ark_monster_target_stats(
        target, by_ordinal, fallback, 1
    )
    assert hard[0] == 253
    assert hard[1] == pytest.approx(1.8)
    assert hard[2] == pytest.approx(1.2)
    hell = ark._ark_monster_target_stats(
        target, by_ordinal, fallback, 2
    )
    assert hell[0] == 503
    assert hell[1] == pytest.approx(1.8)
    assert hell[2] == pytest.approx(1.2)

    # Positive Normal rates still receive the ×1.8 / ×1.2 curve; an extra
    # Hard/Hell ordinal uses the stage's highest effective Normal rate.
    normal_positive = {
        "_monsterId": (0x101010 << 8) | 1,
        "_level": 100,
        "_hpRate": 2.5,
        "_apRate": 1.5,
    }
    fallback = ark._ark_monster_fallback([normal_sentinel, normal_positive])
    extra = ark._ark_monster_target_stats(
        {"_monsterId": (0x101011 << 8) | 7},
        {1: normal_sentinel, 2: normal_positive},
        fallback,
        1,
    )
    assert extra[0] == 350
    assert extra[1] == pytest.approx(4.5)
    assert extra[2] == pytest.approx(1.8)


def test_ark_recommended_cp_scales_with_difficulty() -> None:
    normal = {
        "_dgId": 0x101010,
        "_miNo": 0,
        "_strategy": 0,
        "_combatpower": 7100,
        "_recomLevel": 4,
    }
    hard = ark._ark_expected_dungeon_row(normal, 0x101011, 1)
    hell = ark._ark_expected_dungeon_row(normal, 0x101012, 2)
    assert hard["_combatpower"] == 17750
    assert hell["_combatpower"] == 21300
    assert hard["_recomLevel"] == 4
    assert hell["_recomLevel"] == 4
    # Integer rounding is half-up, not banker's rounding.
    assert sia.scaled_combat_power(101, 1) == 253
    assert sia.scaled_combat_power(101, 2) == 303


def test_ark_server_code_geometry() -> None:
    pytest.importorskip("keystone")
    validate_cave_layout()
    variants = [
        ark._ark_server_code(chain, xp) for chain in (False, True) for xp in (1, 10)
    ]
    for code in variants:
        assert len(code.combined) <= ark.ARK_SERVER_CAVE_SIZE
        assert code.installed_addr == code.reward_addr + len(code.reward)
        assert code.first_reward_addr == code.installed_addr + len(code.installed)
        assert len(code.combined) > 0
    assert ark.ARK_GENERATED_BUNDLE_IDS
    assert len(ark.ARK_GENERATED_BUNDLE_IDS) == 45


def test_feature_wiring() -> None:
    import fwt_patcher
    from core.apk_tooling import needs_resource_archive_patch

    options = PatchOptions(ark_hard_hell=True)
    assert EXPECTED_PATCH_COUNTS["ark_hard_hell"] == 3
    assert "ark_hard_hell" in IDEMPOTENT_PATCHES
    assert needs_resource_archive_patch(options) is True
    assert expected_feature_keys(options)["ark_hard_hell"] == (
        "Ark Hard/Hell (First Continent)"
    )
    parser = fwt_patcher.build_parser()
    all_args = parser.parse_args(["--all"])
    assert fwt_patcher.resolve_feature_enabled(all_args, "ark_hard_hell")
    explicit = parser.parse_args(["--ark-hard-hell"])
    assert fwt_patcher.resolve_feature_enabled(explicit, "ark_hard_hell")


def test_inspectors_reject_missing_assets() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("files/Resources/datatable/placeholder.unity3d", b"x")
    with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as archive:
        assert not ark.inspect_ark_hard_hell_assets(archive)[0]


def _server_pages(so_bytes: bytes, extra_pages: tuple[int, ...]) -> dict[int, bytes]:
    from core.elf_mapping import read_load_segments, translate_vaddr

    segments = read_load_segments(so_bytes)
    pages: dict[int, bytes] = {}
    for page in (*extra_pages, 0x71D000, 0x71E000, 0x71F000, 0x720000,
                 0x721000, 0x722000, 0x723000, 0x724000, 0x725000,
                 0x726000, 0x727000, 0x728000, 0x729000, 0x72A000,
                 0x72B000, 0x72C000, 0x72D000, 0x72E000, 0x72F000,
                 0x730000, 0x731000, 0x732000, 0x733000, 0x734000,
                 0x735000, 0x736000, 0x737000, 0x738000, 0x739000,
                 0x73A000, 0x73B000, 0x73C000, 0x73D000):
        try:
            offset = translate_vaddr(segments, page)
            pages[page] = so_bytes[offset : offset + 0x1000]
        except ValueError:
            pages[page] = b""
    return pages


def _make_unicorn(so_bytes: bytes, extra_pages: tuple[int, ...]):
    from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, UC_PROT_ALL, Uc

    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    pages = _server_pages(so_bytes, extra_pages)
    for page, data in pages.items():
        mu.mem_map(page, 0x1000, UC_PROT_ALL)
        if data:
            mu.mem_write(page, data)
    for page in (0xBE6000, 0x30000000, 0x31000000):
        mu.mem_map(page, 0x1000, UC_PROT_ALL)
    mu.mem_write(0x31000000, struct.pack("<I", 0xD65F03C0))
    return mu


@pytest.mark.integration
def test_reference_server_ark_composition_and_idempotence(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    pytest.importorskip("unicorn")
    from unicorn import UC_HOOK_CODE
    from unicorn.arm64_const import (
        UC_ARM64_REG_LR,
        UC_ARM64_REG_W0,
        UC_ARM64_REG_W8,
        UC_ARM64_REG_W9,
        UC_ARM64_REG_W20,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X10,
        UC_ARM64_REG_X19,
    )

    so_bytes, dex_bytes = reference_buffers
    options = PatchOptions(
        ark_hard_hell=True,
        phamise_hard_hell=True,
        sia_difficulty_consistency=True,
        campaign_xp=True,
        campaign_gold=True,
        no_equip_drops=True,
        gene_priority=True,
    )
    first = apply_all_patches(so_bytes, dex_bytes, options)
    assert first.counts["ark_hard_hell"] == 3
    assert first.counts["phamise_hard_hell"] == 3
    assert first.counts["sia_difficulty_consistency"] == 112
    reports = inspect_native_so(first.so_bytes)
    for key in (
        "ark_hard_hell",
        "phamise_hard_hell",
        "sia_difficulty_consistency",
    ):
        assert reports[key].active

    again = apply_all_patches(
        first.so_bytes,
        first.dex_bytes,
        PatchOptions(
            ark_hard_hell=True,
            phamise_hard_hell=True,
            sia_difficulty_consistency=True,
            campaign_xp=True,
            campaign_gold=True,
            no_equip_drops=True,
            gene_priority=True,
            allow_unknown=True,
        ),
    )
    for key in (
        "ark_hard_hell",
        "phamise_hard_hell",
        "sia_difficulty_consistency",
    ):
        assert again.counts[key] == 0
    assert again.so_bytes == first.so_bytes

    # Emulate the runtime reward fallback for Hard, Hell and Moon stages.
    code = ark._ark_server_code(True, 10)
    patched_so = first.so_bytes
    targets = (0x101011, 0x101041, 0x101121, 0x102082, 0x111032)
    for target in targets:
        mu = _make_unicorn(
            patched_so,
            (0xB3E000, 0xB3F000, 0xB2D000, 0xB2E000, 0x8CE000, 0x8CD000, 0x981000),
        )
        stopped: list[int] = []

        def stop_hook(
            engine: Any,
            address: int,
            _size: int,
            _user: Any,
            observed: list[int] = stopped,
        ) -> None:
            if address == 0x8CEE8C:
                observed.append(address)
                engine.emu_stop()

        mu.hook_add(UC_HOOK_CODE, stop_hook)
        mu.reg_write(UC_ARM64_REG_W0, target)
        mu.reg_write(UC_ARM64_REG_X19, 0x30000000)
        mu.reg_write(UC_ARM64_REG_W8, 0x1111)
        mu.reg_write(UC_ARM64_REG_W9, 0x2222)
        mu.reg_write(UC_ARM64_REG_LR, 0x31000000)
        mu.emu_start(code.reward_addr, 0, count=20000)
        assert stopped == [0x8CEE8C]
        assert mu.reg_read(UC_ARM64_REG_W8) == 0x1111
        assert mu.reg_read(UC_ARM64_REG_W9) == 0x2222
        base = target & ~0xF
        normal = sia._server_stage_row(patched_so, base)
        expected = list(normal)
        difficulty = target & 0xF
        expected[0] = target
        expected[1] += (3000 if difficulty == 1 else 5000) * 10
        expected[3] += (10 if difficulty == 1 else 20) * 10
        expected[8] *= 2
        expected[9] *= 2
        if ark._ark_energy_stage(
            target >> 12, ark._ark_stage_number(target)
        ):
            expected[32] *= 2
        if normal[26] > 0 and normal[28] > 0:
            expected[26] = normal[26] - sia.ITEM_CHANCE_REDUCTION[difficulty]
            expected[28] = sia.BALANCE_JADE_TABLE
        x10 = mu.reg_read(UC_ARM64_REG_X10)
        result = struct.unpack(
            "<35i", bytes(mu.mem_read(x10 - 0x10, 140))
        )
        assert list(result) == expected
        if normal[10] == 0:  # no_equip_drops must survive into the new row
            assert result[10] == 0

    # Installed-stage and first-clear fallbacks, including chain fallthrough.
    mu = _make_unicorn(
        patched_so,
        (0xB3E000, 0xB3F000, 0xB2D000, 0xB2E000, 0x8CE000, 0x8CD000, 0x981000),
    )
    seen: list[int] = []

    def dispatch_hook(engine: Any, address: int, _size: int, _user: Any) -> None:
        if address in (0x31000000, 0xB2D9FC, 0x981A48, 0xB2DA7C):
            seen.append(address)
            engine.emu_stop()

    mu.hook_add(UC_HOOK_CODE, dispatch_hook)
    mu.reg_write(UC_ARM64_REG_W0, 0x101011)
    mu.reg_write(UC_ARM64_REG_W8, 0x77)
    mu.reg_write(UC_ARM64_REG_LR, 0x31000000)
    mu.emu_start(code.installed_addr, 0, count=2000)
    assert seen == [0x31000000]
    assert mu.reg_read(UC_ARM64_REG_W0) == 1

    mu.reg_write(UC_ARM64_REG_W0, 0x121010)
    mu.reg_write(UC_ARM64_REG_W8, 0x77)
    mu.emu_start(code.installed_addr, 0, count=2000)
    assert seen[-1] == 0xB2D9FC

    mu.reg_write(UC_ARM64_REG_X0, 0x101012)
    mu.reg_write(UC_ARM64_REG_X19, 0x30000000)
    mu.reg_write(UC_ARM64_REG_W20, 0)
    mu.emu_start(code.first_reward_addr, 0, count=2000)
    assert seen[-1] == 0x981A48
    assert mu.reg_read(UC_ARM64_REG_W20) == 1
    assert struct.unpack(
        "<Q4i", bytes(mu.mem_read(0x30000000, 24))
    ) == (0x101012, 1, -1, 50, 255)

    mu.reg_write(UC_ARM64_REG_X0, 0x100010)
    mu.reg_write(UC_ARM64_REG_W20, 0)
    mu.emu_start(code.first_reward_addr, 0, count=2000)
    assert seen[-1] == 0xB2DA7C


@pytest.mark.integration
def test_reference_client_combined_round_trip(reference_apk: Path) -> None:
    with (
        zipfile.ZipFile(reference_apk) as apk,
        zipfile.ZipFile(
            io.BytesIO(apk.read("assets/fwt_resources_v1.zip"))
        ) as resources,
    ):
        assert not ark.inspect_ark_hard_hell_assets(resources)[0]
        sia_additions: dict[str, bytes] = {}
        sia_replacements = sia.prepare_sia_remediation_assets(
            resources,
            consistency=True,
            phamise=True,
            archive_additions=sia_additions,
        )
        assert len(sia_replacements) == 13
        assert len(sia_additions) == 16
        assert not sia.inspect_sia_consistency_assets(resources)[0]
        assert not sia.inspect_phamise_hard_hell_assets(resources)[0]

        additions: dict[str, bytes] = {}
        replacements = ark.prepare_ark_hard_hell_assets(
            resources,
            existing_replacements=sia_replacements,
            archive_additions=additions,
        )
        combined_additions = {**sia_additions, **additions}
        combined_replacements = {**sia_replacements, **replacements}
        assert len(replacements) == 13
        assert len(additions) == 45
        assert len(combined_additions) == 61
        assert set(additions) == {
            ark._ark_gamedata_path(
                (target >> 12) & 0xFFF,
                ark._ark_stage_number(target),
                "sub00" if (target & 0xF) == 1 else "sub01",
            )
            for target in ark.ARK_GENERATED_BUNDLE_IDS
        }
        assert ark.inspect_ark_hard_hell_assets(resources)[0] is False
        second_additions: dict[str, bytes] = {}
        assert (
            ark.prepare_ark_hard_hell_assets(
                resources,
                existing_replacements={
                    **combined_replacements,
                    **combined_additions,
                },
                archive_additions=second_additions,
            )
            == {}
        )
        assert second_additions == {}

        # Build a compact archive with the patched tables and every map bundle
        # needed by the inspectors.  Existing stock difficulty bundles only
        # need to be present; the 45 generated ones are content-validated.
        archive_names = set(resources.namelist())
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as out:
            for path, blob in combined_replacements.items():
                out.writestr(path, blob)
            for path, blob in combined_additions.items():
                out.writestr(path, blob)
            for region in ark.ARK_REGIONS:
                for stage in range(
                    1, ark.ARK_REGION_STAGE_COUNTS[region] + 1
                ):
                    main_path = ark._ark_gamedata_path(region, stage, "main")
                    out.writestr(main_path, resources.read(main_path))
                    for suffix in ("sub00", "sub01"):
                        target_path = ark._ark_gamedata_path(
                            region, stage, suffix
                        )
                        if (
                            target_path in archive_names
                            and target_path not in combined_additions
                        ):
                            out.writestr(target_path, b"")
            for stage in range(1, sia.STAGE_COUNT + 1):
                main_path = sia._gamedata_path(121, stage, "main")
                out.writestr(main_path, resources.read(main_path))
        with zipfile.ZipFile(io.BytesIO(buffer.getvalue())) as archive:
            assert sia.inspect_sia_consistency_assets(archive)[0]
            assert sia.inspect_phamise_hard_hell_assets(archive)[0]
            assert ark.inspect_ark_hard_hell_assets(archive)[0]
            monsters = sia._require_client_rows(
                archive, sia.MONSTER_DATA_PATH
            )
            by_dg = sia._monsters_by_dg(monsters)
            for base in ark.ARK_COMBAT_STAGE_IDS:
                for difficulty in (1, 2):
                    for row in by_dg[base | difficulty]:
                        # Negative Normal rates are the default 1.0; every
                        # Hard/Hell row must carry the explicit curve instead
                        # of leaving the sentinel untouched.
                        assert float(row["_hpRate"]) > 0
                        assert float(row["_apRate"]) > 0
            sentinel_stage = by_dg[0x101011]
            assert sentinel_stage
            assert all(float(row["_hpRate"]) > 1.5 for row in sentinel_stage)
            assert all(float(row["_apRate"]) > 1.0 for row in sentinel_stage)
            routes = sia._require_client_rows(archive, sia.ROUTE_DATA_PATH)
            extra = next(
                row for row in routes if int(row["_dgId"]) == 0x108160
            )
            assert int(extra["_predgId"]) == 0x111040
            assert int(extra["_nextdgId"]) == -1
