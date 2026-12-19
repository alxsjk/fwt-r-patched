"""HP-percent Attack/Defense buff cap multipliers (Feature 13.07).

The hero skills and set effects that add a percentage of HP as Attack or Defense clamp the
result with ``SkillEffectTable._maxParameterValue``.  The stock caps (15,000 Attack for the
Lucas / Valkyrie rows, 10,000 for the Pink Bean / Dojin / set-Attack rows, 5,000 for Valkyrie
Defense and 6,000 for the set-Defense row) start clipping on the first HP gem, far below the
gem ladder ceiling.

Feature 13.07 applies the flat-attribute rule of issue #21 to those caps -- Attack rows x25 and
Defense rows x2 -- so the caps become 375,000 / 250,000 / 10,000 / 12,000.  Only datatable
bundles are touched:

* the eight localized ``skilleffecttable*`` bundles: the seven cap rows change, three rows are
  cloned (``37163013``, ``37031938``, ``37097474``) so the boss / Revenant Mace variants keep the
  stock caps, and the two untouched rows (``37163011``, ``37228545``) are asserted;
* the eight localized ``skilldata*`` bundles: ``1050387`` and ``1050113`` are repointed to the
  clones (``1050113`` for both its Attack and Defense rows) and the cap literals inside the
  affected tooltips follow the new numbers, keeping each locale's thousands separator.

German and Spanish ship ``-1`` placeholders for all of these skills (kept as placeholders);
Thai has ``-1`` for the two ``Strange Vagabond`` skills; Vietnamese has no rows for the four
set skills ``12603671`` / ``12603672`` / ``12603689`` / ``12603696`` (left absent).

Every stock value is asserted before the edit and the patched bundle is re-read to prove
``decoded == expected`` (``core.alex_rebalance._save_and_verify_bundle``).
"""
from __future__ import annotations

import copy
import re
import struct
import zipfile
from typing import Any

SKILLEFFECT_PATH_RE = re.compile(
    r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d"
)
SKILLDATA_PATH_RE = re.compile(r"files/Resources/datatable/skilldata[a-z]*\.unity3d")
EXPECTED_BUNDLES = 8

ATTACK_CAP_MULTIPLIER = 25
DEFENSE_CAP_MULTIPLIER = 2

#: skillEffectId -> (stock cap, patch cap).  Attack rows x25, Defense rows x2.
CAP_TARGETS: dict[int, tuple[float, float]] = {
    37163009: (15000.0, 375000.0),  # Lucas Skill 2 (5.5% Max HP), shared with boss 1083155
    37031937: (15000.0, 375000.0),  # Valkyrie passive Attack (5.5% current HP)
    37163010: (10000.0, 250000.0),  # Pink Bean passive (5.5% Max HP)
    37163012: (10000.0, 250000.0),  # Dojin passive (5.5% Max HP)
    156242021: (10000.0, 250000.0),  # set effect Attack (5% Max HP)
    37097473: (5000.0, 10000.0),  # Valkyrie passive Defense (5.5% current HP)
    156242020: (6000.0, 12000.0),  # set effect Defense (5% Max HP)
}

#: skillEffectId -> stock cap of rows that must never change.
UNTOUCHED_CAPS: dict[int, float] = {
    37163011: 30000.0,  # Lucas boss-only row (3299091)
    37228545: -1.0,  # unused sentinel row
}

#: Unexpected row -> expected SkillEffectType, for every row this feature reads.
EXPECTED_ROW_TYPES: dict[int, int] = {
    37163009: 138,  # APUpByMaxHpPercent
    37031937: 136,  # APUpByCurrentHpPercent
    37163010: 138,
    37163012: 138,
    156242021: 138,
    37097473: 137,  # DRUpByCurrentHpPercent
    156242020: 139,  # DRUpByMaxHpPercent
    37163011: 138,
    37228545: 139,
}

#: clone skillEffectId -> (source skillEffectId, patch cap).  Playable-only support rows.
CLONE_ROWS: dict[int, tuple[int, float]] = {
    37163013: (37163009, 375000.0),
    37031938: (37031937, 375000.0),
    37097474: (37097473, 10000.0),
}

#: playable skillId -> {effect field: (stock effect id, clone effect id)}
SKILL_REPOINTS: dict[int, dict[str, tuple[int, int]]] = {
    1050387: {"_effect02": (37163009, 37163013)},
    1050113: {"_effect01": (37031937, 37031938), "_effect02": (37097473, 37097474)},
}

#: boss / Revenant Mace skills that must keep pointing at the stock rows.
STOCK_BOUND_SKILLS: dict[int, dict[str, int]] = {
    1083155: {"_effect02": 37163009},
    2299025: {"_effect01": 37031937, "_effect02": 37097473},
}

