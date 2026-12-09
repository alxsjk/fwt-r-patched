"""Kitty Skill, Passive & Terrain Rebalance (Feature 12.10: --kitty-rebalance).

Rebalances Kitty's kit across all 24 localized UnityFS datatables
(8 ``creaturedata*``, 8 ``skilldata*``, 8 ``skilleffecttable*``):
- Terrain advantage: adds Lava (``_moveType1 = 6``) alongside Glacier
  (``_moveType0 = 4``) on all Kitty rows (``0x110061..0x110066``, ``0x310065``).
- Skill 1 (``1048673`` TX-01): 135%–200% Atk damage, Sione S1 range ``(5, 0)``,
  Amora S2 3x3 square AoE ``(1, 1)``, keeps -2 Move on DoT targets.
- Skill 2 (``1048674`` Cannon): 160%–200% Atk damage, pushes every enemy in the
  ray 5 tiles away (one skill range) to the farthest reachable tile, ignoring
  blockers — ``_effectTarget = 0`` ("all affected targets", the stock Lily /
  Warrior Guardian family) with a guaranteed ``_effectChance = 1.0``. Forces
  them all to face away (Khun Aguero type 207, ``_effectTarget = 0``) *before*
  the push and the blast, then keeps the stock Stun on DoT targets. Resolution
  order (``_effect01`` → ``_effect04``) is face-away → push → stun → damage,
  with damage in the last active slot as the engine requires.
- Skill 3 (``1048676`` Napalm): 200%–250% Atk damage, 60%–100% DoT, 20%–40%
  Weakening.
- Passive (``1048675`` Master of Mechanics): level-scaled across the 9 upgrade
  steps, with no even/odd turn logic:
  ``_effect01`` MAX HP recovery 2%→20% **every turn**; ``_effect02`` +0.5%→+5%
  Atk per enemy in range; ``_effect03`` +1%→+10% Atk while standing on Lava
  terrain (``precondition = 116`` with ``_preconValue = 6.0``, the stock
  "while on Lava terrain" mechanism).
"""

from __future__ import annotations

import copy
import re
import struct
import zipfile
from typing import Any

KITTY_CREATURE_IDS = (
    0x110061,
    0x110062,
    0x110063,
    0x110064,
    0x110065,
    0x110066,
    0x310065,
)
KITTY_MOVE_TYPE_GLACIER = 4
KITTY_MOVE_TYPE_LAVA = 6

KITTY_S1_ID = 1048673
KITTY_S2_ID = 1048674
KITTY_S3_ID = 1048676
KITTY_PASSIVE_ID = 1048675

# Stock Stun row of Skill 2 (type 8, `precondition = 5` — target under DoT).
# The rebalance keeps it but moves it after the face-away and the push.
KITTY_S2_STUN_EFF = 17371177

# Skill 2 push distance, in tiles. Matches the skill's own cast range (``_range``
# = 5, ``_skillRangeType`` = 5), so the target is knocked back across exactly one
# full skill range.
KITTY_S2_PUSH_TILES = 5.0

# Collision-free new effect IDs (audited across all 8 locales)
KITTY_S1_DMG_EFF = 0x10006101
KITTY_S2_PUSH_EFF = 0x10006102
KITTY_S2_FACE_AWAY_EFF = 0x10006103
KITTY_S2_DMG_EFF = 0x10006104
KITTY_S3_DOT_EFF = 0x10006105
KITTY_S3_WEAKEN_EFF = 0x10006106
KITTY_S3_DMG_EFF = 0x10006107
KITTY_PASSIVE_PER_ENEMY_EFF = 0x10006108
KITTY_PASSIVE_LAVA_ATK_EFF = 0x10006109
KITTY_PASSIVE_HEAL_EFF = 0x1000610C

# Passive tuning curves, (Lv 1, Lv 10) over 9 upgrade steps. Every value scales
# with the passive level; no even/odd turn logic remains.
KITTY_PASSIVE_PER_ENEMY_ATK = (0.005, 0.05)   # +0.5% -> +5% Attack per enemy in range
KITTY_PASSIVE_LAVA_ATK = (0.01, 0.10)         # +1% -> +10% Attack while on Lava terrain
KITTY_PASSIVE_HEAL_RATE = (0.02, 0.20)        # 2% -> 20% MAX HP recovery every turn

