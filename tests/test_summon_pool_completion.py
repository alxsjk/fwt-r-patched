"""Unit and reference checks for Feature 03.23: server summon pool completion."""
from __future__ import annotations

import struct
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import (
    ELF_SEGMENTS,
    SUMMON_POOLS,
    SUMMON_TARGETS_50_30_20,
    PatchOptions,
    apply_summon_rates,
)
from core.elf_mapping import canonicalize_segments
from core.patch_inspector import inspect_native_so
from core.set_ticket_completion import _load_rows
from core.summon_pool_completion import (
    CATEGORY_COUNTS,
    DESCRIPTOR_DATA,
    NEW_ROW_COUNT,
    ROTATION_NEW_PAIRS,
    ROTATION_PAIR_DATA,
    ROTATION_WRAPPER_VADDR,
    SUMMON_POOL_SETS,
    apply_summon_pool_completion,
    build_code_fragments,
    build_descriptor_bytes,
    inspect_summon_pool_completion,
    summon_pool_completion_active,
    summon_pool_completion_extra_weights,
)

EXPECTED_4_STAR = (2501, 2504, 2505, 3508, 4503, 5503, 5504)
EXPECTED_5_STAR = (
    1502, 1503, 1505, 1506, 1507, 2106, 2503, 3118, 3501,
    3503, 3801, 4009, 4108, 4502, 4504, 5107, 5502,
)


def _pool_totals(buf: bytes | bytearray) -> dict[str, dict[int, int]]:
    extras = summon_pool_completion_extra_weights(buf)
    totals: dict[str, dict[int, int]] = {}
    for name, start, count, expected in SUMMON_POOLS:
        pool: dict[int, int] = dict.fromkeys(expected, 0)
        for index in range(count):
            weight, category, _rotation = struct.unpack_from("<iii", buf, start + index * 40)
            pool[category] += weight
        if extras is not None:
            for category, entries in extras[name].items():
                pool[category] += sum(weight for _offset, weight in entries)
        totals[name] = pool
    return totals


def test_scope_contains_only_non_hero_sets_and_excludes_all_hero_groups() -> None:
    assert NEW_ROW_COUNT == 24
    assert Counter({3: 7, 4: 17}) == CATEGORY_COUNTS
    assert {
        category: tuple(
            item.group_id for item in SUMMON_POOL_SETS if item.category == category
        )
        for category in (3, 4)
    } == {
        3: EXPECTED_4_STAR,
        4: EXPECTED_5_STAR,
    }
    # Cut content, the Gemstone Shop set 1504 and every hero-exclusive set
    # (precondition 101) stay out.
    for group_id in (1106, 1504, 2107, 3119, 3148, 4801, 2105, 3521, 5141, 5142):
        assert group_id not in {item.group_id for item in SUMMON_POOL_SETS}
    assert len(DESCRIPTOR_DATA) == NEW_ROW_COUNT * 16
    assert build_descriptor_bytes() == DESCRIPTOR_DATA
    assert all(len(item.codes) == 3 for item in SUMMON_POOL_SETS)
    assert ROTATION_NEW_PAIRS == ((5505, 5506), (5507, 5505))
    assert struct.unpack("<4q", ROTATION_PAIR_DATA) == (5505, 5506, 5507, 5505)
    assert {group for pair in ROTATION_NEW_PAIRS for group in pair} == {5505, 5506, 5507}


def test_summon_pool_completion_does_not_require_the_resource_archive() -> None:
    from core.apk_tooling import needs_resource_archive_patch

    assert needs_resource_archive_patch(PatchOptions(summon_pool_completion=True)) is False
    assert needs_resource_archive_patch(PatchOptions()) is False


