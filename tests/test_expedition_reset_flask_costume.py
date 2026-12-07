"""Unit and Unicorn emulation tests for Features 02.14, 06.11, 08.11, and 08.12."""

from __future__ import annotations

import struct

import pytest
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X9,
    UC_ARM64_REG_X29,
    UC_ARM64_REG_X30,
)

from core.costume_shop_discount import (
    apply_costume_shop_discount,
    inspect_costume_shop_discount,
)
from core.daily_reset_battle_fix import (
    DAILY_RESET_CAVE_SIZE,
    DAILY_RESET_CAVE_VADDR,
    DAILY_RESET_FIX_SITES,
    DAILY_RESET_SCRATCH_VADDR,
    GR_ACTIVE_PENDING_FN,
    GR_IS_SCORED_ENTRY,
    GR_IS_SCORED_RESUME,
    GR_PERIOD_CHECK_ENTRY,
    GR_PERIOD_MATCH_OK,
    GR_PERIOD_REJECT,
    GR_RESULT_CALL_ENTRY,
    STR_NEQ_FN,
    apply_daily_reset_battle_fix,
    build_daily_reset_cave,
    inspect_daily_reset_battle_fix,
)
from core.energy_flask_5h import (
    ENERGY_FLASK_5H_SITES,
    apply_energy_flask_5h_so,
    inspect_energy_flask_5h_so,
)
from core.expedition_resend_fix import (
    EXPEDITION_RESEND_HOOK_VADDR,
    EXPEDITION_RESEND_ORIGINAL,
    EXPEDITION_RESEND_PATCHED,
    apply_expedition_resend_fix,
    inspect_expedition_resend_fix,
)


def _synthetic_buf(
    entries: list[tuple[int, bytes]],
) -> tuple[bytearray, dict[int, int]]:
    buf = bytearray()
    offsets: dict[int, int] = {}
    for vaddr, payload in entries:
        offsets[vaddr] = len(buf)
        buf.extend(payload)
    return buf, offsets


def test_expedition_resend_fix_apply_idempotent_and_fail_closed() -> None:
    buf, offsets = _synthetic_buf([(EXPEDITION_RESEND_HOOK_VADDR, EXPEDITION_RESEND_ORIGINAL)])
    seg_off = offsets.__getitem__

    assert inspect_expedition_resend_fix(buf, seg_off) == (False, 0)
    assert apply_expedition_resend_fix(buf, seg_off) == 1
    assert bytes(buf[:4]) == EXPEDITION_RESEND_PATCHED
    assert inspect_expedition_resend_fix(buf, seg_off) == (True, 1)
    assert apply_expedition_resend_fix(buf, seg_off) == 0

    bad = bytearray(b"\x00\x00\x00\x00")
    with pytest.raises(ValueError, match="Unexpected instruction"):
        apply_expedition_resend_fix(bad, lambda _: 0)


def test_energy_flask_5h_so_apply_idempotent_and_fail_closed() -> None:
    buf, offsets = _synthetic_buf([(s.vaddr, s.original) for s in ENERGY_FLASK_5H_SITES])
    seg_off = offsets.__getitem__

    assert inspect_energy_flask_5h_so(buf, seg_off) == (False, 0)
    assert apply_energy_flask_5h_so(buf, seg_off) == 4
    assert inspect_energy_flask_5h_so(buf, seg_off) == (True, 4)
    assert apply_energy_flask_5h_so(buf, seg_off) == 0

    buf[0:4] = b"\x00\x00\x00\x00"
    with pytest.raises(ValueError, match="Unexpected instruction"):
        apply_energy_flask_5h_so(buf, seg_off)


