"""Tests for the expanded Multi Extraction feature (03.32).

Covers the native cap hook (cave + boot-word branch), the stringtable cap
sentence rewrite (row 98388, 25 -> 99), the datapack prefab surgery
(Grade4/5 + Unique/Legendary rows, cap 99 layout), and the build/inspect
wiring.
"""
from __future__ import annotations

import io
import struct
import zipfile

import pytest

from core.apk_tooling import needs_resource_archive_patch
from core.core_patches import EXPECTED_PATCH_COUNTS, PatchOptions, apply_all_patches
from core.elf_mapping import read_load_segments, translate_vaddr
from core.multi_extraction_expanded import (
    CAVES,
    DATAPACK_MEMBER,
    HOOKS,
    MULTI_EXTRACTION_CAP_ROW_ID,
    STRINGTABLE_EN_ASSET_PATH,
    STRINGTABLE_KR_ASSET_PATH,
    _int32,
    _pptr_path_id,
    _relabel_mb_raw,
    apply_multi_extraction_expanded,
    inspect_multi_extraction_cap_rows,
    inspect_multi_extraction_datapack,
    inspect_multi_extraction_expanded,
    inspect_multi_extraction_expanded_assets,
    patch_multi_extraction_cap_rows,
    patch_multi_extraction_datapack,
    rebuild_controller_raw,
)
from core.patch_inspector import inspect_native_so


def test_expected_count_matches_caves_plus_hooks() -> None:
    assert EXPECTED_PATCH_COUNTS["multi_extraction_expanded"] == len(CAVES) + len(HOOKS)


def test_apply_inspect_and_idempotency(reference_buffers: tuple[bytes, bytes]) -> None:
    buf = bytearray(reference_buffers[0])
    segments = read_load_segments(bytes(buf))

    def offset(addr: int) -> int:
        return translate_vaddr(segments, addr)

    assert not inspect_multi_extraction_expanded(bytes(buf), offset)
    assert apply_multi_extraction_expanded(buf, offset) == len(CAVES) + len(HOOKS)
    assert inspect_multi_extraction_expanded(bytes(buf), offset)
    assert apply_multi_extraction_expanded(buf, offset) == 0


@pytest.mark.parametrize("address", [row[0] for row in CAVES] + [row[0] for row in HOOKS])
def test_invalid_bytes_rejected_before_mutation(
    reference_buffers: tuple[bytes, bytes], address: int
) -> None:
    buf = bytearray(reference_buffers[0])
    segments = read_load_segments(bytes(buf))

    def offset(addr: int) -> int:
        return translate_vaddr(segments, addr)

    buf[offset(address)] ^= 1
    before = bytes(buf)
    with pytest.raises(ValueError, match="Unexpected or partially patched"):
        apply_multi_extraction_expanded(buf, offset)
    assert bytes(buf) == before