#: skillId -> cap literals to rewrite inside the localized tooltip: (stock value, patch value)
TOOLTIP_CAPS: dict[int, tuple[tuple[int, int], ...]] = {
    1050387: ((15000, 375000),),  # Lucas Skill 2
    1051025: ((10000, 250000),),  # Pink Bean
    1052785: ((10000, 250000),),  # Dojin
    1050113: ((15000, 375000), (5000, 10000)),  # Valkyrie Attack and Defense
    12603459: ((6000, 12000),),  # Stone Monkey's Treasure 1 (Defense)
    12603460: ((10000, 250000),),  # Stone Monkey's Treasure 2 (Attack)
    12603671: ((6000, 12000),),  # Free Soul (Defense)
    12603672: ((10000, 250000),),  # Proud Wanderer (Attack)
    12603689: ((6000, 12000),),  # Wave Controlling (Defense)
    12603696: ((10000, 250000),),  # Scuba Diving (Attack)
}

#: Set skills the Vietnamese table does not ship at all.
OPTIONAL_TOOLTIP_SKILLS: frozenset[int] = frozenset({12603671, 12603672, 12603689, 12603696})

PLACEHOLDER_TOOLTIP = "-1"
SUPPORTED_SKILLDATA_LOCALES: frozenset[str] = frozenset(
    {"", "chinese", "english", "german", "japanese", "spanish", "thai", "vietnamese"}
)


def _f32(value: float) -> float:
    return float(struct.unpack("<f", struct.pack("<f", value))[0])


def _close(actual: Any, expected: float, tol: float = 1e-3) -> bool:
    try:
        return abs(float(actual) - expected) <= tol
    except (TypeError, ValueError):
        return False


def _unique_row(
    rows: list[dict[str, Any]], field: str, value: int, path: str, label: str
) -> dict[str, Any]:
    matches = [row for row in rows if row.get(field) == value]
    if len(matches) != 1:
        raise ValueError(f"{label} {value} appears {len(matches)} times in {path}")
    return matches[0]


def _assert_effect_type(row: dict[str, Any], effect_id: int, path: str) -> None:
    expected = EXPECTED_ROW_TYPES.get(effect_id)
    if expected is not None and row.get("_skillEffectType") != expected:
        raise ValueError(
            f"effect {effect_id} in {path} has unexpected type "
            f"{row.get('_skillEffectType')!r} (expected {expected})"
        )


def _skilldata_locale_suffix(path: str) -> str:
    match = re.search(r"files/Resources/datatable/skilldata([a-z]*)\.unity3d$", path)
    if match is None or match.group(1) not in SUPPORTED_SKILLDATA_LOCALES:
        raise ValueError(f"Unsupported skilldata bundle path: {path}")
    return match.group(1)


def _literal_pattern(value: int) -> re.Pattern[str]:
    plain = str(value)
    grouped = f"{value:,}"
    alternatives = re.escape(plain) if grouped == plain else f"{re.escape(grouped)}|{re.escape(plain)}"
    return re.compile(rf"(?<![\d,])(?:{alternatives})(?!\d)")


def _rewrite_tooltip(tooltip: str, pairs: tuple[tuple[int, int], ...]) -> str:
    """Replace every stock cap literal, keeping the locale's thousands separator."""
    text = tooltip
    for stock, target in pairs:
        pattern = _literal_pattern(stock)

        def _replace(match: re.Match[str], _target: int = target) -> str:
            return f"{_target:,}" if "," in match.group(0) else str(_target)

        text = pattern.sub(_replace, text)
    return text


