"""UnityFS asset-bundle surgery for Alex & Sione simplified Awake animation clips.

Injects donor ``AnimationClip`` assets (``Dominic_Skill3`` -> ``Paladin_Skill3`` for
Alex and ``Dojin_Skill3`` -> ``Scione_Skill3`` for Sione) into the character bundles
inside ``assets/fwt_resources_v1.zip``, appends their PPtr references to every hero
prefab's ``Animation.m_Animations`` array, populates index ``16`` of
``MonoBehaviour._animationNames``, and registers the new ``.anim`` entry in
``AssetBundle.m_Container``.

All other clips, meshes, materials, and empty attachment ``Animation`` components
stay untouched. No native ``.so`` code cave or DEX hook is used.
"""

from __future__ import annotations

import copy
import zipfile
from dataclasses import dataclass
from typing import Any, cast

AWAKE_SKILL_SLOT_INDEX = 16
CHARACTER_BUNDLE_PREFIX = "files/Resources/character/player/"


@dataclass(frozen=True)
class AwakeClipLayout:
    """Descriptor mapping a target hero bundle to its donor Awake animation clip."""

    target_bundle: str
    target_clip_name: str
    donor_hero: str
    donor_clip: str
    slot_index: int = AWAKE_SKILL_SLOT_INDEX

    @property
    def bundle_path(self) -> str:
        return f"{CHARACTER_BUNDLE_PREFIX}{self.target_bundle}.unity3d"

    @property
    def donor_bundle_path(self) -> str:
        return f"{CHARACTER_BUNDLE_PREFIX}{self.donor_hero}.unity3d"

    @property
    def container_asset_path(self) -> str:
        return (
            f"assets/resources/character/player/resources/"
            f"{self.target_bundle}/{self.target_clip_name.lower()}.anim"
        )


# Both donors match body curves AND the target hero's exact weapon bone name
# (Weapon_01 on Dominic -> Paladin; Weapon_R on Dojin -> Scione).
AWAKE_CLIP_LAYOUTS: dict[str, AwakeClipLayout] = {
    "alex": AwakeClipLayout(
        target_bundle="paladin",
        target_clip_name="Paladin_Skill3",
        donor_hero="dominic",
        donor_clip="Dominic_Skill3",
    ),
    "sione": AwakeClipLayout(
        target_bundle="scione",
        target_clip_name="Scione_Skill3",
        donor_hero="dojin",
        donor_clip="Dojin_Skill3",
    ),
    # Kitty clones her own Skill 3 clip (`AndroidGirl_Skill2`) into a new
    # `AndroidGirl_Skill3` clip at `_animationNames[16]` so Awakening plays the
    # standard simplified cut-in intro + her native Skill 3 rig/VFX cleanly.
    "kitty": AwakeClipLayout(
        target_bundle="androidgirl",
        target_clip_name="AndroidGirl_Skill3",
        donor_hero="androidgirl",
        donor_clip="AndroidGirl_Skill2",
    ),
}


def _primary_serialized_file(env: Any) -> Any:
    """Return the first ``SerializedFile`` containing objects inside a UnityPy ``Environment``."""
    files_map = getattr(env.file, "files", None)
    if isinstance(files_map, dict):
        for candidate in files_map.values():
            if hasattr(candidate, "objects"):
                return candidate
    if hasattr(env.file, "objects"):
        return env.file
    raise ValueError("Loaded Unity bundle contains no SerializedFile with objects")


def _extract_clip(bundle_bytes: bytes, clip_name: str) -> dict[str, Any]:
    """Extract and deep-copy the unique ``AnimationClip`` typetree named ``clip_name``."""
    import UnityPy

    env = UnityPy.load(bundle_bytes)
    sf = _primary_serialized_file(env)
    matches = [
        obj.read_typetree()
        for obj in sf.objects.values()
        if obj.type.name == "AnimationClip" and obj.read_typetree().get("m_Name") == clip_name
    ]
    if not matches:
        raise ValueError(f"Donor AnimationClip {clip_name!r} not found in bundle")
    if len(matches) != 1:
        raise ValueError(f"Expected 1 donor clip {clip_name!r}, found {len(matches)}")
    return cast(dict[str, Any], copy.deepcopy(matches[0]))


