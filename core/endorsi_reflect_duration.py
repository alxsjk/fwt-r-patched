"""Endorsi Skill 2 reflect duration fix (Feature 12.12).

The stock ``Compressed Shield`` rows (``1052739`` and its costume variant
``3149891``) carry ``_turnEnd = 0``.  The client renders the shared skill
duration as ``_turnEnd + 1`` turns (tooltip placeholder ``@0-1``), so the
37.5% Damage Reflection buff expires after one turn.  Setting ``_turnEnd = 1``
makes the buff (and the 80% Charming debuff on the same skill) last two turns.

Only the eight localized ``skilldata*.unity3d`` bundles are touched.  The
effect table is left alone: ``19206208`` / ``19206210`` (skill effect type 24,
Reflect Damage) have no duration field of their own, so the skill's turn window
is the single source of truth.  Replacements are always read from
``existing_replacements`` first so this patch composes with every other
skilldata mutation in the same build.
"""
from __future__ import annotations

import re
import zipfile
from typing import Any

SKILLDATA_PATH_RE = re.compile(r"files/Resources/datatable/skilldata[a-z]*\.unity3d")
EXPECTED_SKILLDATA_BUNDLES = 8

ENDORSI_SKILL_IDS: dict[int, int] = {
    # skill ID -> expected stock _effect01 (Reflect Damage effect)
    1052739: 19206208,
    3149891: 19206210,
}
STOCK_TURN_END = 0
TARGET_TURN_END = 1
STOCK_TURN_START = 0


def _read_source(
    archive: zipfile.ZipFile,
    path: str,
    existing_replacements: dict[str, bytes] | None,
) -> bytes:
    if existing_replacements and path in existing_replacements:
        return existing_replacements[path]
    return archive.read(path)


def _load_bundle(
    source: bytes, path: str
) -> tuple[Any, Any, dict[str, Any], list[dict[str, Any]], str, str]:
    import UnityPy

    from core.apk_tooling import _decrypt_datatable

    clear, key, iv = _decrypt_datatable(source)
    env = UnityPy.load(clear)
    objects = [obj for obj in env.objects if obj.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count in {path}: {len(objects)}")
    obj = objects[0]
    tree = obj.read_typetree()
    rows: list[dict[str, Any]] = tree.get("_data") or []
    return env, obj, tree, rows, key, iv


def _mutate(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    """Set the two Endorsi skill rows to a two-turn window."""
    by_id = {row.get("_skillId"): row for row in rows}
    for sid, effect_id in ENDORSI_SKILL_IDS.items():
        row = by_id.get(sid)
        if row is None:
            raise ValueError(f"Missing Endorsi skill {sid} in {path}")
        if row.get("_effect01") != effect_id:
            raise ValueError(
                f"Unexpected reflect effect in {path} for {sid}: "
                f"{row.get('_effect01')!r} (expected {effect_id})"
            )
        if row.get("_turnStart") != STOCK_TURN_START:
            raise ValueError(f"Unexpected _turnStart for {sid} in {path}")
        if row.get("_turnEnd") not in (STOCK_TURN_END, TARGET_TURN_END):
            raise ValueError(f"Unexpected _turnEnd for {sid} in {path}: {row.get('_turnEnd')!r}")
    for sid in ENDORSI_SKILL_IDS:
        by_id[sid]["_turnEnd"] = TARGET_TURN_END
    return rows


def prepare_endorsi_reflect_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Patch all eight localized skilldata bundles for the two-turn reflect."""
    from core.apk_tooling import _encrypt_datatable

    paths = sorted(p for p in archive.namelist() if SKILLDATA_PATH_RE.fullmatch(p))
    if len(paths) != EXPECTED_SKILLDATA_BUNDLES:
        raise ValueError(
            f"Expected {EXPECTED_SKILLDATA_BUNDLES} localized skilldata tables, found {len(paths)}"
        )
    result: dict[str, bytes] = {}
    for path in paths:
        source = _read_source(archive, path, existing_replacements)
        env, obj, tree, rows, key, iv = _load_bundle(source, path)
        expected_rows = _mutate(rows, path)
        tree["_data"] = expected_rows
        obj.save_typetree(tree)
        encoded = _encrypt_datatable(
            bytes(getattr(env.file, "save")(packer="original")),  # noqa: B009
            key,
            iv,
        )
        _env2, _obj2, _tree2, round_rows, _k, _i = _load_bundle(encoded, path)
        if round_rows != expected_rows:
            raise ValueError(f"Round-trip mismatch in {path}")
        result[path] = encoded
    return result


def inspect_endorsi_reflect_assets(archive: zipfile.ZipFile) -> bool:
    """Independently verify the two-turn window in all localized skilldata."""
    try:
        import UnityPy  # noqa: F401
    except ImportError:
        return False
    paths = [p for p in archive.namelist() if SKILLDATA_PATH_RE.fullmatch(p)]
    if len(paths) != EXPECTED_SKILLDATA_BUNDLES:
        return False
    for path in paths:
        _env, _obj, _tree, rows, _k, _i = _load_bundle(archive.read(path), path)
        by_id = {row.get("_skillId"): row for row in rows}
        for sid, effect_id in ENDORSI_SKILL_IDS.items():
            row = by_id.get(sid)
            if row is None or row.get("_effect01") != effect_id:
                return False
            if (
                row.get("_turnStart") != STOCK_TURN_START
                or row.get("_turnEnd") != TARGET_TURN_END
            ):
                return False
    return True
