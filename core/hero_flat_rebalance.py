"""13.08: isolate hero bonuses from shared creature skills (issue 22)."""

from __future__ import annotations

import hashlib
import math
import struct
import zipfile
from typing import Any

from core.hp_percent_caps import _load_rows

Row = dict[str, Any]
ROOT = "files/Resources/datatable/"
LANGUAGES = ("", "english", "chinese", "japanese", "german", "spanish", "thai", "vietnamese")
KINDS = ("creaturedata", "skilldata", "skilleffecttable")
BINDINGS = ("_effect01", "_effect02", "_effect03", "_effect04")
SLOTS = tuple(f"_skill{i}" for i in range(5))
VALUES = ("_effectValue", "_effectValueFactor", "_maxParameterValue")

# IDs audited against the roster in docs/FLAT_REBALANCE_HERO_SKILLS.md.
GROUPS = {
    25: (
        18354182,
        18354192,
        18354209,
        18354210,
        18354214,
        18354256,
        18354258,
        18354262,
        18354263,
        18354264,
        18354276,
        18354277,
        18354291,
        18354292,
        18354293,
        18354294,
        18354307,
        18354309,
        18354432,
        18354433,
        21237761,
        22483031,
    ),
    28: (
        19337219,
        19337225,
        19337232,
        19337234,
        19337235,
        19337253,
        19337256,
        19337257,
        19337264,
        22482947,
    ),
    2: (
        18223106,
        18223107,
        18223108,
        18223110,
        18223111,
        18223112,
        18223113,
        18223120,
        18223127,
        18223139,
        18223144,
        18223153,
        18223168,
        18223188,
        18223189,
        19140611,
        19140612,
        19140614,
        19140626,
        19140631,
        19140633,
        19140697,
        19140704,
        19140708,
        19140723,
        19140729,
        19140740,
        19140743,
        19140745,
        19140759,
        19927042,
        19927043,
        19927049,
        19927060,
        19927062,
        19927078,
        19927079,
        22482952,
        22482964,
        22482967,
        22482999,
        22483000,
        22483008,
        22483032,
        22483208,
        24186881,
        35065857,
    ),
    3: (21499905, 21499920, 25759747),
}
HERO_SKILLS = {
    1049601,
    1049729,
    1048835,
    1048707,
    1049091,
    1049220,
    1049475,
    1049603,
    1049857,
    1049859,
    1049986,
    1050115,
    1052673,
    1049233,
    1048722,
    1048851,
    1048979,
    1048597,
    1049106,
    1049748,
    1050258,
    1050385,
    1050644,
    1051029,
    1052931,
    1053185,
    1050401,
    1048866,
    1048867,
    1049122,
    1049635,
    1049892,
    1050147,
    1050405,
    1049649,
    1049905,
    1050417,
    1049140,
    1049908,
    1049909,
    1050419,
    1050420,
    1050421,
    1049665,
    1049154,
    1049666,
    1050433,
    1050497,
    1050625,
    1050498,
    1050753,
    1049425,
    1049681,
    1048915,
    1049428,
    1049937,
    1051009,
    1052817,
    1049185,
    1050465,
    1049188,
    1056869,
    1049457,
    1049715,
    1048692,
    1052788,
    1052789,
}
SHARED_SKILLS = {
    1049601,
    1049729,
    1048835,
    1048707,
    1049091,
    1049220,
    1049475,
    1049603,
    1049857,
    1049859,
    1049986,
    1050115,
    1052673,
    1049233,
    1048722,
    1048851,
    1048979,
    1049106,
    1049748,
    1050385,
    1050644,
    1052817,
    1052931,
    1053185,
    1048866,
    1048867,
    1049122,
    1049635,
    1049892,
    1050147,
    1049649,
    1049905,
    1050417,
    1049140,
    1049908,
    1049909,
    1050419,
    1050420,
    1049665,
    1049154,
    1049666,
    1050433,
    1050625,
    1049425,
    1049681,
    1048915,
    1049428,
    1049937,
    1050465,
    1056869,
    1049457,
    1049715,
    1048692,
    1052788,
}
ENEMIES = {
    2363393,
    2363521,
    2363649,
    3279233,
    3211397,
    3212165,
    3212293,
    3212421,
    3213317,
    3215365,
    3277061,
    3277445,
    3278085,
    3278213,
    2363409,
    2363537,
    3277073,
    3279249,
    3211413,
    1114518,
    1246358,
    3211669,
    3277077,
    3281173,
    3342996,
    3344405,
    3281029,
    2363425,
    3277861,
    1181222,
    1245734,
    1246502,
    3342629,
    3342853,
    3342885,
    3343653,
    3346725,
    2363441,
    3213109,
    1180214,
    3241781,
    3277365,
    3343413,
    3343669,
    3346741,
    2363457,
    3241797,
    1180230,
    1246278,
    3277381,
    3278661,
    3343429,
    3343877,
    2363473,
    3277653,
    1180758,
    3277909,
    3278165,
    3342677,
    2363489,
    3213157,
    3346581,
    2233713,
    2363505,
    3212405,
    3277685,
    3342453,
}
HERO_ONLY = {
    19140740,
    19337253,
    19140743,
    22483208,
    19337264,
    18354258,
    18354291,
    19927060,
    18354293,
    18354294,
    19927062,
}

