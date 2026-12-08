"""Orchestrator for Kitty Awakening (Feature 12.09: --kitty-awakening)."""

from __future__ import annotations

from core.kitty_awakening_native import (
    apply_kitty_awakening_native,
    inspect_kitty_awakening_native,
)


def apply_kitty_awakening(
    reference: bytes,
    patched: bytes,
    *,
    use_skill3_anim: bool = False,
) -> bytes:
    """Apply Kitty Awakening native ELF patches onto ``patched``."""
    return apply_kitty_awakening_native(reference, patched, use_skill3_anim=use_skill3_anim)


def inspect_kitty_awakening(data: bytes | bytearray) -> bool:
    """Independently verify Kitty Awakening native patches in ``libfwt_local_server.so``."""
    return inspect_kitty_awakening_native(data)