def test_costume_shop_discount_apply_idempotent_and_preserves_zero() -> None:
    sample = bytearray(
        b'{"shop_kind":22,"item_category":16,"item_code":"1001","price_jewelry":600,"tab_pos":"1"},'
        b'{"shop_kind":22,"item_category":16,"item_code":"1004","price_jewelry":1500,"tab_pos":"1"},'
        b'{"shop_kind":22,"item_category":16,"item_code":"3093","price_jewelry":60,"tab_pos":"2"},'
        b'{"shop_kind":22,"item_category":16,"item_code":"3094","price_jewelry":0,"tab_pos":"2"},'
        b'{"shop_kind":22,"item_category":16,"item_code":"3095","price_jewelry":-1,"tab_pos":"2"},'
        b'{"shop_kind":7,"item_category":255,"item_code":"-1","price_jewelry":1200,"tab_pos":"1"}'
    )
    orig_len = len(sample)
    assert inspect_costume_shop_discount(sample) == (False, 0, 3)

    assert apply_costume_shop_discount(sample) == 3
    assert len(sample) == orig_len
    assert b'"item_code":"1001","price_jewelry": 60,' in sample
    assert b'"item_code":"1004","price_jewelry": 150,' in sample
    assert b'"item_code":"3093","price_jewelry": 6,' in sample
    assert b'"item_code":"3094","price_jewelry":0,' in sample
    assert b'"item_code":"3095","price_jewelry":-1,' in sample
    assert b'"shop_kind":7,"item_category":255,"item_code":"-1","price_jewelry":1200,' in sample

    assert inspect_costume_shop_discount(sample) == (True, 3, 3)
    assert apply_costume_shop_discount(sample) == 0


def test_daily_reset_battle_fix_apply_and_capstone() -> None:
    entries = [(DAILY_RESET_CAVE_VADDR, b"\x00" * DAILY_RESET_CAVE_SIZE)] + [
        (s.vaddr, s.original) for s in DAILY_RESET_FIX_SITES
    ]
    buf, offsets = _synthetic_buf(entries)
    seg_off = offsets.__getitem__

    assert inspect_daily_reset_battle_fix(buf, seg_off) == (False, 0)
    assert apply_daily_reset_battle_fix(buf, seg_off) == len(DAILY_RESET_FIX_SITES) + 1
    assert inspect_daily_reset_battle_fix(buf, seg_off) == (True, len(DAILY_RESET_FIX_SITES) + 1)
    assert apply_daily_reset_battle_fix(buf, seg_off) == 0

    cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    cave = build_daily_reset_cave()
    insns = list(cs.disasm(cave, DAILY_RESET_CAVE_VADDR))
    assert len(insns) == DAILY_RESET_CAVE_SIZE // 4


def _make_daily_reset_uc() -> Uc:
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    # Map code region covering 0x880000..0xB40000 and RW scratch 0xBE0000..0xBF0000 + stack
    mu.mem_map(0x880000, 0x2C0000)
    mu.mem_map(0xBE0000, 0x10000)
    mu.mem_map(0xC00000, 0x10000)

    cave = build_daily_reset_cave()
    mu.mem_write(DAILY_RESET_CAVE_VADDR, cave)

    # Stub STR_NEQ_FN (0x88AFB4): return w0 = 0 (equal) by default
    mu.mem_write(STR_NEQ_FN, bytes.fromhex("e0031f2ac0035fd6"))  # mov w0, wzr; ret
    return mu