def test_all_and_cli_flag_enable_pool_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fwt_patcher import build_parser, run_cli

    dummy_in = tmp_path / "in.apk"
    dummy_in.write_bytes(b"PK")
    out_apk = tmp_path / "out.apk"
    called_opts: list[PatchOptions] = []

    class _Stop(RuntimeError):
        pass

    def _fake_repack(**kwargs: Any) -> None:
        called_opts.append(kwargs["options"])
        raise _Stop

    monkeypatch.setattr("fwt_patcher.repack_and_sign_apk", _fake_repack)
    for argv in (
        ["--input", str(dummy_in), "--output", str(out_apk), "--all"],
        ["--input", str(dummy_in), "--output", str(out_apk), "--summon-pool-completion"],
    ):
        args = build_parser().parse_args(argv)
        assert run_cli(args) == 1
    assert len(called_opts) == 2
    assert called_opts[0].summon_pool_completion is True
    assert called_opts[1].summon_pool_completion is True


def test_build_code_fragments_fit_and_are_deterministic() -> None:
    first = build_code_fragments()
    second = build_code_fragments()
    assert first == second
    assert [vaddr for vaddr, _blob in first] == [0xB3C220, 0xB3C2A0, 0xB3C320, ROTATION_WRAPPER_VADDR]
    assert all(len(blob) % 4 == 0 for _vaddr, blob in first)
    assert len(first[0][1]) <= 0x80
    assert len(first[1][1]) <= 0x80
    assert first[2][0] + len(first[2][1]) <= ROTATION_WRAPPER_VADDR
    assert first[3][0] + len(first[3][1]) <= 0xB3C638


def test_extend_pool_machine_code_appends_runtime_rows() -> None:
    unicorn = pytest.importorskip("unicorn")
    from unicorn.arm64_const import (
        UC_ARM64_REG_PC,
        UC_ARM64_REG_SP,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X1,
        UC_ARM64_REG_X2,
        UC_ARM64_REG_X30,
    )

    from core.summon_pool_completion import (
        BONUS_WEIGHTS_OFFSET,
        DATA_CAVE_START,
        EXTEND_VADDR,
    )

    mu = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)

    def map_region(address: int, size: int) -> None:
        base = address & ~0xFFF
        end = (address + size + 0xFFF) & ~0xFFF
        mu.mem_map(base, end - base)

    for address, size in (
        (0xB3C000, 0x2000),
        (0xBE3000, 0x1000),
        (0xB45000, 0x2000),
        (0x100000, 0x10000),
        (0x7000000, 0x10000),
    ):
        map_region(address, size)
    for vaddr, blob in build_code_fragments():
        mu.mem_write(vaddr, blob)
    data = bytearray(NEW_ROW_COUNT * 16 + NEW_ROW_COUNT * 4 * 2)
    data[: len(DESCRIPTOR_DATA)] = DESCRIPTOR_DATA
    for index in range(NEW_ROW_COUNT):
        struct.pack_into("<i", data, BONUS_WEIGHTS_OFFSET + index * 4, 1)
    mu.mem_write(DATA_CAVE_START, bytes(data))

    old_begin = 0x100000
    old_end = old_begin + 80
    mu.mem_write(old_begin, bytes(range(80)))
    mu.mem_write(0xBE30D0, struct.pack("<QQQ", old_begin, old_end, old_end))
    heap = {"next": 0x101000}
    stop = 0x700F000

    def hook(uc: Any, address: int, _size: int, _user: Any) -> None:
        if address == 0xB45F10:  # operator new
            uc.reg_write(UC_ARM64_REG_X0, heap["next"])
            heap["next"] += 0x4000
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
        elif address == 0xB45F30:  # memcpy
            destination = uc.reg_read(UC_ARM64_REG_X0)
            source = uc.reg_read(UC_ARM64_REG_X1)
            count = uc.reg_read(UC_ARM64_REG_X2)
            uc.mem_write(destination, bytes(uc.mem_read(source, count)))
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
        elif address == 0xB45EE0:  # operator delete
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
        elif address == stop:
            uc.emu_stop()

    mu.hook_add(unicorn.UC_HOOK_CODE, hook, begin=0xB45000, end=0xB46000)
    mu.hook_add(unicorn.UC_HOOK_CODE, hook, begin=stop, end=stop)
    mu.reg_write(UC_ARM64_REG_X0, 0xBE30D0)
    mu.reg_write(UC_ARM64_REG_X1, DATA_CAVE_START + BONUS_WEIGHTS_OFFSET)
    mu.reg_write(UC_ARM64_REG_X2, NEW_ROW_COUNT)
    mu.reg_write(UC_ARM64_REG_SP, stop)
    mu.reg_write(UC_ARM64_REG_X30, stop)
    mu.emu_start(EXTEND_VADDR, stop)

    begin, end, capacity = struct.unpack("<QQQ", mu.mem_read(0xBE30D0, 24))
    assert end - begin == (2 + NEW_ROW_COUNT) * 40
    assert end == capacity
    assert bytes(mu.mem_read(begin, 80)) == bytes(range(80))
    row = bytes(mu.mem_read(begin + 80, 40))
    weight, category, rotation, flag = struct.unpack_from("<iiii", row, 0)
    assert (weight, category, rotation, flag) == (1, 3, -1, 0)
    assert struct.unpack_from("<QQQ", row, 16) == SUMMON_POOL_SETS[0].code_vaddrs
    last_row = bytes(mu.mem_read(begin + 80 + (NEW_ROW_COUNT - 1) * 40, 40))
    assert struct.unpack_from("<QQQ", last_row, 16) == SUMMON_POOL_SETS[-1].code_vaddrs


