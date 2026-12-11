"""Unit and APK-backed integration tests for Feature 12.08 (awake animation clips)."""

from __future__ import annotations

import builtins
import hashlib
import io
import sys
import zipfile
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any

import pytest

from core.alex_awakening import inspect_alex_awakening_native
from core.alex_awakening_client import (
    CLIENT_CAVE_START,
    IL2CPP_BASE_CACHE,
    PATCH_IL2CPP_HELPER,
    RVA_SKILL_IS_AWAKENING_SKILL,
    assemble_client_cave,
)
from core.apk_tooling import needs_resource_archive_patch
from core.awake_animation_clips import (
    AWAKE_AUTO_CAVE_VADDR,
    AWAKE_CLIP_LAYOUTS,
    AWAKE_SKILL_SLOT_INDEX,
    RVA_AUTO_AWAKE_ATTACK,
    RVA_AUTO_AWAKE_CONT,
    RVA_AUTO_AWAKE_HOOK,
    RVA_AUTO_AWAKE_NULL,
    AwakeClipLayout,
    _extract_clip,
    _primary_serialized_file,
    apply_awake_animation_so,
    build_awake_auto_cave,
    inject_awake_clip,
    inspect_awake_animation_assets,
    inspect_awake_animation_so,
    prepare_awake_animation_assets,
)
from core.core_patches import PatchOptions, apply_all_patches, validate_patch_options
from core.patch_inspector import expected_feature_keys, inspect_apk, inspect_native_so
from core.sione_awakening_native import (
    ALEX_AWAKE_SKILL_ID,
    SIONE_AWAKE_SKILL_ID,
    SIONE_CLIENT_CAVE,
    _make_client_anim_cave,
    inspect_sione_awakening_native,
)
from fwt_patcher import _has_selected_feature, build_parser, run_cli


def test_layout_descriptor_is_frozen() -> None:
    assert set(AWAKE_CLIP_LAYOUTS) == {"alex", "sione", "kitty"}
    kitty = AWAKE_CLIP_LAYOUTS["kitty"]
    assert kitty.target_bundle == "androidgirl"
    assert kitty.target_clip_name == "AndroidGirl_Skill3"
    assert kitty.donor_clip == "AndroidGirl_Skill2"
    alex = AWAKE_CLIP_LAYOUTS["alex"]
    sione = AWAKE_CLIP_LAYOUTS["sione"]

    assert isinstance(alex, AwakeClipLayout)
    assert alex.target_bundle == "paladin"
    assert alex.target_clip_name == "Paladin_Skill3"
    assert alex.donor_hero == "dominic"
    assert alex.donor_clip == "Dominic_Skill3"
    assert alex.slot_index == AWAKE_SKILL_SLOT_INDEX == 16
    assert alex.bundle_path == "files/Resources/character/player/paladin.unity3d"
    assert alex.container_asset_path == "assets/resources/character/player/resources/paladin/paladin_skill3.anim"

    assert sione.target_bundle == "scione"
    assert sione.target_clip_name == "Scione_Skill3"
    assert sione.donor_hero == "dojin"
    assert sione.donor_clip == "Dojin_Skill3"
    assert sione.slot_index == 16
    assert sione.bundle_path == "files/Resources/character/player/scione.unity3d"
    assert sione.container_asset_path == "assets/resources/character/player/resources/scione/scione_skill3.anim"

    with pytest.raises(FrozenInstanceError):
        alex.donor_clip = "Other"  # type: ignore[misc]