MULTIPLIER = {i: scale for scale, ids in GROUPS.items() for i in ids}
CLONES = {i: i + 0x8000 for i in MULTIPLIER if i not in HERO_ONLY}
COPIES = {i: i + 0x80000 for i in SHARED_SKILLS}
# Feature 12.14 replaces Lucas's stock Defense-per-Infected row (19140723) with
# a new Attack-rate row, so that effect and its hero clone are not part of the
# ownership fingerprint.  The row is still transformed when present.
SNAPSHOT_EXCLUDED_EFFECTS = frozenset({19140723}) | frozenset(
    CLONES[eid] for eid in (19140723,) if eid in CLONES
)
SNAPSHOT_EXCLUDED_SKILLS = frozenset(
    {1050385, COPIES[1050385]} if 1050385 in COPIES else {1050385}
)
# Each pair pins stock and output numerical values and ownership edges.
FINGERPRINTS: dict[bool, tuple[str, str]] = {
    False: (
        "ee9f3e1dc20afb24d7d781f516ec27ff3c7dc787fcf0b57cbcf4a14fb3b3462f",
        "2b4677c6f84f7d08271b16c2c7c79bc898516a7e5b2a5b0608abf7045257fee7",
    ),
    True: (
        "5f1eedd1288ae2c61fc882ec69f94cd6aabbe962171ede9384f4c20c87579e6e",
        "9f6148b4f55ce2235ed9a7f0d6047003a70486ba2bea6a238e762e15d7e3d706",
    ),
}


def _scaled(value: float, multiplier: int, unit: int, step: int) -> float:
    if value <= 0:
        return value
    result = round(value * unit, 3) * multiplier
    if step:
        result = math.ceil(result / step) * step
    return float(struct.unpack("<f", struct.pack("<f", result / unit))[0])


def _snapshot(tables: list[list[Row]]) -> str:
    creatures, skills, effects = tables
    effect_ids = (set(MULTIPLIER) | set(CLONES.values())) - SNAPSHOT_EXCLUDED_EFFECTS
    skill_ids = HERO_SKILLS | set(COPIES.values())
    effect_values = sorted(
        (
            r["_skillEffectId"],
            r["_skillEffectType"],
            r["_effectValueType"],
            r["_parameterKind"],
            *(r[k] for k in VALUES),
        )
        for r in effects
        if r["_skillEffectId"] in effect_ids
    )
    bindings = sorted(
        (r["_skillId"], k, r[k])
        for r in skills
        if r["_skillId"] not in SNAPSHOT_EXCLUDED_SKILLS
        for k in BINDINGS
        if r[k] in effect_ids or r["_skillId"] in COPIES.values()
    )
    slots = sorted(
        (r["_creatureId"], k, r[k]) for r in creatures for k in SLOTS if r[k] in skill_ids
    )
    return hashlib.sha256(repr((effect_values, bindings, slots)).encode()).hexdigest()