@pytest.mark.integration
def test_apply_appends_rows_and_preserves_category_totals(reference_buffers) -> None:
    source, _dex = reference_buffers
    buf, _ = canonicalize_segments(source, ELF_SEGMENTS)
    stock_totals = _pool_totals(buf)
    assert summon_pool_completion_active(buf) is False
    assert apply_summon_pool_completion(buf) == 3
    assert apply_summon_pool_completion(buf) == 0
    extras = summon_pool_completion_extra_weights(buf)
    assert extras is not None
    assert sum(len(entries) for group in extras.values() for entries in group.values()) == 48
    assert _pool_totals(buf) == stock_totals
    active, details = inspect_summon_pool_completion(buf)
    assert active, details
    reports = inspect_native_so(bytes(buf))
    assert reports["summon_pool_completion"].active
    assert not reports["summon_rates"].active
    assert not reports["summon_rates_50_30_20"].active


@pytest.mark.integration
def test_pool_completion_composes_with_50_30_20_and_is_idempotent(reference_buffers) -> None:
    source, _dex = reference_buffers
    buf, _ = canonicalize_segments(source, ELF_SEGMENTS)
    assert apply_summon_rates(buf, SUMMON_TARGETS_50_30_20) == 228
    assert apply_summon_pool_completion(buf) == 3
    totals = _pool_totals(buf)
    for pool_name, *_pool_layout in SUMMON_POOLS:
        assert totals[pool_name].get(1, 0) == 0
        assert totals[pool_name].get(2, 0) == 0
        assert totals[pool_name][3] == 500_000
        assert totals[pool_name][4] == 300_000
        assert totals[pool_name][5] == 200_000
        assert totals[pool_name][3] + totals[pool_name][4] + totals[pool_name][5] == 1_000_000
    reports = inspect_native_so(bytes(buf))
    assert reports["summon_rates_50_30_20"].active
    assert reports["summon_pool_completion"].active

    # A second full pass must be a no-op and keep the combined totals exact.
    assert apply_summon_rates(buf, SUMMON_TARGETS_50_30_20) == 0
    assert apply_summon_pool_completion(buf) == 0
    assert _pool_totals(buf) == totals