def test_cli_validation_and_expected_feature_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert PatchOptions().awake_animation_clips is False

    parser = build_parser()
    opt_args = parser.parse_args(["--input", "in.apk", "--awake-animation-clips"])
    assert opt_args.awake_animation_clips is True

    in_apk = tmp_path / "in.apk"
    in_apk.write_bytes(b"PK")
    recorded: list[PatchOptions] = []

    def _fake_repack(**kwargs: Any) -> None:
        recorded.append(kwargs["options"])
        raise RuntimeError("stop-after-capture")

    monkeypatch.setattr("fwt_patcher.repack_and_sign_apk", _fake_repack)
    all_args = parser.parse_args(["--input", str(in_apk), "--output", str(tmp_path / "out.apk"), "--all"])
    assert run_cli(all_args) == 1
    assert len(recorded) == 1
    assert recorded[0].awake_animation_clips is True
    assert recorded[0].alex_awakening is True
    assert recorded[0].sione_awakening is True

    with pytest.raises(ValueError, match="requires --alex-awakening"):
        validate_patch_options(PatchOptions(awake_animation_clips=True))

    alex_only = PatchOptions(alex_awakening=True, awake_animation_clips=True)
    validate_patch_options(alex_only)
    assert _has_selected_feature(alex_only) is True
    assert needs_resource_archive_patch(alex_only) is True
    assert "awake_animation_clips" in expected_feature_keys(alex_only)

    sione_only = PatchOptions(sione_awakening=True, awake_animation_clips=True)
    validate_patch_options(sione_only)
    assert needs_resource_archive_patch(sione_only) is True


def test_prepare_returns_empty_when_no_awakening_selected() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("dummy.txt", b"ok")
    with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as archive:
        assert (
            prepare_awake_animation_assets(
                archive,
                alex_awakening=False,
                sione_awakening=False,
            )
            == {}
        )


def test_inspect_reports_missing_bundles_and_missing_unitypy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_zip = io.BytesIO()
    with zipfile.ZipFile(empty_zip, "w"):
        pass
    with zipfile.ZipFile(io.BytesIO(empty_zip.getvalue())) as zf:
        ok, detail = inspect_awake_animation_assets(zf)
        assert ok is False
        assert "missing" in detail

    apk = tmp_path / "minimal.apk"
    with zipfile.ZipFile(apk, "w") as zf:
        zf.writestr("assets/fwt_resources_v1.zip", empty_zip.getvalue())

    for mod in ("UnityPy", "core.awake_animation_clips"):
        monkeypatch.delitem(sys.modules, mod, raising=False)
    real_import = builtins.__import__

    def _block_unitypy(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "UnityPy" or name.startswith("UnityPy."):
            raise ImportError("simulated missing UnityPy")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _block_unitypy)
    monkeypatch.setattr("core.patch_inspector.check_apk_alignment", lambda _p: (False, "no .so"))
    monkeypatch.setattr("core.patch_inspector.check_apk_signatures", lambda _p: (False, "unsigned"))

    report = inspect_apk(apk)
    assert report.features["awake_animation_clips"].active is False
    assert "Optional dependencies" in report.features["awake_animation_clips"].details


@pytest.mark.integration
def test_extract_donor_clips_from_reference_apk(reference_apk: Path) -> None:
    with (
        zipfile.ZipFile(reference_apk) as outer,
        outer.open("assets/fwt_resources_v1.zip") as stream,
        zipfile.ZipFile(stream) as resources,
    ):
        for layout in AWAKE_CLIP_LAYOUTS.values():
            clip = _extract_clip(resources.read(layout.donor_bundle_path), layout.donor_clip)
            assert clip["m_Name"] == layout.donor_clip
            # Kitty reuses her own shorter Skill 2 animation (22 rotation
            # curves); the Alex/Sione Skill 3 donors are full-length clips.
            min_curves = 20 if layout.donor_clip == "AndroidGirl_Skill2" else 30
            assert len(clip.get("m_RotationCurves") or []) >= min_curves


