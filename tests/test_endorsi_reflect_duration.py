"""Unit checks for the Endorsi two-turn reflect patch (12.12)."""
from __future__ import annotations

import io
import zipfile
from collections.abc import Callable

import pytest

from core.endorsi_reflect_duration import (
    ENDORSI_SKILL_IDS,
    SKILLDATA_PATH_RE,
    STOCK_TURN_START,
    TARGET_TURN_END,
    _mutate,
    inspect_endorsi_reflect_assets,
)


def _stock_rows() -> list[dict[str, object]]:
    return [
        {"_skillId": 1052739, "_effect01": 19206208, "_turnStart": 0, "_turnEnd": 0},
        {"_skillId": 3149891, "_effect01": 19206210, "_turnStart": 0, "_turnEnd": 0},
        {"_skillId": 9999999, "_effect01": -1, "_turnStart": 0, "_turnEnd": 0},
    ]


def test_mutate_sets_two_turn_window_on_both_endorsi_skills() -> None:
    rows = _stock_rows()
    result = _mutate(rows, "skilldataenglish.unity3d")
    assert result is rows
    by_id = {row["_skillId"]: row for row in rows}
    for sid in ENDORSI_SKILL_IDS:
        assert by_id[sid]["_turnEnd"] == TARGET_TURN_END
        assert by_id[sid]["_turnStart"] == STOCK_TURN_START
    assert by_id[9999999]["_turnEnd"] == 0


def test_mutate_is_idempotent() -> None:
    rows = _stock_rows()
    _mutate(rows, "skilldataenglish.unity3d")
    snapshot = [dict(row) for row in rows]
    _mutate(rows, "skilldataenglish.unity3d")
    assert rows == snapshot


@pytest.mark.parametrize(
    "mutation",
    [
        lambda rows: rows.pop(0),
        lambda rows: rows[0].update(_effect01=1),
        lambda rows: rows[1].update(_turnStart=3),
        lambda rows: rows[0].update(_turnEnd=9),
    ],
)
def test_mutate_rejects_unexpected_baselines(
    mutation: Callable[[list[dict[str, object]]], object],
) -> None:
    rows = _stock_rows()
    mutation(rows)
    with pytest.raises(ValueError, match="Unexpected|Missing"):
        _mutate(rows, "skilldataenglish.unity3d")


def test_skilldata_path_pattern_matches_eight_locales_only() -> None:
    names = [
        "files/Resources/datatable/skilldata.unity3d",
        "files/Resources/datatable/skilldataenglish.unity3d",
        "files/Resources/datatable/skilldatachinese.unity3d",
        "files/Resources/datatable/skilldatagerman.unity3d",
        "files/Resources/datatable/skilldatajapanese.unity3d",
        "files/Resources/datatable/skilldataspanish.unity3d",
        "files/Resources/datatable/skilldatathai.unity3d",
        "files/Resources/datatable/skilldatajapan.unity3d",
    ]
    assert all(SKILLDATA_PATH_RE.fullmatch(name) for name in names)
    assert len(names) == 8
    assert not SKILLDATA_PATH_RE.fullmatch("files/Resources/datatable/shopdataenglish.unity3d")
    assert not SKILLDATA_PATH_RE.fullmatch("files/Resources/datatable/skilldata.asset")


def test_inspector_rejects_archive_without_skilldata_bundles() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("files/Resources/datatable/shopdata.unity3d", b"placeholder")
    buffer.seek(0)
    with zipfile.ZipFile(buffer) as archive:
        assert not inspect_endorsi_reflect_assets(archive)