def test_daily_reset_unicorn_stale_period_accepted_and_unscored() -> None:
    mu = _make_daily_reset_uc()
    # 1. Simulate REQ_RESULT_GAME_GUILD calling gr_result_call -> sets allow_stale=1,
    #    calls GR_ACTIVE_PENDING_FN which jumps into gr_period_check with mismatched week_count.
    #    Save x30 in x19 so GR_PERIOD_MATCH_OK / GR_PERIOD_REJECT return to gr_result_call.
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    stub_pending, _ = ks.asm(
        f"mov x19, x30\nmov x8, #1\nmov x9, #2\nb {GR_PERIOD_CHECK_ENTRY}",
        GR_ACTIVE_PENDING_FN,
    )
    stub_ok, _ = ks.asm("mov w0, #1\nret x19", GR_PERIOD_MATCH_OK)
    stub_rej, _ = ks.asm("mov w0, wzr\nret x19", GR_PERIOD_REJECT)
    mu.mem_write(GR_ACTIVE_PENDING_FN, bytes(stub_pending))
    mu.mem_write(GR_PERIOD_MATCH_OK, bytes(stub_ok))
    mu.mem_write(GR_PERIOD_REJECT, bytes(stub_rej))

    done_addr = 0xB30000
    sp = 0xC08000
    mu.mem_write(sp, struct.pack("<Q", 0x11223344))  # arg 9 on stack
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X29, sp + 0x200)
    mu.reg_write(UC_ARM64_REG_X30, done_addr)

    mu.emu_start(GR_RESULT_CALL_ENTRY, done_addr, count=128)
    assert mu.reg_read(UC_ARM64_REG_PC) == done_addr
    assert mu.reg_read(UC_ARM64_REG_X0) == 1
    assert struct.unpack("<I", mu.mem_read(DAILY_RESET_SCRATCH_VADDR, 4))[0] == 2  # stale_hit=1, allow_stale=0

    # 2. Now is_scored_guild_raid_dungeon (GR_IS_SCORED_ENTRY) must return 0 (unscored)
    mu.reg_write(UC_ARM64_REG_X0, 0xCAFE)
    mu.reg_write(UC_ARM64_REG_X30, done_addr)
    mu.emu_start(GR_IS_SCORED_ENTRY, done_addr, count=64)
    assert mu.reg_read(UC_ARM64_REG_PC) == done_addr
    assert mu.reg_read(UC_ARM64_REG_X0) == 0


def test_daily_reset_unicorn_same_day_battle_stays_scored() -> None:
    mu = _make_daily_reset_uc()
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    stub_pending, _ = ks.asm(
        f"mov x19, x30\nmov x8, #5\nmov x9, #5\nb {GR_PERIOD_CHECK_ENTRY}",
        GR_ACTIVE_PENDING_FN,
    )
    stub_ok, _ = ks.asm("mov w0, #1\nret x19", GR_PERIOD_MATCH_OK)
    stub_rej, _ = ks.asm("mov w0, wzr\nret x19", GR_PERIOD_REJECT)
    mu.mem_write(GR_ACTIVE_PENDING_FN, bytes(stub_pending))
    mu.mem_write(GR_PERIOD_MATCH_OK, bytes(stub_ok))
    mu.mem_write(GR_PERIOD_REJECT, bytes(stub_rej))

    done_addr = 0xB30000
    sp = 0xC08000
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X29, sp + 0x200)
    mu.reg_write(UC_ARM64_REG_X30, done_addr)

    mu.emu_start(GR_RESULT_CALL_ENTRY, done_addr, count=128)
    assert mu.reg_read(UC_ARM64_REG_PC) == done_addr
    assert mu.reg_read(UC_ARM64_REG_X0) == 1
    assert struct.unpack("<I", mu.mem_read(DAILY_RESET_SCRATCH_VADDR, 4))[0] == 0

    # is_scored_guild_raid_dungeon should proceed to GR_IS_SCORED_RESUME with sp decremented by 0xe0
    mu.emu_start(GR_IS_SCORED_ENTRY, GR_IS_SCORED_RESUME, count=64)
    assert mu.reg_read(UC_ARM64_REG_PC) == GR_IS_SCORED_RESUME
    assert mu.reg_read(UC_ARM64_REG_SP) == sp - 0xE0


def test_daily_reset_unicorn_non_result_caller_rejects_stale_period() -> None:
    mu = _make_daily_reset_uc()
    mu.mem_write(DAILY_RESET_SCRATCH_VADDR, struct.pack("<I", 0))  # allow_stale=0
    mu.reg_write(UC_ARM64_REG_SP, 0xC08000)
    mu.reg_write(UC_ARM64_REG_X29, 0xC08200)
    mu.reg_write(UC_ARM64_REG_X8, 1)
    mu.reg_write(UC_ARM64_REG_X9, 2)  # mismatch

    mu.emu_start(GR_PERIOD_CHECK_ENTRY, GR_PERIOD_REJECT, count=32)
    assert mu.reg_read(UC_ARM64_REG_PC) == GR_PERIOD_REJECT