def _mutate_effect_rows(rows: list[dict[str, Any]], path: str) -> int:
    """Multiply the seven caps, clone the three shared rows and assert the two untouched ones."""
    changed = 0

    for effect_id, (stock, target) in CAP_TARGETS.items():
        row = _unique_row(rows, "_skillEffectId", effect_id, path, "cap effect")
        _assert_effect_type(row, effect_id, path)
        current = row.get("_maxParameterValue")
        if _close(current, target):
            continue
        if not _close(current, stock):
            raise ValueError(
                f"unexpected stock cap for effect {effect_id} in {path}: {current!r}"
            )
        row["_maxParameterValue"] = _f32(target)
        changed += 1

    for clone_id, (source_id, target) in CLONE_ROWS.items():
        existing = [
            row for row in rows if row.get("_skillEffectId") == clone_id
        ]
        if existing:
            if len(existing) != 1:
                raise ValueError(
                    f"clone effect {clone_id} appears {len(existing)} times in {path}"
                )
            if not _close(existing[0].get("_maxParameterValue"), target):
                raise ValueError(
                    f"clone effect {clone_id} in {path} has cap "
                    f"{existing[0].get('_maxParameterValue')!r} (expected {target})"
                )
            _assert_effect_type(existing[0], source_id, path)
            continue
        source = _unique_row(rows, "_skillEffectId", source_id, path, "clone source")
        _assert_effect_type(source, source_id, path)
        clone = copy.deepcopy(source)
        clone["_skillEffectId"] = clone_id
        clone["_maxParameterValue"] = _f32(target)
        rows.append(clone)
        changed += 1

    for effect_id, stock in UNTOUCHED_CAPS.items():
        row = _unique_row(rows, "_skillEffectId", effect_id, path, "untouched effect")
        _assert_effect_type(row, effect_id, path)
        if not _close(row.get("_maxParameterValue"), stock):
            raise ValueError(
                f"untouched effect {effect_id} in {path} changed: "
                f"{row.get('_maxParameterValue')!r}"
            )

    return changed


def _mutate_skill_rows(rows: list[dict[str, Any]], path: str) -> int:
    """Repoint the playable skills and rewrite the tooltip cap literals."""
    changed = 0

    for skill_id, repoints in SKILL_REPOINTS.items():
        row = _unique_row(rows, "_skillId", skill_id, path, "playable skill")
        for field, (stock, clone) in repoints.items():
            current = row.get(field)
            if current == clone:
                continue
            if current != stock:
                raise ValueError(
                    f"skill {skill_id} in {path} binds {field}={current!r} "
                    f"(expected {stock} or {clone})"
                )
            row[field] = clone
            changed += 1

    for skill_id, stock_fields in STOCK_BOUND_SKILLS.items():
        row = _unique_row(rows, "_skillId", skill_id, path, "stock-bound skill")
        for field, expected in stock_fields.items():
            if row.get(field) != expected:
                raise ValueError(
                    f"skill {skill_id} in {path} binds {field}={row.get(field)!r} "
                    f"(expected stock {expected})"
                )

    for skill_id, pairs in TOOLTIP_CAPS.items():
        matches = [row for row in rows if row.get("_skillId") == skill_id]
        if not matches:
            if skill_id in OPTIONAL_TOOLTIP_SKILLS:
                continue
            raise ValueError(f"Missing skill {skill_id} in {path}")
        row = matches[0]
        tooltip = row.get("_tooltip")
        if tooltip is None or str(tooltip) == PLACEHOLDER_TOOLTIP:
            continue
        text = str(tooltip)
        rewritten = _rewrite_tooltip(text, pairs)
        if rewritten != text:
            row["_tooltip"] = rewritten
            changed += 1
        elif not any(_literal_pattern(target).search(text) for _stock, target in pairs):
            raise ValueError(
                f"skill {skill_id} in {path} has unexpected tooltip without a cap literal"
            )

    return changed