def _inspect_bundle_bytes(bundle_bytes: bytes, layout: AwakeClipLayout) -> tuple[bool, str]:
    """Verify clip, hero prefab ``Animation`` PPtr, ``_animationNames[slot]``, and container entry."""
    import UnityPy

    env = UnityPy.load(bundle_bytes)
    sf = _primary_serialized_file(env)

    clip_objs = [
        obj
        for obj in sf.objects.values()
        if obj.type.name == "AnimationClip"
        and obj.read_typetree().get("m_Name") == layout.target_clip_name
    ]
    if len(clip_objs) != 1:
        return (
            False,
            f"Expected 1 {layout.target_clip_name} clip in {layout.target_bundle}.unity3d, "
            f"found {len(clip_objs)}",
        )
    clip_pid = int(clip_objs[0].path_id)

    hero_go_ids: set[int] = set()
    for obj in sf.objects.values():
        if obj.type.name != "MonoBehaviour":
            continue
        tree = obj.read_typetree()
        if "_animationNames" not in tree:
            continue
        go_id = int(tree.get("m_GameObject", {}).get("m_PathID", 0))
        hero_go_ids.add(go_id)
        names = list(tree.get("_animationNames") or ())
        if len(names) <= layout.slot_index or names[layout.slot_index] != layout.target_clip_name:
            return (
                False,
                f"MonoBehaviour {obj.path_id} in {layout.target_bundle}.unity3d lacks "
                f"_animationNames[{layout.slot_index}] == {layout.target_clip_name!r}",
            )

    if not hero_go_ids:
        return False, f"No _animationNames MonoBehaviour found in {layout.target_bundle}.unity3d"

    matched_anims = 0
    for obj in sf.objects.values():
        if obj.type.name != "Animation":
            continue
        tree = obj.read_typetree()
        go_id = int(tree.get("m_GameObject", {}).get("m_PathID", 0))
        if go_id not in hero_go_ids:
            continue
        matched_anims += 1
        pids = {int(entry.get("m_PathID", 0)) for entry in (tree.get("m_Animations") or ())}
        if clip_pid not in pids:
            return (
                False,
                f"Animation {obj.path_id} in {layout.target_bundle}.unity3d missing PPtr {clip_pid}",
            )

    if matched_anims != len(hero_go_ids):
        return (
            False,
            f"Matched {matched_anims}/{len(hero_go_ids)} hero Animation components in "
            f"{layout.target_bundle}.unity3d",
        )

    ab_objs = [obj for obj in sf.objects.values() if obj.type.name == "AssetBundle"]
    if ab_objs:
        ab_tree = ab_objs[0].read_typetree()
        container = ab_tree.get("m_Container") or []
        has_container_entry = any(
            entry_path == layout.container_asset_path
            and int(info.get("asset", {}).get("m_PathID", 0)) == clip_pid
            for entry_path, info in container
        )
        if not has_container_entry:
            return (
                False,
                f"AssetBundle.m_Container in {layout.target_bundle}.unity3d missing "
                f"{layout.container_asset_path!r}",
            )

    return True, f"{layout.target_clip_name} active across {len(hero_go_ids)} hero prefabs"