def _transform(tables: list[list[Row]]) -> None:
    creatures, skills, effects = tables
    if any(r["_skillEffectId"] in CLONES.values() for r in effects) or any(
        r["_skillId"] in COPIES.values() for r in skills
    ):
        raise ValueError("Hero flat clone ID collision")
    for row in effects.copy():
        eid = row["_skillEffectId"]
        if eid not in MULTIPLIER:
            continue
        if eid in CLONES:
            row = dict(row, _skillEffectId=CLONES[eid])
            effects.append(row)
        multiplier = MULTIPLIER[eid]
        unit = 10000 if row["_effectValueType"] == 4 else 1
        for k in VALUES:
            step = 0 if k == "_effectValueFactor" else (10 if multiplier == 3 else 50)
            row[k] = _scaled(row[k], multiplier, unit, step)
    for skill in skills.copy():
        sid = skill["_skillId"]
        if sid not in HERO_SKILLS:
            continue
        if sid in COPIES:
            skills.append(dict(skill, _skillId=COPIES[sid]))
        for field in BINDINGS:
            skill[field] = CLONES.get(skill[field], skill[field])
    for creature in creatures:
        if creature["_creatureId"] in ENEMIES:
            for slot in SLOTS:
                creature[slot] = COPIES.get(creature[slot], creature[slot])


def _validate(tables: list[list[Row]], locale: str) -> None:
    if _snapshot(tables) != FINGERPRINTS[locale == "vietnamese"][1]:
        raise ValueError(f"Hero flat values or ownership mismatch in {locale or 'base'}")
    _, skills, effects = tables
    by_effect = {r["_skillEffectId"]: r for r in effects}
    by_skill = {r["_skillId"]: r for r in skills}
    for src, dst in CLONES.items():
        original, updated = by_effect[src], by_effect[dst]
        if any(
            updated[k] != v for k, v in original.items() if k not in (*VALUES, "_skillEffectId")
        ):
            raise ValueError(f"Hero effect clone drift at {dst}")
    for src, dst in COPIES.items():
        original, updated = by_skill[src], by_skill[dst]
        if any(updated[k] != v for k, v in original.items() if k not in (*BINDINGS, "_skillId")):
            raise ValueError(f"Enemy skill copy drift at {dst}")


def _paths(locale: str) -> list[str]:
    return [f"{ROOT}{kind}{locale}.unity3d" for kind in KINDS]


def prepare_hero_flat_assets(
    archive: zipfile.ZipFile, existing_replacements: dict[str, bytes]
) -> dict[str, bytes]:
    from core.datatable_io import save_and_verify_bundle as _save_and_verify_bundle

    output: dict[str, bytes] = {}
    for locale in LANGUAGES:
        paths = _paths(locale)
        raw = [
            existing_replacements[p] if p in existing_replacements else archive.read(p)
            for p in paths
        ]
        tables = [_load_rows(item) for item in raw]
        signature = _snapshot(tables)
        stock, done = FINGERPRINTS[locale == "vietnamese"]
        if signature == done:
            _validate(tables, locale)
            continue
        if signature != stock:
            raise ValueError(f"Unexpected hero flat inputs in {locale or 'base'}")
        _transform(tables)
        _validate(tables, locale)
        for path, data, rows in zip(paths, raw, tables, strict=True):

            def replace(_old: list[Row], target: list[Row] = rows) -> tuple[bool, list[Row]]:
                return True, target

            encoded = _save_and_verify_bundle(path, data, replace)
            if encoded is None:
                raise ValueError(f"Missing hero flat result in {path}")
            output[path] = encoded
    return output


def inspect_hero_flat_assets(archive: zipfile.ZipFile) -> tuple[bool, str]:
    try:
        for locale in LANGUAGES:
            _validate([_load_rows(archive.read(p)) for p in _paths(locale)], locale)
    except (KeyError, ValueError, TypeError) as exc:
        return False, str(exc)
    return (
        True,
        "82 scaled effects, 71 isolated effect clones and 54 enemy skill copies in 8 locales",
    )