@pytest.mark.integration
def test_appended_sets_are_non_hero_icon_bearing_sets(reference_apk: Path) -> None:
    with (
        zipfile.ZipFile(reference_apk) as apk,
        zipfile.ZipFile(apk.open("assets/fwt_resources_v1.zip")) as archive,
    ):
        names = set(archive.namelist())
        set_rows = _load_rows(
            archive.read("files/Resources/datatable/setitemtableenglish.unity3d")
        )
        equip_rows = _load_rows(
            archive.read("files/Resources/datatable/equiptableenglish.unity3d")
        )
    preconditions = {row["_setgroupid"]: row["_setPreconditionid"] for row in set_rows}
    by_group: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in equip_rows:
        group_id = row.get("_setgroupid", -1)
        if isinstance(group_id, int) and group_id >= 0:
            by_group[group_id].append(row)
    for item in SUMMON_POOL_SETS:
        assert preconditions[item.group_id] != 101
        rows = by_group[item.group_id]
        assert len(rows) == 15
        assert {row["_secretegrade"] for row in rows} == {item.category - 2}
        for row in rows:
            icon = (
                "files/Resources/illust/item/"
                f"{str(row['_itemImage']).lower()}.unity3d"
            )
            assert icon in names, f"set {item.group_id} lacks icon {icon}"
    for group_id in {group for pair in ROTATION_NEW_PAIRS for group in pair}:
        assert preconditions[group_id] != 101
        rows = by_group[group_id]
        assert len(rows) == 15
        assert {row["_secretegrade"] for row in rows} == {3}
        for row in rows:
            icon = (
                "files/Resources/illust/item/"
                f"{str(row['_itemImage']).lower()}.unity3d"
            )
            assert icon in names, f"set {group_id} lacks icon {icon}"


@pytest.mark.integration
def test_rotation_wrapper_extends_the_stock_pairs(reference_buffers) -> None:
    unicorn = pytest.importorskip("unicorn")
    from unicorn.arm64_const import (
        UC_ARM64_REG_PC,
        UC_ARM64_REG_SP,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X1,
        UC_ARM64_REG_X2,
        UC_ARM64_REG_X8,
        UC_ARM64_REG_X30,
    )

    from core.summon_pool_completion import ROTATION_FUNCTION

    source, _dex = reference_buffers
    mu = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)

    def map_region(address: int, size: int) -> None:
        base = address & ~0xFFF
        end = (address + size + 0xFFF) & ~0xFFF
        mu.mem_map(base, end - base)

    for address, size in (
        (0xB3C000, 0x2000),
        (0xA7E000, 0x6000),
        (0xB45000, 0x2000),
        (0x16F000, 0x12000),
        (0xBE3000, 0x2000),
        (0x100000, 0x10000),
        (0x7000000, 0x10000),
    ):
        map_region(address, size)
    for vaddr, blob in build_code_fragments():
        mu.mem_write(vaddr, blob)
    function_offset = ROTATION_FUNCTION - 0x4000
    mu.mem_write(ROTATION_FUNCTION, source[function_offset:function_offset + 636])
    mu.mem_write(0x16F000, source[0x16F000:0x180000])
    heap = {"next": 0x101000}
    stop = 0x700F000

    def hook(uc: Any, address: int, _size: int, _user: Any) -> None:
        if address == 0xB45F10:
            uc.reg_write(UC_ARM64_REG_X0, heap["next"])
            heap["next"] += 0x1000
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
        elif address == 0xB45F30:
            destination = uc.reg_read(UC_ARM64_REG_X0)
            source_ptr = uc.reg_read(UC_ARM64_REG_X1)
            count = uc.reg_read(UC_ARM64_REG_X2)
            uc.mem_write(destination, bytes(uc.mem_read(source_ptr, count)))
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
        elif address == 0xB45EE0:
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
        elif address == stop:
            uc.emu_stop()

    mu.hook_add(unicorn.UC_HOOK_CODE, hook, begin=0xB45000, end=0xB46000)
    mu.hook_add(unicorn.UC_HOOK_CODE, hook, begin=stop, end=stop)
    mu.reg_write(UC_ARM64_REG_X8, 0xBE30D0)
    mu.reg_write(UC_ARM64_REG_SP, stop)
    mu.reg_write(UC_ARM64_REG_X30, stop)
    mu.emu_start(ROTATION_WRAPPER_VADDR, stop)

    begin, end, capacity = struct.unpack("<QQQ", mu.mem_read(0xBE30D0, 24))
    assert end == capacity
    assert (end - begin) // 16 == 60
    pairs = [
        struct.unpack("<qq", mu.mem_read(begin + index * 16, 16))
        for index in range((end - begin) // 16)
    ]
    assert pairs[0] == (1003, 1004)
    assert pairs[57] == (5558, 5559)
    assert pairs[58:] == list(ROTATION_NEW_PAIRS)