@pytest.mark.integration
def test_inject_awake_clips_preserves_originals_and_is_idempotent(reference_apk: Path) -> None:
    import UnityPy

    with (
        zipfile.ZipFile(reference_apk) as outer,
        outer.open("assets/fwt_resources_v1.zip") as stream,
        zipfile.ZipFile(stream) as resources,
    ):
        # Unpatched archive must report inactive
        ok_before, _ = inspect_awake_animation_assets(resources)
        assert ok_before is False

        replacements = prepare_awake_animation_assets(
            resources,
            alex_awakening=True,
            sione_awakening=True,
            kitty_awakening=True,
        )
        assert set(replacements) == {
            AWAKE_CLIP_LAYOUTS["alex"].bundle_path,
            AWAKE_CLIP_LAYOUTS["sione"].bundle_path,
            AWAKE_CLIP_LAYOUTS["kitty"].bundle_path,
        }

        for hero_key, layout in AWAKE_CLIP_LAYOUTS.items():
            orig_bytes = resources.read(layout.bundle_path)
            patched_bytes = replacements[layout.bundle_path]
            orig_sf = _primary_serialized_file(UnityPy.load(orig_bytes))
            new_sf = _primary_serialized_file(UnityPy.load(patched_bytes))

            orig_clip_digests = {
                int(obj.path_id): hashlib.sha256(obj.get_raw_data()).hexdigest()
                for obj in orig_sf.objects.values()
                if obj.type.name == "AnimationClip"
            }
            orig_anim_counts = {
                int(obj.path_id): len(obj.read_typetree().get("m_Animations") or [])
                for obj in orig_sf.objects.values()
                if obj.type.name == "Animation"
            }

            # Untouched original clips remain byte-identical
            for pid, digest in orig_clip_digests.items():
                assert hashlib.sha256(new_sf.objects[pid].get_raw_data()).hexdigest() == digest

            # Empty attachment/weapon Animation components stay empty while all 7 hero prefabs gain +1
            hero_gos = {
                int(obj.read_typetree()["m_GameObject"]["m_PathID"])
                for obj in new_sf.objects.values()
                if obj.type.name == "MonoBehaviour" and "_animationNames" in obj.read_typetree()
            }
            assert len(hero_gos) == 7
            for obj in new_sf.objects.values():
                if obj.type.name != "Animation":
                    continue
                tree = obj.read_typetree()
                go_id = int(tree["m_GameObject"]["m_PathID"])
                old_count = orig_anim_counts[int(obj.path_id)]
                new_count = len(tree.get("m_Animations") or [])
                if go_id in hero_gos:
                    assert new_count == old_count + 1, f"{hero_key} hero Animation mismatch"
                else:
                    assert new_count == old_count == 0, f"{hero_key} empty Animation modified"

            # Sione already has len 17 on Scione_Cos_03 while Paladin grows 16 -> 17
            for obj in new_sf.objects.values():
                if obj.type.name != "MonoBehaviour":
                    continue
                tree = obj.read_typetree()
                if "_animationNames" in tree:
                    names = tree["_animationNames"]
                    assert len(names) == 17
                    assert names[16] == layout.target_clip_name

            # Re-injecting is an exact no-op
            re_bytes, changed = inject_awake_clip(
                patched_bytes,
                resources.read(layout.donor_bundle_path),
                layout,
            )
            assert changed is False
            assert re_bytes == patched_bytes

        # Full archive verification on a patched resources zip
        out_zip_buf = io.BytesIO()
        with zipfile.ZipFile(out_zip_buf, "w") as out_zip:
            for name, data in replacements.items():
                out_zip.writestr(name, data)
        with zipfile.ZipFile(io.BytesIO(out_zip_buf.getvalue())) as patched_zip:
            ok_after, detail = inspect_awake_animation_assets(patched_zip)
            assert ok_after is True, detail
            assert "Paladin_Skill3 <- Dominic_Skill3" in detail
            assert "Scione_Skill3 <- Dojin_Skill3" in detail
            assert (
                prepare_awake_animation_assets(
                    patched_zip,
                    alex_awakening=True,
                    sione_awakening=True,
                )
                == {}
            )