# `EffectConditionType` 116 = "while the caster stands on terrain <_preconValue>"
# (stock set effects 152047732/152047733 read "Increases Attack by 5% while on
# Lava terrain").
PRECOND_ON_TERRAIN = 116
PRECOND_UNCONDITIONAL = 255
DONOR_PASSIVE_HEAL = 22089736

ALL_NEW_REBALANCE_EFFS = (
    KITTY_S1_DMG_EFF,
    KITTY_S2_PUSH_EFF,
    KITTY_S2_FACE_AWAY_EFF,
    KITTY_S2_DMG_EFF,
    KITTY_S3_DOT_EFF,
    KITTY_S3_WEAKEN_EFF,
    KITTY_S3_DMG_EFF,
    KITTY_PASSIVE_PER_ENEMY_EFF,
    KITTY_PASSIVE_LAVA_ATK_EFF,
    KITTY_PASSIVE_HEAL_EFF,
)

# Donor effect IDs
DONOR_S1_DMG = 16846873
DONOR_S2_PUSH = 34869344          # Warrior Guardian: type 122, target 0, value 3, guaranteed
DONOR_S2_FACE_AWAY = 50728961   # Khun passive sub-skill (type 207)
DONOR_S2_DMG = 16846880
DONOR_S3_DOT = 17174564
DONOR_S3_WEAKEN = 19075106
DONOR_S3_DMG = 16846881
DONOR_PASSIVE_PER_ENEMY = 22155267
DONOR_PASSIVE_ATK_UP = 22614168  # Momo passive APUpRate (type 58)

KITTY_S2_TOOLTIP = (
    "Summons a laser cannon that forces every enemy in its path to face away "
    "from Kitty before the blast, pushing them [FF0000]{3}[FFFFFF] tiles away "
    "and dealing [FF0000]{0}%[FFFFFF] of Attack. Also [FF0000]Stuns[FFFFFF] "
    "enemies under damage over time for {2} turn(s) at a [00D4FF]{1}%[FFFFFF] "
    "chance.@4-3@3-0@0-1@2-3"
)
KITTY_PASSIVE_TOOLTIP = (
    "Kitty's Attack increases by [41FF3A]{0}%[FFFFFF] for [00D4FF]every enemy "
    "in range[FFFFFF] and by [41FF3A]{2}%[FFFFFF] while she stands on "
    "[00D4FF]Lava terrain[FFFFFF]. Additionally, she recovers "
    "[41FF3A]{1}%[FFFFFF] of MAX HP every turn through auto-fix."
    "@2-3@1-3@3-3"
)


def _f32(value: float) -> float:
    return float(struct.unpack("<f", struct.pack("<f", value))[0])


def _lv_curve(bounds: tuple[float, float]) -> tuple[float, float]:
    """Return ``(_effectValue, _effectValueFactor)`` for a ``(Lv 1, Lv 10)`` pair.

    Standard hero skills have 9 upgrade steps above Lv 1, so the effective value
    is ``value + (level - 1) * factor``.
    """
    lv1, lv10 = bounds
    return _f32(lv1), _f32((lv10 - lv1) / 9.0)


def _s2_slots() -> dict[str, int]:
    """Skill 2 effect-slot layout — single source for the patch and the inspector."""
    return {
        "_effect01": KITTY_S2_FACE_AWAY_EFF,
        "_effect02": KITTY_S2_PUSH_EFF,
        "_effect03": KITTY_S2_STUN_EFF,
        "_effect04": KITTY_S2_DMG_EFF,
    }


def _read_source(
    archive: zipfile.ZipFile,
    path: str,
    existing_replacements: dict[str, bytes] | None,
) -> bytes:
    if existing_replacements and path in existing_replacements:
        return existing_replacements[path]
    return archive.read(path)


def _patch_table(source: bytes, path: str, mutate_fn: Any) -> bytes:
    import UnityPy

    from core.apk_tooling import _decrypt_datatable, _encrypt_datatable

    clear, key, iv = _decrypt_datatable(source)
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
    encoded = _encrypt_datatable(raw_saved, key, iv)

    decoded, _, _ = _decrypt_datatable(encoded)
    round_rows = [
        row
        for o in UnityPy.load(decoded).objects
        if o.type.name == "MonoBehaviour"
        for row in (o.read_typetree().get("_data") or [])
    ]
    if round_rows != expected_rows:
        raise ValueError(f"Round-trip mismatch in {path}")
    return encoded


