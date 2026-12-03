"""Unit tests for Sione Awakening (12.04), Rebalance (12.05), and Hero's Mark (12.06)."""

from __future__ import annotations

import struct

import pytest

from core.core_patches import (
    PatchOptions,
    validate_cave_layout,
    validate_patch_options,
)
from core.sione_awakening_native import (
    CANDIDATE_COST_ROW,
    _make_backwalk_stubs,
    _make_client_anim_cave,
    _make_rebirth_stub,
    _make_skill_stubs,
)
from core.sione_rebalance import MOVING_TYPE_POISON, SIONE_CREATURE_IDS, _f32


def test_cave_and_scratch_layout_disjoint() -> None:
    validate_cave_layout()


def test_sione_awakening_rejects_force() -> None:
    opts = PatchOptions(sione_awakening=True, allow_unknown=True)
    with pytest.raises(ValueError, match="Sione Awakening"):
        validate_patch_options(opts)


@pytest.mark.parametrize("chain_alex", [False, True])
def test_sione_native_stubs_assemble(chain_alex: bool) -> None:
    rebirth = _make_rebirth_stub(chain_alex=chain_alex)
    assert len(rebirth) > 0
    backwalk = _make_backwalk_stubs(chain_alex=chain_alex)
    assert len(backwalk) == 192
    id_stub, cost_stub, cost_row = _make_skill_stubs(chain_alex=chain_alex)
    assert len(id_stub) > 0
    assert len(cost_stub) > 0
    assert cost_row == struct.pack("<11i", *CANDIDATE_COST_ROW)
    client_cave = _make_client_anim_cave(chain_alex=chain_alex)
    assert len(client_cave) > 0


def test_sione_rebalance_constants() -> None:
    assert len(SIONE_CREATURE_IDS) == 6
    assert MOVING_TYPE_POISON == 7
    assert _f32(3000.0) == 3000.0
    assert _f32(30000.0) == 30000.0