def test_native_skill3_slot16_patch_and_zero_regression_when_disabled() -> None:
    capstone = pytest.importorskip("capstone")
    cs = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)

    _, alex_default = assemble_client_cave(diagnostics=False)
    _, alex_skill2 = assemble_client_cave(diagnostics=False, use_skill3_anim=False)
    _, alex_skill3 = assemble_client_cave(diagnostics=False, use_skill3_anim=True)
    assert alex_default == alex_skill2
    assert len(alex_skill3) == len(alex_skill2)
    alex_diffs = [idx for idx in range(len(alex_skill2)) if alex_skill2[idx] != alex_skill3[idx]]
    assert alex_diffs == [0x844, 0x845]
    (alex_old_insn,) = list(cs.disasm(alex_skill2[0x844:0x848], CLIENT_CAVE_START + 0x844))
    (alex_new_insn,) = list(cs.disasm(alex_skill3[0x844:0x848], CLIENT_CAVE_START + 0x844))
    assert (alex_old_insn.mnemonic, alex_old_insn.op_str) == ("mov", "w0, #3")
    assert (alex_new_insn.mnemonic, alex_new_insn.op_str) == ("mov", "w0, #0x10")

    sione_default = _make_client_anim_cave(chain_alex=True)
    sione_skill2 = _make_client_anim_cave(chain_alex=True, use_skill3_anim=False)
    sione_skill3 = _make_client_anim_cave(chain_alex=True, use_skill3_anim=True)
    assert sione_default == sione_skill2
    assert len(sione_skill3) == len(sione_skill2)
    sione_diffs = [idx for idx in range(len(sione_skill2)) if sione_skill2[idx] != sione_skill3[idx]]
    assert sione_diffs == [0x14C, 0x14D]
    (sione_old_insn,) = list(cs.disasm(sione_skill2[0x14C:0x150], SIONE_CLIENT_CAVE + 0x14C))
    (sione_new_insn,) = list(cs.disasm(sione_skill3[0x14C:0x150], SIONE_CLIENT_CAVE + 0x14C))
    assert (sione_old_insn.mnemonic, sione_old_insn.op_str) == ("mov", "w0, #3")
    assert (sione_new_insn.mnemonic, sione_new_insn.op_str) == ("mov", "w0, #0x10")

    with pytest.raises(ValueError, match="requires alex_awakening"):
        build_awake_auto_cave(alex_awakening=False, sione_awakening=False)