def _mutate_creature(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    matched = 0
    for row in rows:
        if row.get("_creatureId") in KITTY_CREATURE_IDS:
            row["_moveType1"] = KITTY_MOVE_TYPE_LAVA
            matched += 1
    if matched < 6:
        raise ValueError(f"Expected >= 6 Kitty rows in {path}, found {matched}")
    return rows


def _find_donor(rows: list[dict[str, Any]], eff_id: int, fallback_type: int, path: str) -> dict[str, Any]:
    hits = [r for r in rows if r.get("_skillEffectId") == eff_id]
    if not hits:
        hits = [r for r in rows if r.get("_skillEffectType") == fallback_type][:1]
    if not hits:
        raise ValueError(f"Missing donor effect {eff_id} (type {fallback_type}) in {path}")
    return copy.deepcopy(hits[0])


def _mutate_effects(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    existing = {r.get("_skillEffectId") for r in rows}
    for eid in ALL_NEW_REBALANCE_EFFS:
        if eid in existing:
            raise ValueError(f"Effect ID {eid:#x} already exists in {path}")

    s1_dmg = _find_donor(rows, DONOR_S1_DMG, 0, path)
    s1_dmg.update(
        _skillEffectId=KITTY_S1_DMG_EFF,
        _effectValue=_f32(1.35),
        _effectValueFactor=_f32((2.00 - 1.35) / 9.0),
    )

    s2_push = _find_donor(rows, DONOR_S2_PUSH, 122, path)
    s2_push.update(
        _skillEffectId=KITTY_S2_PUSH_EFF,
        _skillEffectType=122,
        # `_effectTarget = 0` is the "push away from the caster, resolving to the
        # farthest reachable tile" family (59 stock rows, e.g. Lily's Dusting),
        # which ignores blocking units on the path. The previous donor used
        # `_effectTarget = 7` — a straight-line push (Camelia/Yuri) that needs a
        # clear corridor and silently did nothing when two enemies shared the
        # line.
        _effectTarget=0,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _effectValueType=1,
        # Guaranteed push: the old clone inherited the donor's 55% (+5%/level)
        # chance, so the knockback could simply not happen.
        _effectChance=_f32(1.0),
        _effectChanceFactor=_f32(-1.0),
        _effectValue=_f32(KITTY_S2_PUSH_TILES),
        _effectValueFactor=_f32(0.0),
    )

    s2_face = _find_donor(rows, DONOR_S2_FACE_AWAY, 207, path)
    s2_face.update(
        _skillEffectId=KITTY_S2_FACE_AWAY_EFF,
        _skillEffectType=207,
        _effectTarget=0,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _effectValueType=1,
        _effectValue=_f32(1.0),
        _effectValueFactor=_f32(0.0),
    )

    s2_dmg = _find_donor(rows, DONOR_S2_DMG, 0, path)
    s2_dmg.update(
        _skillEffectId=KITTY_S2_DMG_EFF,
        _effectValue=_f32(1.60),
        _effectValueFactor=_f32((2.00 - 1.60) / 9.0),
    )

    s3_dot = _find_donor(rows, DONOR_S3_DOT, 5, path)
    s3_dot.update(
        _skillEffectId=KITTY_S3_DOT_EFF,
        _effectValue=_f32(0.60),
        _effectValueFactor=_f32((1.00 - 0.60) / 9.0),
    )

    s3_weak = _find_donor(rows, DONOR_S3_WEAKEN, 22, path)
    s3_weak.update(
        _skillEffectId=KITTY_S3_WEAKEN_EFF,
        _effectValue=_f32(0.20),
        _effectValueFactor=_f32((0.40 - 0.20) / 9.0),
    )

    s3_dmg = _find_donor(rows, DONOR_S3_DMG, 0, path)
    s3_dmg.update(
        _skillEffectId=KITTY_S3_DMG_EFF,
        _effectValue=_f32(2.00),
        _effectValueFactor=_f32((2.50 - 2.00) / 9.0),
    )

    p_enemy = _find_donor(rows, DONOR_PASSIVE_PER_ENEMY, 51, path)
    p_enemy_value, p_enemy_factor = _lv_curve(KITTY_PASSIVE_PER_ENEMY_ATK)
    p_enemy.update(
        _skillEffectId=KITTY_PASSIVE_PER_ENEMY_EFF,
        _effectValue=_f32(p_enemy_value),
        _effectValueFactor=_f32(p_enemy_factor),
    )

    # Terrain-conditional Attack: the same mechanism stock set effects use
    # ("Increases Attack by X% while on Lava terrain": rows 152047732/3 —
    # `_precondition = 116` with `_preconValue` holding the MovingType).
    p_lava = _find_donor(rows, DONOR_PASSIVE_ATK_UP, 58, path)
    p_lava_value, p_lava_factor = _lv_curve(KITTY_PASSIVE_LAVA_ATK)
    p_lava.update(
        _skillEffectId=KITTY_PASSIVE_LAVA_ATK_EFF,
        _skillEffectType=58,
        _effectTarget=1,
        _precondition=PRECOND_ON_TERRAIN,
        _preconValue=_f32(float(KITTY_MOVE_TYPE_LAVA)),
        _effectValueType=2,
        _effectValue=_f32(p_lava_value),
        _effectValueFactor=_f32(p_lava_factor),
    )

    # MAX HP recovery on every turn: clone of Kitty's stock heal row with the
    # turn-parity condition (94) dropped for the unconditional value.
    p_heal = _find_donor(rows, DONOR_PASSIVE_HEAL, 50, path)
    p_heal_value, p_heal_factor = _lv_curve(KITTY_PASSIVE_HEAL_RATE)
    p_heal.update(
        _skillEffectId=KITTY_PASSIVE_HEAL_EFF,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _effectValue=_f32(p_heal_value),
        _effectValueFactor=_f32(p_heal_factor),
    )

    rows.extend((
        s1_dmg,
        s2_push,
        s2_face,
        s2_dmg,
        s3_dot,
        s3_weak,
        s3_dmg,
        p_enemy,
        p_lava,
        p_heal,
    ))
    return rows


def _mutate_skills(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    by_id = {r.get("_skillId"): r for r in rows}
    for sid in (KITTY_S1_ID, KITTY_S2_ID, KITTY_S3_ID, KITTY_PASSIVE_ID):
        if sid not in by_id:
            raise ValueError(f"Missing Kitty skill {sid} in {path}")

    s1 = by_id[KITTY_S1_ID]
    s1.update(
        _range=5,
        _skillRangeType=0,
        _skillEffectRange=1,
        _skillEffectRangeType=1,
        _turnStart=0,
        _turnEnd=1,
        _effect02=KITTY_S1_DMG_EFF,
    )

    s2 = by_id[KITTY_S2_ID]
    if s2.get("_effect01") != KITTY_S2_STUN_EFF:
        raise ValueError(
            f"Unexpected Skill 2 slot 1 in {path}: {s2.get('_effect01')!r} "
            f"(expected stock Stun {KITTY_S2_STUN_EFF})"
        )
    s2.update(
        _turnStart=0,
        # Deliberate: `_turnEnd = 1` prints "{2} turn(s)" = 2 in the tooltip,
        # so the Stun on DoT targets lasts 2 turns (design decision, not a
        # stock parity slip). Skill 1 keeps the same value for its -2 Move.
        _turnEnd=1,
        **_s2_slots(),
    )
    if s2.get("_tooltip") not in (None, "", "-1"):
        s2["_tooltip"] = KITTY_S2_TOOLTIP

    s3 = by_id[KITTY_S3_ID]
    s3.update(
        _effect01=KITTY_S3_DOT_EFF,
        _effect02=KITTY_S3_WEAKEN_EFF,
        _effect03=KITTY_S3_DMG_EFF,
    )

    passive = by_id[KITTY_PASSIVE_ID]
    passive.update(
        _effect01=KITTY_PASSIVE_HEAL_EFF,
        _effect02=KITTY_PASSIVE_PER_ENEMY_EFF,
        _effect03=KITTY_PASSIVE_LAVA_ATK_EFF,
    )
    if passive.get("_tooltip") not in (None, "", "-1"):
        passive["_tooltip"] = KITTY_PASSIVE_TOOLTIP

    return rows


def prepare_kitty_rebalance_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 24 localized UnityFS datatables for Kitty Rebalance."""
    replacements: dict[str, bytes] = {}
    for path in sorted(archive.namelist()):
        if re.fullmatch(r"files/Resources/datatable/creaturedata[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_creature)
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_effects)
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_skills)

    if len(replacements) != 24:
        raise ValueError(f"Expected 24 Kitty Rebalance assets, prepared {len(replacements)}")
    return replacements


def inspect_kitty_rebalance_assets(archive: zipfile.ZipFile) -> bool:
    """Verify all 24 Kitty Rebalance datatables inside a patched resources zip."""
    import UnityPy

    from core.apk_tooling import _decrypt_datatable

    def _rows(path: str) -> list[dict[str, Any]]:
        clear, _, _ = _decrypt_datatable(archive.read(path))
        return [
            row
            for o in UnityPy.load(clear).objects
            if o.type.name == "MonoBehaviour"
            for row in (o.read_typetree().get("_data") or [])
        ]

    c_count = s_count = e_count = 0
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/creaturedata[a-z]*\.unity3d", path):
            c_count += 1
            kitty_rows = [r for r in _rows(path) if r.get("_creatureId") in KITTY_CREATURE_IDS]
            if len(kitty_rows) < 6 or not all(r.get("_moveType1") == KITTY_MOVE_TYPE_LAVA for r in kitty_rows):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            s_count += 1
            by_id = {r.get("_skillId"): r for r in _rows(path)}
            s1 = by_id.get(KITTY_S1_ID)
            s2 = by_id.get(KITTY_S2_ID)
            s3 = by_id.get(KITTY_S3_ID)
            p = by_id.get(KITTY_PASSIVE_ID)
            if not (s1 and s2 and s3 and p):
                return False
            if (
                s1.get("_range") != 5
                or s1.get("_skillRangeType") != 0
                or s1.get("_skillEffectRange") != 1
                or s1.get("_skillEffectRangeType") != 1
                or s1.get("_effect02") != KITTY_S1_DMG_EFF
                or s2.get("_effect01") != _s2_slots()["_effect01"]
                or s2.get("_effect02") != _s2_slots()["_effect02"]
                or s2.get("_effect03") != _s2_slots()["_effect03"]
                or s2.get("_effect04") != _s2_slots()["_effect04"]
                or s3.get("_effect01") != KITTY_S3_DOT_EFF
                or s3.get("_effect02") != KITTY_S3_WEAKEN_EFF
                or s3.get("_effect03") != KITTY_S3_DMG_EFF
                or p.get("_effect01") != KITTY_PASSIVE_HEAL_EFF
                or p.get("_effect02") != KITTY_PASSIVE_PER_ENEMY_EFF
                or p.get("_effect03") != KITTY_PASSIVE_LAVA_ATK_EFF
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            e_count += 1
            by_id = {r.get("_skillEffectId"): r for r in _rows(path)}
            if not all(eid in by_id for eid in ALL_NEW_REBALANCE_EFFS):
                return False
            if by_id[KITTY_S2_PUSH_EFF].get("_effectValue") != _f32(KITTY_S2_PUSH_TILES):
                return False
            if by_id[KITTY_S2_PUSH_EFF].get("_effectTarget") != 0:
                return False
            if by_id[KITTY_S2_PUSH_EFF].get("_effectChance") != _f32(1.0):
                return False
            if by_id[KITTY_S2_FACE_AWAY_EFF].get("_effectTarget") != 0:
                return False
            for eff_id, curve in (
                (KITTY_PASSIVE_PER_ENEMY_EFF, KITTY_PASSIVE_PER_ENEMY_ATK),
                (KITTY_PASSIVE_HEAL_EFF, KITTY_PASSIVE_HEAL_RATE),
                (KITTY_PASSIVE_LAVA_ATK_EFF, KITTY_PASSIVE_LAVA_ATK),
            ):
                expected_value, expected_factor = _lv_curve(curve)
                if by_id[eff_id].get("_effectValue") != _f32(expected_value):
                    return False
                if by_id[eff_id].get("_effectValueFactor") != _f32(expected_factor):
                    return False
            if by_id[KITTY_PASSIVE_HEAL_EFF].get("_precondition") != PRECOND_UNCONDITIONAL:
                return False
            lava_atk = by_id[KITTY_PASSIVE_LAVA_ATK_EFF]
            if lava_atk.get("_precondition") != PRECOND_ON_TERRAIN:
                return False
            if lava_atk.get("_preconValue") != _f32(float(KITTY_MOVE_TYPE_LAVA)):
                return False

    return c_count == 8 and s_count == 8 and e_count == 8