def inject_awake_clip(
    target_bundle_bytes: bytes,
    donor_bundle_bytes: bytes,
    layout: AwakeClipLayout,
) -> tuple[bytes, bool]:
    """Inject ``layout.donor_clip`` into ``target_bundle_bytes`` as ``layout.target_clip_name``.

    Returns ``(bundle_bytes, changed)``. Already-patched bundles return cleanly with
    ``changed=False``.
    """
    import UnityPy
    from UnityPy.files.ObjectReader import ObjectReader
    from UnityPy.helpers.TypeTreeHelper import write_typetree
    from UnityPy.streams import EndianBinaryWriter

    already_ok, _ = _inspect_bundle_bytes(target_bundle_bytes, layout)
    if already_ok:
        return target_bundle_bytes, False

    clip_tree = _extract_clip(donor_bundle_bytes, layout.donor_clip)
    clip_tree["m_Name"] = layout.target_clip_name

    env = UnityPy.load(target_bundle_bytes)
    sf = _primary_serialized_file(env)

    existing_clips = [
        obj
        for obj in sf.objects.values()
        if obj.type.name == "AnimationClip"
        and obj.read_typetree().get("m_Name") == layout.target_clip_name
    ]
    if len(existing_clips) > 1:
        raise ValueError(
            f"Expected at most 1 {layout.target_clip_name} clip in {layout.target_bundle}.unity3d, "
            f"found {len(existing_clips)}"
        )

    if existing_clips:
        clip_obj = existing_clips[0]
        clip_pid = int(clip_obj.path_id)
        clip_obj.save_typetree(clip_tree)
    else:
        anim_templates = [obj for obj in sf.objects.values() if obj.type.name == "AnimationClip"]
        if not anim_templates:
            raise ValueError(f"Target bundle {layout.target_bundle}.unity3d contains no AnimationClip")
        template = anim_templates[0]
        if template.serialized_type is None or template.serialized_type.nodes is None:
            raise ValueError(
                f"Target bundle {layout.target_bundle}.unity3d lacks AnimationClip TypeTree nodes"
            )
        clip_pid = max(int(pid) for pid in sf.objects) + 1
        while clip_pid in sf.objects:
            clip_pid += 1
        writer = EndianBinaryWriter(endian=template.reader.endian)
        write_typetree(clip_tree, template.serialized_type.nodes, writer)
        raw_clip = writer.bytes
        sf.objects[clip_pid] = ObjectReader(
            assets_file=sf,
            reader=template.reader,
            path_id=clip_pid,
            type_id=template.type_id,
            serialized_type=template.serialized_type,
            class_id=template.class_id,
            type=template.type,
            byte_start=0,
            byte_size=len(raw_clip),
            is_destroyed=template.is_destroyed,
            is_stripped=template.is_stripped,
            data=raw_clip,
        )
        sf.mark_changed()

    hero_go_ids: set[int] = set()
    for obj in list(sf.objects.values()):
        if obj.type.name != "MonoBehaviour":
            continue
        tree = obj.read_typetree()
        if "_animationNames" not in tree:
            continue
        hero_go_ids.add(int(tree.get("m_GameObject", {}).get("m_PathID", 0)))
        names = list(tree.get("_animationNames") or ())
        while len(names) <= layout.slot_index:
            names.append("")
        if names[layout.slot_index] != layout.target_clip_name:
            names[layout.slot_index] = layout.target_clip_name
            tree["_animationNames"] = names
            obj.save_typetree(tree)

    if not hero_go_ids:
        raise ValueError(f"No _animationNames MonoBehaviour found in {layout.target_bundle}.unity3d")

    matched_anims = 0
    for obj in list(sf.objects.values()):
        if obj.type.name != "Animation":
            continue
        tree = obj.read_typetree()
        go_id = int(tree.get("m_GameObject", {}).get("m_PathID", 0))
        if go_id not in hero_go_ids:
            continue
        matched_anims += 1
        anims = list(tree.get("m_Animations") or ())
        if not any(int(entry.get("m_PathID", 0)) == clip_pid for entry in anims):
            anims.append({"m_FileID": 0, "m_PathID": clip_pid})
            tree["m_Animations"] = anims
            obj.save_typetree(tree)

    if matched_anims != len(hero_go_ids):
        raise ValueError(
            f"Expected {len(hero_go_ids)} hero Animation components in "
            f"{layout.target_bundle}.unity3d, matched {matched_anims}"
        )

    for obj in list(sf.objects.values()):
        if obj.type.name != "AssetBundle":
            continue
        ab_tree = obj.read_typetree()
        container = list(ab_tree.get("m_Container") or ())
        updated = False
        already_mapped = False
        new_container: list[Any] = []
        for entry_path, info in container:
            if entry_path == layout.container_asset_path:
                already_mapped = True
                if int(info.get("asset", {}).get("m_PathID", 0)) != clip_pid:
                    info = copy.deepcopy(info)
                    info["asset"] = {"m_FileID": 0, "m_PathID": clip_pid}
                    updated = True
            new_container.append((entry_path, info))
        if not already_mapped:
            new_container.append(
                (
                    layout.container_asset_path,
                    {"preloadIndex": 0, "preloadSize": 0, "asset": {"m_FileID": 0, "m_PathID": clip_pid}},
                )
            )
            updated = True
        if updated:
            ab_tree["m_Container"] = new_container
            obj.save_typetree(ab_tree)

    saved = bytes(getattr(env.file, "save")(packer="original"))  # noqa: B009
    round_ok, reason = _inspect_bundle_bytes(saved, layout)
    if not round_ok:
        raise ValueError(f"Round-trip verification failed for {layout.bundle_path}: {reason}")
    return saved, True


