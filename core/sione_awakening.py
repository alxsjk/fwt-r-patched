"""Orchestrator for Sione Awakening (Feature 12.04: --sione-awakening)."""

from __future__ import annotations

from core.sione_awakening_native import (
    apply_sione_awakening_native,
    inspect_sione_awakening_native,
)


def apply_sione_awakening(reference: bytes, patched: bytes) -> bytes:
    """Apply Sione Awakening native ELF patches onto ``patched``."""
    return apply_sione_awakening_native(reference, patched)


def inspect_sione_awakening(data: bytes | bytearray) -> bool:
    """Independently verify Sione Awakening native patches in ``libfwt_local_server.so``."""
    return inspect_sione_awakening_native(data)