def test_emulate_skill3_slot16_and_auto_attack_hooks() -> None:
    import contextlib
    import struct

    unicorn = pytest.importorskip("unicorn")
    from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
    from unicorn.arm64_const import (
        UC_ARM64_REG_PC,
        UC_ARM64_REG_SP,
        UC_ARM64_REG_W0,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X1,
        UC_ARM64_REG_X20,
        UC_ARM64_REG_X22,
        UC_ARM64_REG_X30,
    )

    _, alex_cave = assemble_client_cave(diagnostics=False, use_skill3_anim=True)
    sione_cave = _make_client_anim_cave(chain_alex=True, use_skill3_anim=True)
    auto_cave = build_awake_auto_cave(alex_awakening=True, sione_awakening=True)

    il2cpp_base = 0x2000_0000
    stack_top = 0x3000_8000
    sentinel_ret = 0x00B2_F000
    skill_obj = 0x3001_0000
    skill_info = 0x3001_0100
    battle_ctx = 0x3001_0200

    def _new_uc(*, is_awake_ret: int = 0) -> Uc:
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        uc.mem_map(0x00AA_0000, 0x0016_0000)  # covers 0xAB3378..0xBE3FFF
        uc.mem_map(il2cpp_base, 0x0200_0000)  # covers libil2cpp RVAs
        uc.mem_map(0x3000_0000, 0x0002_0000)  # stack + synthetic objects

        uc.mem_write(CLIENT_CAVE_START, alex_cave)
        uc.mem_write(SIONE_CLIENT_CAVE, sione_cave)
        uc.mem_write(AWAKE_AUTO_CAVE_VADDR, auto_cave)
        uc.mem_write(IL2CPP_BASE_CACHE, struct.pack("<Q", il2cpp_base))

        # Mocked previous hook target at SIONE_CLIENT_CAVE and helper at PATCH_IL2CPP_HELPER
        uc.mem_write(SIONE_CLIENT_CAVE, struct.pack("<I", 0xD65F03C0))  # ret
        # Fake helper writes 16 bytes from x3 into il2cpp_base + x1
        from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

        helper_code, _ = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(
            """
            add x8, x0, w1, uxtw
            ldp x9, x10, [x3]
            stp x9, x10, [x8]
            mov w0, #1
            ret
            """,
            addr=PATCH_IL2CPP_HELPER,
        )
        uc.mem_write(PATCH_IL2CPP_HELPER, bytes(helper_code))

        # Mock Skill::IsAwakeningSkill to return is_awake_ret
        is_awake_code, _ = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(
            f"mov w0, #{is_awake_ret}\nret",
            addr=il2cpp_base + RVA_SKILL_IS_AWAKENING_SKILL,
        )
        uc.mem_write(il2cpp_base + RVA_SKILL_IS_AWAKENING_SKILL, bytes(is_awake_code))
        for target_rva in (RVA_AUTO_AWAKE_CONT, RVA_AUTO_AWAKE_ATTACK, RVA_AUTO_AWAKE_NULL):
            uc.mem_write(il2cpp_base + target_rva, struct.pack("<I", 0xD65F03C0))

        uc.mem_write(skill_obj + 0x18, struct.pack("<Q", skill_info))
        uc.mem_write(battle_ctx + 0x18, struct.pack("<Q", 0xCAFEBABE))
        uc.mem_write(sentinel_ret, struct.pack("<I", 0xD65F03C0))
        return uc

    # 1. Verify Alex hook_get_anim_type (0xB2F2B0) returns 0x10 (slot 16) for 0x100185
    uc = _new_uc()
    uc.mem_write(skill_info + 0x10, struct.pack("<I", ALEX_AWAKE_SKILL_ID))
    sp_anim = stack_top - 0x40
    uc.reg_write(UC_ARM64_REG_SP, sp_anim)
    uc.mem_write(sp_anim + 0x28, struct.pack("<Q", sentinel_ret))
    uc.reg_write(UC_ARM64_REG_X0, skill_obj)
    with contextlib.suppress(unicorn.UcError):
        uc.emu_start(CLIENT_CAVE_START + 0x824, sentinel_ret, count=32)
    assert uc.reg_read(UC_ARM64_REG_W0) == AWAKE_SKILL_SLOT_INDEX

    # 2. Verify Sione hook_get_anim_type (0xB29628) returns 0x10 (slot 16) for 0x100307 and 0x100185
    for skill_id in (SIONE_AWAKE_SKILL_ID, ALEX_AWAKE_SKILL_ID):
        uc = _new_uc()
        uc.mem_write(skill_info + 0x10, struct.pack("<I", skill_id))
        uc.reg_write(UC_ARM64_REG_SP, sp_anim)
        uc.mem_write(sp_anim + 0x28, struct.pack("<Q", sentinel_ret))
        uc.reg_write(UC_ARM64_REG_X0, skill_obj)
        with contextlib.suppress(unicorn.UcError):
            uc.emu_start(SIONE_CLIENT_CAVE + 0x118, sentinel_ret, count=32)
        assert uc.reg_read(UC_ARM64_REG_W0) == AWAKE_SKILL_SLOT_INDEX

    # 3. Verify wrapper_entry chains to SIONE_CLIENT_CAVE and installs the 16-byte trampoline
    uc = _new_uc()
    uc.reg_write(UC_ARM64_REG_SP, stack_top)
    uc.reg_write(UC_ARM64_REG_X30, sentinel_ret)
    with contextlib.suppress(unicorn.UcError):
        uc.emu_start(AWAKE_AUTO_CAVE_VADDR, sentinel_ret, count=128)
    assert uc.reg_read(UC_ARM64_REG_PC) == sentinel_ret
    tramp_bytes = bytes(uc.mem_read(il2cpp_base + RVA_AUTO_AWAKE_HOOK, 16))
    ldr_word, br_word, target_addr = struct.unpack("<IIQ", tramp_bytes)
    assert (ldr_word, br_word) == (0x58000050, 0xD61F0200)
    assert target_addr == AWAKE_AUTO_CAVE_VADDR + 0x70

    # 4. Exercise installed Auto-Battle trampoline on all four control paths
    cases = [
        (ALEX_AWAKE_SKILL_ID, 1, 0xCAFEBABE, il2cpp_base + RVA_AUTO_AWAKE_CONT),
        (SIONE_AWAKE_SKILL_ID, 1, 0xCAFEBABE, il2cpp_base + RVA_AUTO_AWAKE_CONT),
        (ALEX_AWAKE_SKILL_ID, 1, 0, il2cpp_base + RVA_AUTO_AWAKE_NULL),
        (0x100299, 1, 0xCAFEBABE, il2cpp_base + RVA_AUTO_AWAKE_CONT),
        (0x100299, 0, 0xCAFEBABE, il2cpp_base + RVA_AUTO_AWAKE_ATTACK),
    ]
    for skill_id, is_awake, unit_ptr, expected_pc in cases:
        uc_case = _new_uc(is_awake_ret=is_awake)
        uc_case.mem_write(il2cpp_base + RVA_AUTO_AWAKE_HOOK, tramp_bytes)
        uc_case.mem_write(skill_info + 0x10, struct.pack("<I", skill_id))
        uc_case.mem_write(battle_ctx + 0x18, struct.pack("<Q", unit_ptr))
        uc_case.reg_write(UC_ARM64_REG_SP, stack_top)
        uc_case.reg_write(UC_ARM64_REG_X0, skill_obj)
        uc_case.reg_write(UC_ARM64_REG_X1, 123)
        uc_case.reg_write(UC_ARM64_REG_X20, battle_ctx)
        uc_case.reg_write(UC_ARM64_REG_X22, 0)
        uc_case.reg_write(UC_ARM64_REG_X30, sentinel_ret)
        with contextlib.suppress(unicorn.UcError):
            uc_case.emu_start(il2cpp_base + RVA_AUTO_AWAKE_HOOK, expected_pc, count=64)
        assert uc_case.reg_read(UC_ARM64_REG_PC) == expected_pc
        assert uc_case.reg_read(UC_ARM64_REG_X22) == unit_ptr