def test_option_flows_through_apply_all_patches(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    so, dex = reference_buffers
    result = apply_all_patches(so, dex, PatchOptions(multi_extraction_expanded=True))
    assert result.counts["multi_extraction_expanded"] == 2
    reports = inspect_native_so(result.so_bytes)
    assert reports["multi_extraction_expanded"].active

    again = apply_all_patches(
        result.so_bytes,
        dex,
        PatchOptions(multi_extraction_expanded=True, allow_unknown=True),
    )
    assert again.counts["multi_extraction_expanded"] == 0
    assert again.so_bytes == result.so_bytes


def test_needs_resource_archive_patch_gate() -> None:
    assert needs_resource_archive_patch(PatchOptions()) is False
    assert needs_resource_archive_patch(PatchOptions(multi_extraction_expanded=True)) is True


def _stock_rows() -> list[dict[str, object]]:
    return [
        {"_id": 98387, "_text": "batch title"},
        {
            "_id": MULTI_EXTRACTION_CAP_ROW_ID,
            "_text": "Extracts up to 25 items.\\nLocked items excluded.",
        },
        {"_id": 98389, "_text": "Select All"},
    ]


def test_cap_row_patch_idempotent_and_fail_closed() -> None:
    rows = _stock_rows()
    assert not inspect_multi_extraction_cap_rows(rows)
    assert patch_multi_extraction_cap_rows(rows) == 2
    cap = next(r for r in rows if r["_id"] == MULTI_EXTRACTION_CAP_ROW_ID)
    assert isinstance(cap["_text"], str)
    # Byte-length identical replacement: "25" -> "99".
    assert cap["_text"] == "Extracts up to 99 items.\\nLocked items excluded."
    select = next(r for r in rows if r["_id"] == 98389)
    # The fourth label-override id is repurposed to the Unique row label.
    assert select["_text"] == "Unique"
    assert inspect_multi_extraction_cap_rows(rows)
    # Idempotent second pass.
    assert patch_multi_extraction_cap_rows(rows) == 0

    # Missing row fails closed.
    with pytest.raises(ValueError, match="missing row"):
        patch_multi_extraction_cap_rows([r for r in rows if r["_id"] != MULTI_EXTRACTION_CAP_ROW_ID])
    # Duplicate row fails closed.
    with pytest.raises(ValueError, match="Duplicate"):
        patch_multi_extraction_cap_rows(rows + [dict(cap)])
    # Unexpected text fails closed.
    with pytest.raises(ValueError, match="Unexpected"):
        patch_multi_extraction_cap_rows(
            [{"_id": MULTI_EXTRACTION_CAP_ROW_ID, "_text": "no digits here"}]
        )
    with pytest.raises(ValueError, match="Unexpected"):
        patch_multi_extraction_cap_rows(
            [{"_id": 98389, "_text": "Select all"}, {"_id": MULTI_EXTRACTION_CAP_ROW_ID, "_text": "up to 25"}]
        )
    # Missing row does not inspect as patched.
    assert not inspect_multi_extraction_cap_rows(
        [r for r in rows if r["_id"] != MULTI_EXTRACTION_CAP_ROW_ID]
    )


@pytest.fixture(scope="module")
def patched_stringtable_archive(reference_apk) -> bytes:
    """Resource archive with both stringtable bundles patched (cap 99)."""
    UnityPy = pytest.importorskip("UnityPy")
    from core.apk_tooling import _decrypt_datatable

    def patch_bundle(raw: bytes) -> bytes:
        """Patch rows 98388/98389 in one load pass and re-serialize."""
        clear = raw if raw.startswith(b"UnityFS") else _decrypt_datatable(raw)[0]
        env = UnityPy.load(clear)
        changed = 0
        for obj in env.objects:
            if obj.type.name != "MonoBehaviour":
                continue
            tree = obj.read_typetree()
            data = tree.get("_data")
            if isinstance(data, list):
                changed += patch_multi_extraction_cap_rows(data)
                if changed:
                    obj.save_typetree(tree)
        assert changed == 2
        return bytes(env.file.save(packer="original"))

    with zipfile.ZipFile(reference_apk) as apk:
        inner_bytes = apk.read("assets/fwt_resources_v1.zip")

    patched_buf = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(inner_bytes)) as stock,
        zipfile.ZipFile(patched_buf, "w") as out,
    ):
        for path in (STRINGTABLE_KR_ASSET_PATH, STRINGTABLE_EN_ASSET_PATH):
            out.writestr(path, patch_bundle(stock.read(path)))
    return patched_buf.getvalue()


def test_asset_inspector_on_patched_and_stock_archives(
    reference_apk,
    patched_stringtable_archive,
) -> None:
    with zipfile.ZipFile(io.BytesIO(patched_stringtable_archive)) as zpatched:
        ok, details = inspect_multi_extraction_expanded_assets(zpatched)
    assert ok, details
    assert "cap 99" in details

    with zipfile.ZipFile(reference_apk) as apk:
        inner_bytes = apk.read("assets/fwt_resources_v1.zip")
    with zipfile.ZipFile(io.BytesIO(inner_bytes)) as zstock:
        ok2, details2 = inspect_multi_extraction_expanded_assets(zstock)
    assert not ok2
    assert "25-item cap" in details2


# ---------------------------------------------------------------------------
# Datapack prefab surgery (variant B2)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def stock_datapack(reference_apk) -> bytes:
    with zipfile.ZipFile(reference_apk) as zf:
        return zf.read(DATAPACK_MEMBER)


@pytest.fixture(scope="module")
def patched_datapack(stock_datapack) -> bytes:
    return patch_multi_extraction_datapack(stock_datapack)


def _synthetic_controller(
    grade_count: int = 4, quality_count: int = 4, size: int = 260
) -> bytes:
    raw = bytearray(size)
    raw[0x8C:0x90] = struct.pack("<i", grade_count)
    quality_off = 0x8C + 4 + 12 * grade_count
    raw[quality_off:quality_off + 4] = struct.pack("<i", quality_count)
    return bytes(raw)