def test_max_stamina_999k_apply_inspect_and_unicorn() -> None:
    from unicorn.arm64_const import UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3

    from core.max_stamina_999k import (
        CAVE_SIZE,
        CAVE_VADDR,
        IL2CPP_BASE_CACHE,
        LATE_HOOK_ORIGINAL,
        LATE_HOOK_SITE,
        PATCH_IL2CPP_HELPER,
        STAMINA_CAP_PATCH_TABLE,
        apply_max_stamina_999k,
        build_max_stamina_999k_cave,
        inspect_max_stamina_999k,
    )

    buf, offsets = _synthetic_buf([
        (LATE_HOOK_SITE, LATE_HOOK_ORIGINAL),
        (CAVE_VADDR, b"\x00" * CAVE_SIZE),
    ])
    seg_off = offsets.__getitem__
    assert inspect_max_stamina_999k(buf, seg_off) == (False, 0)
    assert apply_max_stamina_999k(buf, seg_off) == 2
    assert inspect_max_stamina_999k(buf, seg_off) == (True, 2)
    assert apply_max_stamina_999k(buf, seg_off) == 0

    # Unicorn emulation of installer calling PATCH_IL2CPP_HELPER 7 times
    _, cave_blob = build_max_stamina_999k_cave()
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(0xAB0000, 0x10000)
    mu.mem_map(0xB30000, 0x10000)
    mu.mem_map(0xBE0000, 0x10000)
    mu.mem_map(0xC00000, 0x10000)

    il2cpp_base = 0x20000000
    mu.mem_write(CAVE_VADDR, cave_blob)
    mu.mem_write(IL2CPP_BASE_CACHE, struct.pack("<Q", il2cpp_base))

    patched_calls: list[tuple[int, int, int, int]] = []

    def hook_helper(uc: Uc, address: int, size: int, user_data: object) -> None:
        if address == PATCH_IL2CPP_HELPER:
            base = int(uc.reg_read(UC_ARM64_REG_X0))
            rva = int(uc.reg_read(UC_ARM64_REG_X1))
            exp_ptr = int(uc.reg_read(UC_ARM64_REG_X2))
            rep_ptr = int(uc.reg_read(UC_ARM64_REG_X3))
            exp_w = struct.unpack("<I", uc.mem_read(exp_ptr, 4))[0]
            rep_w = struct.unpack("<I", uc.mem_read(rep_ptr, 4))[0]
            patched_calls.append((base, rva, exp_w, rep_w))

    # Stub PATCH_IL2CPP_HELPER as `mov w0, #1; ret`
    mu.mem_write(PATCH_IL2CPP_HELPER, bytes.fromhex("20008052c0035fd6"))
    from unicorn import UC_HOOK_CODE

    mu.hook_add(UC_HOOK_CODE, hook_helper, begin=PATCH_IL2CPP_HELPER, end=PATCH_IL2CPP_HELPER + 4)

    done_addr = 0xAB3364
    mu.reg_write(UC_ARM64_REG_SP, 0xC08000)
    mu.reg_write(UC_ARM64_REG_X0, 4)
    mu.reg_write(UC_ARM64_REG_X2, 0x2222)
    mu.reg_write(UC_ARM64_REG_X3, 0x3333)
    mu.reg_write(UC_ARM64_REG_X30, done_addr)

    mu.emu_start(CAVE_VADDR, done_addr, count=256)
    assert mu.reg_read(UC_ARM64_REG_PC) == done_addr
    assert mu.reg_read(UC_ARM64_REG_X0) == 4
    assert mu.reg_read(UC_ARM64_REG_X1) == 0x2AB000
    assert mu.reg_read(UC_ARM64_REG_X2) == 0x2222
    assert mu.reg_read(UC_ARM64_REG_X3) == 0x3333
    assert patched_calls == [(il2cpp_base, rva, exp, rep) for rva, exp, rep in STAMINA_CAP_PATCH_TABLE]


