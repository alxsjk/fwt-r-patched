"""Unit tests for Feature 07.13: Guild Raid boss 0% debuff resistance."""

from __future__ import annotations

import pytest

from core.guild_raid_qol_assets import (
    GUILD_RAID_BOSS_RESIST_EFFECT_ID,
    GUILD_RAID_BOSS_RESIST_EFFECT_TYPE,
    inspect_skilleffect_boss_resist_rows,
    patch_skilleffect_boss_resist_rows,
)


def _row(value=0.30, factor=0.01, effect_type=GUILD_RAID_BOSS_RESIST_EFFECT_TYPE):
    return {
        "_skillEffectId": GUILD_RAID_BOSS_RESIST_EFFECT_ID,
        "_skillEffectType": effect_type,
        "_effectValue": value,
        "_effectValueFactor": factor,
        "_effectName": "저항력",
    }


def test_patch_zeroes_stock_values_and_is_idempotent() -> None:
    rows = [_row()]
    assert patch_skilleffect_boss_resist_rows(rows) == 1
    assert rows[0]["_effectValue"] == 0.0
    assert rows[0]["_effectValueFactor"] == 0.0
    assert patch_skilleffect_boss_resist_rows(rows) == 0


def test_patch_rejects_unexpected_stock_values() -> None:
    with pytest.raises(ValueError, match="Unexpected stock resistance values"):
        patch_skilleffect_boss_resist_rows([_row(value=0.55)])


def test_patch_rejects_wrong_effect_type() -> None:
    with pytest.raises(ValueError, match="is type"):
        patch_skilleffect_boss_resist_rows([_row(effect_type=0)])


def test_patch_requires_the_effect_row() -> None:
    with pytest.raises(ValueError, match="not found"):
        patch_skilleffect_boss_resist_rows([{"_skillEffectId": 1, "_skillEffectType": 0}])


def test_inspect_reports_state() -> None:
    rows = [_row()]
    active, message = inspect_skilleffect_boss_resist_rows(rows)
    assert active is False
    assert "0.300" in message
    patch_skilleffect_boss_resist_rows(rows)
    active, message = inspect_skilleffect_boss_resist_rows(rows)
    assert active is True
    assert "zeroed" in message


def test_inspect_reports_missing_row() -> None:
    active, message = inspect_skilleffect_boss_resist_rows([{"_skillEffectId": 1}])
    assert active is False
    assert "not found" in message
