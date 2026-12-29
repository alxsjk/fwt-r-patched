"""Shared UnityFS datatable I/O helpers for feature modules.

This module centralizes the decrypt -> UnityPy mutate -> re-encrypt ->
round-trip verification cycle that used to be copied into (and imported
privately from) a dozen feature modules.  The AES helpers stay in
``core.apk_tooling`` for compatibility and are loaded lazily here so importing a
feature module never pulls in ``cryptography`` or ``UnityPy`` at import time.
"""

from __future__ import annotations

import struct
import zipfile
from collections.abc import Callable
from typing import Any


def decrypt_datatable(data: bytes) -> tuple[bytes, str, str]:
    """Decrypts a UnityFS datatable (delegates to ``core.apk_tooling``)."""
    from core.apk_tooling import _decrypt_datatable

    return _decrypt_datatable(data)


def encrypt_datatable(clear: bytes, key: str, iv: str) -> bytes:
    """Re-encrypts a UnityFS datatable (delegates to ``core.apk_tooling``)."""
    from core.apk_tooling import _encrypt_datatable

    return _encrypt_datatable(clear, key, iv)


def f32(value: float) -> float:
    """Rounds a Python float to IEEE-754 single precision."""
    return float(struct.unpack("<f", struct.pack("<f", value))[0])


def read_source(
    archive: zipfile.ZipFile,
    path: str,
    existing_replacements: dict[str, bytes] | None = None,
) -> bytes:
    """Reads a bundle from ``existing_replacements`` when already patched."""
    if existing_replacements and path in existing_replacements:
        return existing_replacements[path]
    return archive.read(path)


def load_rows(source: bytes) -> list[dict[str, Any]]:
    """Decrypts a single-MonoBehaviour bundle and returns its ``_data`` rows."""
    import UnityPy

    clear, _key, _iv = decrypt_datatable(source)
    return [
        row
        for obj in UnityPy.load(clear).objects
        if obj.type.name == "MonoBehaviour"
        for row in (obj.read_typetree().get("_data") or [])
    ]


def patch_single_table(
    source: bytes,
    path: str,
    mutate_fn: Callable[[list[dict[str, Any]], str], list[dict[str, Any]]],
) -> bytes:
    """Decrypts, mutates, re-encrypts and round-trip verifies one datatable."""
    import UnityPy

    clear, key, iv = decrypt_datatable(source)
    env = UnityPy.load(clear)
    objects = [obj for obj in env.objects if obj.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count in {path}: {len(objects)}")
    obj = objects[0]
    tree = obj.read_typetree()
    rows: list[dict[str, Any]] = tree.get("_data") or []
    expected_rows = mutate_fn(rows, path)
    obj.save_typetree(tree)
    raw_saved = bytes(getattr(env.file, "save")(packer="original"))  # noqa: B009
    encoded = encrypt_datatable(raw_saved, key, iv)

    decoded, _, _ = decrypt_datatable(encoded)
    round_rows = [
        row
        for obj in UnityPy.load(decoded).objects
        if obj.type.name == "MonoBehaviour"
        for row in (obj.read_typetree().get("_data") or [])
    ]
    if round_rows != expected_rows:
        raise ValueError(f"Round-trip mismatch in {path}")
    return encoded


def save_and_verify_bundle(
    path: str,
    raw_bundle: bytes,
    mutate_fn: Callable[
        [list[dict[str, Any]]], tuple[bool, list[dict[str, Any]]]
    ],
) -> bytes | None:
    """Applies ``mutate_fn`` to a single-MonoBehaviour bundle with verification.

    Returns ``None`` when the mutator reports no change (idempotent no-op).
    """
    import UnityPy

    clear, key, iv = decrypt_datatable(raw_bundle)
    env = UnityPy.load(clear)
    objects = [obj for obj in env.objects if obj.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count in {path}: {len(objects)}")
    obj = objects[0]
    tree = obj.read_typetree()
    rows: list[dict[str, Any]] = tree.get("_data") or []
    changed, expected = mutate_fn(rows)
    if not changed:
        return None
    tree["_data"] = expected
    obj.save_typetree(tree)

    encoded = encrypt_datatable(
        bytes(getattr(env.file, "save")(packer="original")),  # noqa: B009
        key,
        iv,
    )
    reloaded, _, _ = decrypt_datatable(encoded)
    reloaded_objs = [
        obj for obj in UnityPy.load(reloaded).objects if obj.type.name == "MonoBehaviour"
    ]
    if len(reloaded_objs) != 1:
        raise ValueError(f"Unexpected reloaded object count in {path}")
    decoded: list[dict[str, Any]] = (
        reloaded_objs[0].read_typetree().get("_data") or []
    )
    if decoded != expected:
        raise ValueError(f"Round-trip mismatch in {path}")
    return encoded