def test_alex_awake_splash_unicorn_hits_only_living_mobs_within_2_cells() -> None:
    from unicorn import UC_HOOK_CODE
    from unicorn.arm64_const import (
        UC_ARM64_REG_X1,
        UC_ARM64_REG_X3,
        UC_ARM64_REG_X20,
        UC_ARM64_REG_X21,
        UC_ARM64_REG_X25,
        UC_ARM64_REG_X26,
    )

    from core.alex_awakening_client import (
        IL2CPP_BASE_CACHE,
        RVA_CAMP_GET_COUNT,
        RVA_CAMP_GET_ITEM,
        RVA_GAME_STAGE_GET_INSTANCE,
        RVA_GAME_STAGE_GET_OPPONENT_CAMP,
        RVA_TAKE_SKILL_ENTRY,
        SPLASH_CAVE_VADDR,
        SPLASH_FLAG_VADDR,
        assemble_splash_cave,
    )

    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    il2cpp_base = 0x20000000
    heap = 0x30000000
    mu.mem_map(0xB20000, 0x20000)
    mu.mem_map(0xBE0000, 0x10000)
    mu.mem_map(0xC00000, 0x10000)
    mu.mem_map(il2cpp_base + 0x1600000, 0xA00000)
    mu.mem_map(heap, 0x20000)

    mu.mem_write(SPLASH_CAVE_VADDR, assemble_splash_cave())
    mu.mem_write(IL2CPP_BASE_CACHE, struct.pack("<Q", il2cpp_base))

    # Synthetic objects
    stage_obj = heap + 0x100
    camp_obj = heap + 0x200
    alex_obj = heap + 0x300
    alex_ptr_holder = heap + 0x380
    mu.mem_write(alex_ptr_holder, struct.pack("<Q", alex_obj))

    boss_obj = heap + 0x1000
    mob_diag = heap + 0x1200  # (+2, 0, +2) diagonal in 5x5 square -> MUST HIT
    mob_dead = heap + 0x1400  # dead -> MUST SKIP
    mob_far = heap + 0x1600   # (+3, 0, 0) outside 5x5 square -> MUST SKIP

    boss_tile = heap + 0x2000
    diag_tile = heap + 0x2100
    dead_tile = heap + 0x2200
    far_tile = heap + 0x2300

    # Tile grid coordinates (x, y, z) at offsets +0x1c, +0x20, +0x24
    mu.mem_write(boss_tile + 0x1C, struct.pack("<iii", 10, 0, 10))
    mu.mem_write(diag_tile + 0x1C, struct.pack("<iii", 12, 0, 12))
    mu.mem_write(dead_tile + 0x1C, struct.pack("<iii", 10, 0, 11))
    mu.mem_write(far_tile + 0x1C, struct.pack("<iii", 13, 0, 10))

    # Mobs have NULL _orgPositionTile (+0x88) on turn 1; current tile comes from
    # _characterAsset (+0x28) via get_asset_tile(asset, il2cpp_base).
    asset_diag = heap + 0x3100
    asset_dead = heap + 0x3200
    asset_far = heap + 0x3300
    mu.mem_write(mob_diag + 0x28, struct.pack("<Q", asset_diag))
    mu.mem_write(mob_dead + 0x28, struct.pack("<Q", asset_dead))
    mu.mem_write(mob_dead + 0x118, b"\x01")  # dead
    mu.mem_write(mob_far + 0x28, struct.pack("<Q", asset_far))

    units = [boss_obj, mob_diag, mob_dead, mob_far]
    asset_to_tile = {
        asset_diag: diag_tile,
        asset_dead: dead_tile,
        asset_far: far_tile,
    }
    splash_hits: list[tuple[int, int, int, int]] = []
    opponent_camp_x1: list[int] = []

    ret_insn = bytes.fromhex("c0035fd6")
    get_asset_tile_stub = 0xB2EA8C
    mu.mem_write(get_asset_tile_stub, ret_insn)
    for rva in (
        RVA_GAME_STAGE_GET_INSTANCE,
        RVA_GAME_STAGE_GET_OPPONENT_CAMP,
        RVA_CAMP_GET_COUNT,
        RVA_CAMP_GET_ITEM,
        RVA_TAKE_SKILL_ENTRY,
    ):
        mu.mem_write(il2cpp_base + rva, ret_insn)

    def dispatch_il2cpp_stub(uc: Uc, addr: int, size: int, user_data: object) -> None:
        rva = addr - il2cpp_base
        if rva == RVA_GAME_STAGE_GET_INSTANCE:
            uc.reg_write(UC_ARM64_REG_X0, stage_obj)
        elif rva == RVA_GAME_STAGE_GET_OPPONENT_CAMP:
            opponent_camp_x1.append(int(uc.reg_read(UC_ARM64_REG_X1)))
            uc.reg_write(UC_ARM64_REG_X0, camp_obj)
        elif rva == RVA_CAMP_GET_COUNT:
            uc.reg_write(UC_ARM64_REG_X0, len(units))
        elif rva == RVA_CAMP_GET_ITEM:
            idx = int(uc.reg_read(UC_ARM64_REG_X1))
            uc.reg_write(UC_ARM64_REG_X0, units[idx])
        elif rva == RVA_TAKE_SKILL_ENTRY:
            flag = struct.unpack("<I", uc.mem_read(SPLASH_FLAG_VADDR, 4))[0]
            splash_hits.append((
                int(uc.reg_read(UC_ARM64_REG_X0)),
                int(uc.reg_read(UC_ARM64_REG_X1)),
                int(uc.reg_read(UC_ARM64_REG_X3)),
                flag,
            ))

    def dispatch_tile_stub(uc: Uc, addr: int, size: int, user_data: object) -> None:
        asset = int(uc.reg_read(UC_ARM64_REG_X0))
        uc.reg_write(UC_ARM64_REG_X0, asset_to_tile.get(asset, 0))

    mu.hook_add(UC_HOOK_CODE, dispatch_il2cpp_stub, begin=il2cpp_base + 0x1600000, end=il2cpp_base + 0x1FFFFFF)
    mu.hook_add(UC_HOOK_CODE, dispatch_tile_stub, begin=get_asset_tile_stub, end=get_asset_tile_stub)

    # Outer TakeSkill frame at x29 = 0xC08400
    fp = 0xC08400
    mu.mem_write(fp - 0x148, struct.pack("<Q", alex_ptr_holder))
    mu.mem_write(fp - 0x140, struct.pack("<Q", boss_tile))
    mu.mem_write(fp - 0x128, struct.pack("<Q", boss_obj))
    mu.mem_write(fp - 0x134, struct.pack("<I", 4))
    mu.mem_write(fp - 0x114, struct.pack("<I", 0))
    mu.mem_write(fp - 0x12C, b"\x00")
    mu.mem_write(fp - 0x130, b"\x00")

    done_addr = 0xB2F000
    mu.reg_write(UC_ARM64_REG_SP, 0xC08000)
    mu.reg_write(UC_ARM64_REG_X0, get_asset_tile_stub)
    mu.reg_write(UC_ARM64_REG_X29, fp)
    mu.reg_write(UC_ARM64_REG_X30, done_addr)
    mu.reg_write(UC_ARM64_REG_X20, 0x100185)
    mu.reg_write(UC_ARM64_REG_X21, 0x4444)
    mu.reg_write(UC_ARM64_REG_X25, 0xBAD)
    mu.reg_write(UC_ARM64_REG_X26, 0xDEADBEEF)  # clobbered before 0x1F08498

    mu.emu_start(SPLASH_CAVE_VADDR, done_addr, count=512)
    assert mu.reg_read(UC_ARM64_REG_PC) == done_addr
    assert opponent_camp_x1 == [0]
    assert splash_hits == [(mob_diag, alex_obj, diag_tile, 1)]
    assert struct.unpack("<I", mu.mem_read(SPLASH_FLAG_VADDR, 4))[0] == 0
