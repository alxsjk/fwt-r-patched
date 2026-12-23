"""Unit and reference-archive checks for Feature 03.22: hero-exclusive set tickets."""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import PatchOptions
from core.hero_exclusive_set_tickets import (
    _mutate_hero_select_rows,
    inspect_hero_exclusive_set_tickets_assets,
    prepare_hero_exclusive_set_tickets_assets,
    required_hero_ticket_rows,
)
from core.set_ticket_completion import (
    EQUIP_SELECT_PATH,
    HERO_EXCLUSIVE_SETS_BY_STAR,
    _mutate_select_rows,
    encode_select_code,
    inspect_set_ticket_completion_assets,
    prepare_set_ticket_completion_assets,
)


def _sample_rows() -> list[dict[str, Any]]:
    return [
        {"_equipListId": 10001, "_equipCode": 20485},  # group 5005, existing
        {"_equipListId": 10004, "_equipCode": 4028},  # Sacred Lands from feature 03.10
    ]


def test_hero_scope_contains_only_the_nine_exposed_hero_exclusive_sets() -> None:
    assert {star: len(groups) for star, groups in HERO_EXCLUSIVE_SETS_BY_STAR.items()} == {
        4: 1,
        5: 6,
        6: 2,
    }
    assert len(required_hero_ticket_rows()) == 18


def test_hero_mutation_adds_only_hero_exclusive_rows() -> None:
    rows = _sample_rows()
    changed = _mutate_hero_select_rows(rows)
    assert changed == 18
    assert len(rows) == 20
    keys = {(row["_equipListId"], row["_equipCode"]) for row in rows}
    # Hero-exclusive groups land in both matching lists for each tier.
    assert (10001, encode_select_code(2105)) in keys
    assert (10004, encode_select_code(2105)) in keys
    assert (10002, encode_select_code(3504)) in keys
    assert (10005, encode_select_code(3505)) in keys
    assert (10005, encode_select_code(3507)) in keys
    assert (10002, encode_select_code(3521)) in keys
    assert (10005, encode_select_code(3522)) in keys
    assert (10006, encode_select_code(5141)) in keys
    assert (10006, encode_select_code(5142)) in keys
    # The default standard groups are not added by this feature.
    for standard_group in (2501, 1503, 5107):
        code = encode_select_code(standard_group)
        assert (10001, code) not in keys
        assert (10002, code) not in keys
    # Removed hero-exclusive sets (icon-less / 3-star / shop-sourced) stay out.
    for removed_group in (3148, 4106, 3101, 3506, 5557):
        code = encode_select_code(removed_group)
        assert (10003, code) not in keys
        assert (10006, code) not in keys
    assert rows[:2] == _sample_rows()


def test_default_and_hero_features_compose_to_the_exposed_ticket_scope() -> None:
    rows = _sample_rows()
    assert _mutate_select_rows(rows) == 38
    assert _mutate_hero_select_rows(rows) == 18
    assert len(rows) == 58  # two sample rows + 38 standard + 18 hero rows
    keys = {(row["_equipListId"], row["_equipCode"]) for row in rows}
    assert len(keys) == 58
    snapshot = copy.deepcopy(rows)
    assert _mutate_hero_select_rows(rows) == 0
    assert rows == snapshot


def test_hero_mutation_rejects_malformed_rows() -> None:
    with pytest.raises(ValueError, match="unexpected equipselectlist row shape"):
        _mutate_hero_select_rows([{"_equipListId": 10001}])


def test_wiring_and_opt_in_scope() -> None:
    from core.apk_tooling import needs_resource_archive_patch
    from core.patch_inspector import expected_feature_keys

    options = PatchOptions(hero_exclusive_set_tickets=True)
    assert needs_resource_archive_patch(options) is True
    keys = expected_feature_keys(options)
    assert keys["hero_exclusive_set_tickets"] == (
        "Hero-Exclusive Set Ticket Completion (issue #19, opt-in)"
    )
    assert "set_ticket_completion" not in keys

    default_keys = expected_feature_keys(PatchOptions(set_ticket_completion=True))
    assert "hero_exclusive_set_tickets" not in default_keys
    assert needs_resource_archive_patch(PatchOptions()) is False


def test_all_does_not_enable_the_hero_exclusive_feature(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fwt_patcher import build_parser, run_cli

    dummy_in = tmp_path / "in.apk"
    dummy_in.write_bytes(b"PK")
    out_apk = tmp_path / "out.apk"
    called_opts: list[PatchOptions] = []

    class _Stop(RuntimeError):
        pass

    def _fake_repack(**kwargs: Any) -> None:
        called_opts.append(kwargs["options"])
        raise _Stop

    monkeypatch.setattr("fwt_patcher.repack_and_sign_apk", _fake_repack)
    for argv in (
        ["--input", str(dummy_in), "--output", str(out_apk), "--all"],
        [
            "--input",
            str(dummy_in),
            "--output",
            str(out_apk),
            "--hero-exclusive-set-tickets",
        ],
    ):
        args = build_parser().parse_args(argv)
        assert run_cli(args) == 1
    assert len(called_opts) == 2
    assert called_opts[0].set_ticket_completion is True
    assert called_opts[0].hero_exclusive_set_tickets is False
    assert called_opts[1].set_ticket_completion is False
    assert called_opts[1].hero_exclusive_set_tickets is True


def test_inspector_rejects_an_archive_without_the_target_bundle() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("files/Resources/datatable/skilldata.unity3d", b"placeholder")
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        active, details = inspect_hero_exclusive_set_tickets_assets(archive)
    assert not active
    assert "equipselectlist" in details


@pytest.mark.integration
def test_reference_archive_round_trip_and_composition(reference_apk: Path) -> None:
    with zipfile.ZipFile(reference_apk) as apk:
        stream = apk.open("assets/fwt_resources_v1.zip")
        with zipfile.ZipFile(stream) as archive:
            active, details = inspect_hero_exclusive_set_tickets_assets(archive)
            assert not active, details
            standard = prepare_set_ticket_completion_assets(archive)
            composed = prepare_hero_exclusive_set_tickets_assets(
                archive, existing_replacements=standard
            )
            assert set(composed) == {EQUIP_SELECT_PATH}
            assert prepare_hero_exclusive_set_tickets_assets(
                archive, existing_replacements=composed
            ) == {}

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(EQUIP_SELECT_PATH, composed[EQUIP_SELECT_PATH])
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        standard_active, standard_details = inspect_set_ticket_completion_assets(archive)
        hero_active, hero_details = inspect_hero_exclusive_set_tickets_assets(archive)
        assert standard_active, standard_details
        assert hero_active, hero_details