def test_rebuild_controller_raw_layout() -> None:
    out = rebuild_controller_raw(_synthetic_controller(), (300012, 300050), (300091, 300115))
    assert len(out) == 308
    assert _int32(out, 0x8C) == 6
    qual_count_off = 0x8C + 4 + 12 * 6
    assert _int32(out, qual_count_off) == 6
    # Select All moves to the last array index (its press is the runtime's
    # set-all handler); the new PPtrs sit before it at indices 3/4.
    assert _pptr_path_id(out, 0x90 + 36 + 4) == 300012
    assert _pptr_path_id(out, 0x90 + 48 + 4) == 300050
    assert _pptr_path_id(out, 0x90 + 60 + 4) == 0  # stock CheckAll slot
    assert _pptr_path_id(out, qual_count_off + 4 + 36 + 4) == 300091
    assert _pptr_path_id(out, qual_count_off + 4 + 48 + 4) == 300115
    assert _pptr_path_id(out, qual_count_off + 4 + 60 + 4) == 0


def test_rebuild_controller_raw_fails_closed() -> None:
    with pytest.raises(ValueError, match="expected 260"):
        rebuild_controller_raw(_synthetic_controller(size=264), (1, 2), (3, 4))
    with pytest.raises(ValueError, match="grade count"):
        rebuild_controller_raw(_synthetic_controller(grade_count=5), (1, 2), (3, 4))
    with pytest.raises(ValueError, match="quality count"):
        rebuild_controller_raw(_synthetic_controller(quality_count=5), (1, 2), (3, 4))


def test_relabel_mb_raw_preserves_tail() -> None:
    header = bytes(0xC0)
    text = "에&픽".encode()  # 7 bytes + 1 pad byte
    trailing = 26
    tail = struct.pack("<ii", 1, 2) + bytes(16)
    raw = (
        header
        + struct.pack("<i", len(text))
        + text
        + bytes(1)
        + struct.pack("<i", trailing)
        + tail
    )
    out = _relabel_mb_raw(raw, "유니크")  # 9 bytes + 3 pad bytes
    assert _int32(out, 0xC0) == 9
    assert out[0xC4:0xCD] == "유니크".encode()
    trailing_off = 0xC4 + 9 + 3
    assert _int32(out, trailing_off) == trailing
    assert out[trailing_off + 4:] == tail


def test_datapack_inspector_fail_closed() -> None:
    assert not inspect_multi_extraction_datapack(b"not a UnityFS bundle")


def test_new_quality_rows_carry_english_inline_labels(
    stock_datapack, patched_datapack
) -> None:
    """The runtime only overrides row labels 0..3 (hardcoded stringtable ids),
    so the moved Select All rows must carry inline English text; the Unique
    row keeps an inline label as well (the override id is repurposed to it)."""
    UnityPy = pytest.importorskip("UnityPy")

    def label_texts(data: bytes) -> set[str]:
        env = UnityPy.load(data)
        sf = env.file.files["resources.assets"]
        texts: set[str] = set()
        for obj in sf.objects.values():
            if obj.type.name != "MonoBehaviour":
                continue
            raw = obj.data if obj.data is not None else obj.get_raw_data()
            if len(raw) < 0xC4:
                continue
            if int.from_bytes(raw[0x14:0x1C], "little") != 4980:
                continue
            length = int.from_bytes(raw[0xC0:0xC4], "little")
            if 0 <= length <= 64:
                texts.add(raw[0xC4:0xC4 + length].decode("utf-8", "replace"))
        return texts

    stock_texts = label_texts(stock_datapack)
    patched_texts = label_texts(patched_datapack)
    assert "Unique" not in stock_texts
    assert {"Unique", "Legendary"} <= patched_texts
    assert "Select All" in patched_texts
    assert "Select All" not in stock_texts


def test_datapack_surgery_patch_inspect_idempotent(
    stock_datapack, patched_datapack
) -> None:
    assert not inspect_multi_extraction_datapack(stock_datapack)
    assert inspect_multi_extraction_datapack(patched_datapack)
    # Idempotent second pass returns the bundle unchanged.
    assert patch_multi_extraction_datapack(patched_datapack) == patched_datapack
    assert inspect_multi_extraction_datapack(patched_datapack)


def test_asset_inspector_requires_datapack_surgery(
    patched_stringtable_archive, stock_datapack, patched_datapack
) -> None:
    with zipfile.ZipFile(io.BytesIO(patched_stringtable_archive)) as z:
        ok_stock, details_stock = inspect_multi_extraction_expanded_assets(
            z, datapack=stock_datapack
        )
    assert not ok_stock
    assert "popup rows missing" in details_stock

    with zipfile.ZipFile(io.BytesIO(patched_stringtable_archive)) as z:
        ok_patched, details_patched = inspect_multi_extraction_expanded_assets(
            z, datapack=patched_datapack
        )
    assert ok_patched, details_patched
    assert "5 grade + 5 quality rows" in details_patched