def prepare_hp_percent_cap_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare the eight localized effect and skill tables for feature 13.07."""
    from core.alex_rebalance import _save_and_verify_bundle

    names = archive.namelist()
    effect_paths = sorted(p for p in names if SKILLEFFECT_PATH_RE.fullmatch(p))
    skill_paths = sorted(p for p in names if SKILLDATA_PATH_RE.fullmatch(p))
    if len(effect_paths) != EXPECTED_BUNDLES:
        raise ValueError(
            f"Expected {EXPECTED_BUNDLES} localized skilleffecttable bundles, "
            f"found {len(effect_paths)}"
        )
    if len(skill_paths) != EXPECTED_BUNDLES:
        raise ValueError(
            f"Expected {EXPECTED_BUNDLES} localized skilldata bundles, "
            f"found {len(skill_paths)}"
        )

    def read_source(path: str) -> bytes:
        if existing_replacements and path in existing_replacements:
            return existing_replacements[path]
        return archive.read(path)

    replacements: dict[str, bytes] = {}

    for path in effect_paths:
        def mutate_effects(
            rows: list[dict[str, Any]], _path: str = path
        ) -> tuple[bool, list[dict[str, Any]]]:
            return _mutate_effect_rows(rows, _path) > 0, rows

        patched = _save_and_verify_bundle(path, read_source(path), mutate_effects)
        if patched is not None:
            replacements[path] = patched

    for path in skill_paths:
        def mutate_skills(
            rows: list[dict[str, Any]], _path: str = path
        ) -> tuple[bool, list[dict[str, Any]]]:
            return _mutate_skill_rows(rows, _path) > 0, rows

        patched = _save_and_verify_bundle(path, read_source(path), mutate_skills)
        if patched is not None:
            replacements[path] = patched

    return replacements


def _load_rows(source: bytes) -> list[dict[str, Any]]:
    import UnityPy

    from core.apk_tooling import _decrypt_datatable

    clear, _key, _iv = _decrypt_datatable(source)
    objects = [o for o in UnityPy.load(clear).objects if o.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count: {len(objects)}")
    return objects[0].read_typetree().get("_data") or []


def inspect_hp_percent_cap_assets(archive: zipfile.ZipFile) -> tuple[bool, str]:
    """Independently verify feature 13.07 across the sixteen localized bundles."""
    try:
        names = archive.namelist()
        effect_paths = sorted(p for p in names if SKILLEFFECT_PATH_RE.fullmatch(p))
        skill_paths = sorted(p for p in names if SKILLDATA_PATH_RE.fullmatch(p))
        if len(effect_paths) != EXPECTED_BUNDLES:
            return False, (
                f"expected {EXPECTED_BUNDLES} skilleffecttable bundles, "
                f"found {len(effect_paths)}"
            )
        if len(skill_paths) != EXPECTED_BUNDLES:
            return False, (
                f"expected {EXPECTED_BUNDLES} skilldata bundles, found {len(skill_paths)}"
            )

        for path in effect_paths:
            rows = _load_rows(archive.read(path))
            for effect_id, (_stock, target) in CAP_TARGETS.items():
                matches = [r for r in rows if r.get("_skillEffectId") == effect_id]
                if len(matches) != 1:
                    return False, f"cap effect {effect_id} missing in {path}"
                if not _close(matches[0].get("_maxParameterValue"), target):
                    return False, (
                        f"cap effect {effect_id} is "
                        f"{matches[0].get('_maxParameterValue')!r} in {path}"
                    )
            for clone_id, (source_id, target) in CLONE_ROWS.items():
                matches = [r for r in rows if r.get("_skillEffectId") == clone_id]
                if len(matches) != 1:
                    return False, f"clone effect {clone_id} missing in {path}"
                if not _close(matches[0].get("_maxParameterValue"), target):
                    return False, (
                        f"clone effect {clone_id} is "
                        f"{matches[0].get('_maxParameterValue')!r} in {path}"
                    )
                if matches[0].get("_skillEffectType") != EXPECTED_ROW_TYPES[source_id]:
                    return False, f"clone effect {clone_id} has wrong type in {path}"
            for effect_id, stock in UNTOUCHED_CAPS.items():
                matches = [r for r in rows if r.get("_skillEffectId") == effect_id]
                if len(matches) != 1 or not _close(
                    matches[0].get("_maxParameterValue"), stock
                ):
                    return False, f"untouched effect {effect_id} moved in {path}"

        for path in skill_paths:
            rows = _load_rows(archive.read(path))
            for skill_id, repoints in SKILL_REPOINTS.items():
                matches = [r for r in rows if r.get("_skillId") == skill_id]
                if len(matches) != 1:
                    return False, f"playable skill {skill_id} missing in {path}"
                for field, (_stock, clone) in repoints.items():
                    if matches[0].get(field) != clone:
                        return False, f"skill {skill_id} does not bind {clone} in {path}"
            for skill_id, stock_fields in STOCK_BOUND_SKILLS.items():
                matches = [r for r in rows if r.get("_skillId") == skill_id]
                if len(matches) != 1:
                    return False, f"stock-bound skill {skill_id} missing in {path}"
                for field, expected in stock_fields.items():
                    if matches[0].get(field) != expected:
                        return False, f"skill {skill_id} lost stock binding in {path}"
            for skill_id, pairs in TOOLTIP_CAPS.items():
                matches = [r for r in rows if r.get("_skillId") == skill_id]
                if not matches:
                    if skill_id in OPTIONAL_TOOLTIP_SKILLS:
                        continue
                    return False, f"tooltip skill {skill_id} missing in {path}"
                tooltip = matches[0].get("_tooltip")
                if tooltip is None or str(tooltip) == PLACEHOLDER_TOOLTIP:
                    continue
                text = str(tooltip)
                for stock, target in pairs:
                    if _literal_pattern(stock).search(text):
                        return False, (
                            f"stock cap literal {stock} still in skill {skill_id} of {path}"
                        )
                    if not _literal_pattern(target).search(text):
                        return False, (
                            f"patch cap literal {target} missing in skill {skill_id} of {path}"
                        )

        return True, (
            "16 bundles verified: caps 375,000/250,000/10,000/12,000, 3 clones, tooltips"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"HP-percent buff cap check failed: {exc}"