@pytest.mark.integration
def test_apply_all_patches_and_inspector_verify_awake_native_hooks(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    reference_so, reference_dex = reference_buffers

    without_clips = apply_all_patches(
        reference_so,
        reference_dex,
        PatchOptions(alex_awakening=True, sione_awakening=True, awake_animation_clips=False),
    ).so_bytes
    ok_off, _ = inspect_awake_animation_so(without_clips)
    assert ok_off is False

    with_clips = apply_all_patches(
        reference_so,
        reference_dex,
        PatchOptions(alex_awakening=True, sione_awakening=True, awake_animation_clips=True),
    ).so_bytes
    ok_on, detail = inspect_awake_animation_so(with_clips)
    assert ok_on is True
    assert detail == "slot-16 Skill3 + Auto-Battle AttackState verified (Alex+Sione)"

    assert inspect_alex_awakening_native(with_clips) is True
    assert inspect_sione_awakening_native(with_clips) is True
    rep = inspect_native_so(with_clips)
    assert rep["awake_animation_clips"].active is True
    assert "SO slot-16" in rep["awake_animation_clips"].status
    assert "slot-16 Skill3" in rep["awake_animation_clips"].details

    with pytest.raises(ValueError, match="overlaps an existing patch"):
        apply_awake_animation_so(reference_so, with_clips, alex_awakening=True, sione_awakening=True)

    with pytest.raises(ValueError, match="Unexpected late client hook"):
        apply_awake_animation_so(
            reference_so,
            reference_so,
            alex_awakening=True,
            sione_awakening=True,
        )
