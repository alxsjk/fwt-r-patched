"""Verify issue 22 without mutating skills used by enemies."""

import copy
import shutil
import zipfile
from pathlib import Path

import pytest

from core import hero_flat_rebalance as flat
from core.apk_tooling import needs_resource_archive_patch
from core.core_patches import PatchOptions, validate_patch_options
from core.patch_inspector import expected_feature_keys
from fwt_patcher import build_parser, resolve_feature_enabled


def test_toggle_all_default_and_validation():
    parser = build_parser()
    all_args = parser.parse_args(["--all"])
    assert resolve_feature_enabled(all_args, "hero_flat_rebalance")
    assert resolve_feature_enabled(all_args, "fast_inventory_expansion")
    assert not resolve_feature_enabled(
        parser.parse_args([]), "hero_flat_rebalance"
    )
    assert resolve_feature_enabled(
        parser.parse_args(["--hero-flat-rebalance"]), "hero_flat_rebalance"
    )
    opts = PatchOptions(hero_flat_rebalance=True)
    assert needs_resource_archive_patch(opts)
    assert "hero_flat_rebalance" in expected_feature_keys(opts)
    with pytest.raises(ValueError, match="requires the reference"):
        validate_patch_options(PatchOptions(hero_flat_rebalance=True, allow_unknown=True))


@pytest.mark.parametrize(
    ("number", "factor", "unit", "step", "expected"),
    [
        (275, 25, 1, 50, 6900),
        (2, 3, 1, 10, 10),
        (0.022, 2, 10000, 50, 0.045),
        (0.006, 2, 10000, 0, 0.012),
        (-1, 2, 10000, 50, -1),
        (0, 3, 1, 10, 0),
    ],
)
def test_display_rounding(number, factor, unit, step, expected):
    assert flat._scaled(number, factor, unit, step) == pytest.approx(expected)


def test_clone_collision():
    with pytest.raises(ValueError, match="collision"):
        flat._transform([[], [], [{"_skillEffectId": next(iter(flat.CLONES.values()))}]])


@pytest.mark.integration
def test_isolated_skill_graph_and_repack(reference_apk: Path, tmp_path: Path):
    resources = tmp_path / "resources.zip"
    with (
        zipfile.ZipFile(reference_apk) as apk,
        apk.open("assets/fwt_resources_v1.zip") as source,
        resources.open("wb") as dest,
    ):
        shutil.copyfileobj(source, dest)
    with zipfile.ZipFile(resources) as z:
        assert not flat.inspect_hero_flat_assets(z)[0]
        patches = flat.prepare_hero_flat_assets(z, {})
        assert len(patches) == 24
        assert flat.prepare_hero_flat_assets(z, patches) == {}
        for locale in flat.LANGUAGES:
            rows = [flat._load_rows(z.read(p)) for p in flat._paths(locale)]
            old = copy.deepcopy(rows)
            flat._transform(rows)
            flat._validate(rows, locale)
            assert len(rows[2]) - len(old[2]) == 71
            assert len(rows[1]) - len(old[1]) == 54
            skills = {s["_skillId"]: s for s in rows[1]}
            stock = {s["_skillId"]: s for s in old[1]}
            effects = {e["_skillEffectId"]: e for e in rows[2]}
            shared = 0
            for original, patched in zip(old[0], rows[0], strict=True):
                if original["_creatureId"] not in flat.ENEMIES:
                    assert patched == original
                    continue
                shared += 1
                for slot in flat.SLOTS:
                    sid = original[slot]
                    if sid != patched[slot]:
                        assert dict(skills[patched[slot]], _skillId=sid) == stock[sid]
            assert shared == 68
            for row in old[2]:
                eid = row["_skillEffectId"]
                if eid not in flat.HERO_ONLY:
                    assert effects[eid] == row
                if eid in flat.MULTIPLIER:
                    target = effects[flat.CLONES.get(eid, eid)]
                    assert target["_effectValue"] > row["_effectValue"]
                    assert target["_effectValueFactor"] == pytest.approx(
                        row["_effectValueFactor"] * flat.MULTIPLIER[eid], abs=1e-5
                    )
            effects[next(iter(flat.CLONES.values()))]["_effectValue"] = 0
            with pytest.raises(ValueError, match="ownership mismatch"):
                flat._validate(rows, locale)
    with zipfile.ZipFile(tmp_path / "only-patched.zip", "w") as z:
        for path, data in patches.items():
            z.writestr(path, data)
    with zipfile.ZipFile(tmp_path / "only-patched.zip") as z:
        assert flat.inspect_hero_flat_assets(z)[0]