def prepare_awake_animation_assets(
    archive: zipfile.ZipFile,
    *,
    alex_awakening: bool,
    sione_awakening: bool,
    kitty_awakening: bool = False,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Inject simplified Awake clips for enabled awakenings (Alex, Sione, Kitty)."""
    replacements: dict[str, bytes] = {}
    selected: list[str] = []
    if alex_awakening:
        selected.append("alex")
    if sione_awakening:
        selected.append("sione")
    if kitty_awakening:
        selected.append("kitty")
    if not selected:
        return replacements

    cache = existing_replacements or {}
    for hero_key in selected:
        layout = AWAKE_CLIP_LAYOUTS[hero_key]
        target_bytes = cache.get(layout.bundle_path) or archive.read(layout.bundle_path)
        already_ok, _ = _inspect_bundle_bytes(target_bytes, layout)
        if already_ok:
            continue
        donor_bytes = cache.get(layout.donor_bundle_path) or archive.read(layout.donor_bundle_path)
        updated_bytes, changed = inject_awake_clip(target_bytes, donor_bytes, layout)
        if changed:
            replacements[layout.bundle_path] = updated_bytes
    return replacements


def inspect_awake_animation_assets(
    archive: zipfile.ZipFile,
    *,
    check_alex: bool = True,
    check_sione: bool = True,
    check_kitty: bool = False,
) -> tuple[bool, str]:
    """Inspect whether enabled hero bundles contain their injected ``_Skill3`` Awake clip."""
    try:
        import UnityPy  # noqa: F401
    except ImportError:
        return False, "Optional dependencies (UnityPy) not available"

    targets: list[tuple[str, AwakeClipLayout]] = []
    if check_alex:
        targets.append(("Alex", AWAKE_CLIP_LAYOUTS["alex"]))
    if check_sione:
        targets.append(("Sione", AWAKE_CLIP_LAYOUTS["sione"]))
    if check_kitty:
        targets.append(("Kitty", AWAKE_CLIP_LAYOUTS["kitty"]))
    if not targets:
        targets = [("Alex", AWAKE_CLIP_LAYOUTS["alex"]), ("Sione", AWAKE_CLIP_LAYOUTS["sione"])]

    names = set(archive.namelist())
    ok_labels: list[str] = []
    missing_reasons: list[str] = []
    for label, layout in targets:
        if layout.bundle_path not in names:
            missing_reasons.append(f"{label}: missing {layout.bundle_path}")
            continue
        ok, detail = _inspect_bundle_bytes(archive.read(layout.bundle_path), layout)
        if ok:
            ok_labels.append(f"{label} ({layout.target_clip_name} <- {layout.donor_clip})")
        else:
            missing_reasons.append(f"{label}: {detail}")

    if missing_reasons:
        return False, "; ".join(missing_reasons)
    return True, "; ".join(ok_labels)


# ---------------------------------------------------------------------------
# Native client runtime hooks (Manual Skill3 slot 16 + Auto-Battle AttackState)
# ---------------------------------------------------------------------------

AWAKE_AUTO_CAVE_VADDR = 0xB29800
AWAKE_AUTO_CAVE_END = 0xB29980
AWAKE_AUTO_CAVE_SIZE = AWAKE_AUTO_CAVE_END - AWAKE_AUTO_CAVE_VADDR  # 384 B in free parseEncoding

RVA_AUTO_AWAKE_HOOK = 0x1A3901C
RVA_AUTO_AWAKE_CONT = 0x1A3902C
RVA_AUTO_AWAKE_ATTACK = 0x1A390F8
RVA_AUTO_AWAKE_NULL = 0x1A3927C
AUTO_AWAKE_EXPECTED_WORDS: tuple[int, int, int, int] = (
    0xAA1F03E1,  # mov x1, xzr
    0x9404D950,  # bl Skill::IsAwakeningSkill
    0xF9400E96,  # ldr x22, [x20, #0x18]
    0xB40012B6,  # cbz x22, #0x1a3927c
)


def _asm(source: str, address: int) -> bytes:
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    code, count = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(source, addr=address)
    if not count or code is None:
        raise ValueError(f"Keystone failed to assemble at {address:#x}")
    return bytes(code)


def build_awake_auto_cave(
    *,
    alex_awakening: bool,
    sione_awakening: bool,
    kitty_awakening: bool = False,
) -> bytes:
    """Assemble the wrapper + Auto-Battle ``ExcuteAttackStateWithAwakeningSkill`` cave."""
    from core.alex_awakening_client import (
        CLIENT_CAVE_START,
        PATCH_IL2CPP_HELPER,
        RVA_SKILL_IS_AWAKENING_SKILL,
        _add_rva,
        _load_il2cpp_base,
        _mov32,
    )
    from core.kitty_awakening_native import (
        KITTY_AWAKE_SKILL_ID,
        KITTY_CLIENT_CAVE,
    )
    from core.sione_awakening_native import (
        ALEX_AWAKE_SKILL_ID,
        SIONE_AWAKE_SKILL_ID,
        SIONE_CLIENT_CAVE,
    )

    if not (alex_awakening or sione_awakening or kitty_awakening):
        raise ValueError("build_awake_auto_cave requires alex_awakening, sione_awakening, and/or kitty_awakening")

    if kitty_awakening:
        prev_target = KITTY_CLIENT_CAVE
    elif sione_awakening:
        prev_target = SIONE_CLIENT_CAVE
    else:
        prev_target = CLIENT_CAVE_START
    target_ids: list[int] = []
    if kitty_awakening:
        target_ids.append(KITTY_AWAKE_SKILL_ID)
    if sione_awakening:
        target_ids.append(SIONE_AWAKE_SKILL_ID)
    if alex_awakening:
        target_ids.append(ALEX_AWAKE_SKILL_ID)

    check_lines = [
        "cbz x0, haaa_orig",
        "ldr x8, [x0, #0x18]",
        "cbz x8, haaa_orig",
        "ldr w17, [x8, #0x10]",
    ]
    for skill_id in target_ids:
        check_lines.extend([
            _mov32("w16", skill_id),
            "cmp w17, w16",
            "b.eq haaa_match",
        ])
    check_lines.append("b haaa_orig")

    exp_words = "\n".join(f"    .word {word:#010x}" for word in AUTO_AWAKE_EXPECTED_WORDS)
    name_bytes = ", ".join(str(b) for b in b"awake_auto_attack\0")
    tramp_lo = 0x58000050 & 0xFFFF
    tramp_hi = (0x58000050 >> 16) & 0xFFFF
    br_lo = 0xD61F0200 & 0xFFFF
    br_hi = (0xD61F0200 >> 16) & 0xFFFF

    source = f"""
    wrapper_entry:
        stp x29, x30, [sp, #-0x10]!
        mov x29, sp
        bl {prev_target:#x}
        sub sp, sp, #0x40
        stp x19, x20, [sp, #0x20]
        {_load_il2cpp_base('x19')}
        cbz x19, wrap_done
        movz w9, #{tramp_lo:#x}
        movk w9, #{tramp_hi:#x}, lsl #16
        str w9, [sp]
        movz w9, #{br_lo:#x}
        movk w9, #{br_hi:#x}, lsl #16
        str w9, [sp, #4]
        adr x9, hook_auto_awake_attack
        str x9, [sp, #8]
        {_mov32('w1', RVA_AUTO_AWAKE_HOOK)}
        adr x2, exp_auto
        mov x0, x19
        mov x3, sp
        mov w4, #4
        adr x5, hook_name_auto
        bl {PATCH_IL2CPP_HELPER:#x}
    wrap_done:
        ldp x19, x20, [sp, #0x20]
        add sp, sp, #0x40
        ldp x29, x30, [sp], #0x10
        ret

    hook_auto_awake_attack:
        {chr(10).join(check_lines)}
    haaa_match:
        ldr x22, [x20, #0x18]
        cbz x22, haaa_null
        b haaa_awake
    haaa_orig:
        mov x1, xzr
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_SKILL_IS_AWAKENING_SKILL)}
        blr x16
        ldr x22, [x20, #0x18]
        cbz x22, haaa_null
        tbz w0, #0, haaa_attack
    haaa_awake:
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_AUTO_AWAKE_CONT)}
        br x16
    haaa_attack:
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_AUTO_AWAKE_ATTACK)}
        br x16
    haaa_null:
        {_load_il2cpp_base('x16')}
        {_add_rva('x16', 'x16', RVA_AUTO_AWAKE_NULL)}
        br x16

    .p2align 2
    exp_auto:
    {exp_words}
    hook_name_auto:
        .byte {name_bytes}
    """
    cave = _asm(source, AWAKE_AUTO_CAVE_VADDR)
    if len(cave) > AWAKE_AUTO_CAVE_SIZE:
        raise ValueError(
            f"Awake auto cave size {len(cave)} exceeds limit {AWAKE_AUTO_CAVE_SIZE}"
        )
    return cave


def apply_awake_animation_so(
    reference: bytes,
    patched: bytes,
    *,
    alex_awakening: bool,
    sione_awakening: bool,
    kitty_awakening: bool = False,
) -> bytes:
    """Chain Auto-Battle ``AttackState`` redirection into ``AWAKE_AUTO_CAVE_VADDR``."""
    from core.alex_awakening_client import CLIENT_CAVE_START, RELEASE_LATE_HOOK_SITE
    from core.elf_mapping import read_load_segments, translate_vaddr
    from core.kitty_awakening_native import KITTY_CLIENT_CAVE
    from core.sione_awakening_native import SIONE_CLIENT_CAVE

    if not (alex_awakening or sione_awakening or kitty_awakening):
        raise ValueError("apply_awake_animation_so requires alex_awakening, sione_awakening, and/or kitty_awakening")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    ref_loads = read_load_segments(reference)
    loads = read_load_segments(patched)
    cave_bytes = build_awake_auto_cave(
        alex_awakening=alex_awakening,
        sione_awakening=sione_awakening,
        kitty_awakening=kitty_awakening,
    )
    cave_off = translate_vaddr(loads, AWAKE_AUTO_CAVE_VADDR, AWAKE_AUTO_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, AWAKE_AUTO_CAVE_VADDR, AWAKE_AUTO_CAVE_SIZE)
    if patched[cave_off:cave_off + AWAKE_AUTO_CAVE_SIZE] != reference[ref_cave_off:ref_cave_off + AWAKE_AUTO_CAVE_SIZE]:
        raise ValueError(f"Awake animation auto cave overlaps an existing patch at {AWAKE_AUTO_CAVE_VADDR:#x}")

    if kitty_awakening:
        prev_target = KITTY_CLIENT_CAVE
    elif sione_awakening:
        prev_target = SIONE_CLIENT_CAVE
    else:
        prev_target = CLIENT_CAVE_START
    expected_prev_bl = _asm(f"bl {prev_target:#x}", RELEASE_LATE_HOOK_SITE)
    late_off = translate_vaddr(loads, RELEASE_LATE_HOOK_SITE, 4)
    if patched[late_off:late_off + 4] != expected_prev_bl:
        raise ValueError(
            f"Unexpected late client hook at {RELEASE_LATE_HOOK_SITE:#x} before Awake animation wrapper: "
            f"{patched[late_off:late_off + 4].hex()}"
        )

    out = bytearray(patched)
    out[cave_off:cave_off + len(cave_bytes)] = cave_bytes
    out[late_off:late_off + 4] = _asm(f"bl {AWAKE_AUTO_CAVE_VADDR:#x}", RELEASE_LATE_HOOK_SITE)
    return bytes(out)


def inspect_awake_animation_so(data: bytes | bytearray) -> tuple[bool, str]:
    """Verify native ``Skill3`` (slot 16) + Auto-Battle ``AttackState`` hooks in ``libfwt_local_server.so``."""
    from core.alex_awakening_client import (
        CLIENT_CAVE_START,
        RELEASE_LATE_HOOK_SITE,
        assemble_client_cave,
    )
    from core.elf_mapping import read_load_segments, translate_vaddr
    from core.sione_awakening_native import SIONE_CLIENT_CAVE, _make_client_anim_cave

    raw = bytes(data)
    loads = read_load_segments(raw)
    late_off = translate_vaddr(loads, RELEASE_LATE_HOOK_SITE, 4)
    if raw[late_off:late_off + 4] != _asm(f"bl {AWAKE_AUTO_CAVE_VADDR:#x}", RELEASE_LATE_HOOK_SITE):
        return False, "Awake animation Auto-Battle wrapper not installed"

    matched_combo: tuple[bool, bool, bool] | None = None
    for alex_on, sione_on, kitty_on in (
        (True, True, True),
        (True, True, False),
        (True, False, True),
        (False, True, True),
        (True, False, False),
        (False, True, False),
        (False, False, True),
    ):
        expected_auto = build_awake_auto_cave(
            alex_awakening=alex_on,
            sione_awakening=sione_on,
            kitty_awakening=kitty_on,
        )
        cave_off = translate_vaddr(loads, AWAKE_AUTO_CAVE_VADDR, len(expected_auto))
        if raw[cave_off:cave_off + len(expected_auto)] == expected_auto:
            matched_combo = (alex_on, sione_on, kitty_on)
            break
    if matched_combo is None:
        return False, "Awake animation Auto-Battle cave mismatch"

    alex_on, sione_on, kitty_on = matched_combo
    if alex_on:
        _, expected_alex = assemble_client_cave(diagnostics=False, use_skill3_anim=True)
        alex_off = translate_vaddr(loads, CLIENT_CAVE_START, len(expected_alex))
        if raw[alex_off:alex_off + len(expected_alex)] != expected_alex:
            return False, "Alex client hook still selects Skill2 instead of Skill3 (0x10)"
    if sione_on:
        expected_sione = _make_client_anim_cave(chain_alex=alex_on, use_skill3_anim=True)
        sione_off = translate_vaddr(loads, SIONE_CLIENT_CAVE, len(expected_sione))
        if raw[sione_off:sione_off + len(expected_sione)] != expected_sione:
            return False, "Sione client hook still selects Skill2 instead of Skill3 (0x10)"
    if kitty_on:
        from core.kitty_awakening_native import (
            KITTY_CLIENT_CAVE,
        )
        from core.kitty_awakening_native import (
            _make_client_anim_cave as _make_kitty_client_anim_cave,
        )

        upstream_kitty = "sione" if sione_on else ("alex" if alex_on else "stock")
        expected_kitty = _make_kitty_client_anim_cave(
            upstream=upstream_kitty,
            has_alex=alex_on,
            has_sione=sione_on,
            use_skill3_anim=True,
        )
        kitty_off = translate_vaddr(loads, KITTY_CLIENT_CAVE, len(expected_kitty))
        if raw[kitty_off:kitty_off + len(expected_kitty)] != expected_kitty:
            return False, "Kitty client hook still selects Skill2 instead of Skill3 (0x10)"

    targets = "+".join(
        label
        for label, flag in (("Alex", alex_on), ("Sione", sione_on), ("Kitty", kitty_on))
        if flag
    )
    return True, f"slot-16 Skill3 + Auto-Battle AttackState verified ({targets})"
