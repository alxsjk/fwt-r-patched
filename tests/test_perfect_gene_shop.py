"""Unit tests for Event Shop Perfect Gene 10x100/day (Feature 02.11)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from core.core_patches import PatchOptions, apply_all_patches
from core.perfect_gene_shop import apply_perfect_gene_shop, inspect_perfect_gene_shop


def test_perfect_gene_shop_synthetic() -> None:
    stock_row = {
        "idx": 35754616,
        "shop_code": "2219278",
        "shop_content": 2,
        "event_code": 278,
        "item_category": 17,
        "item_code": "39999",
        "item_count": 10,
        "price_count": 100,
        "limit_type": 4,
        "limit_max": 5,
        "shop_name": ["만능 유전자"] * 5,
        "shop_desc": ["-1"] * 5,
    }
    raw = json.dumps(stock_row, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    buf = bytearray(b"prefix" + raw + b"mid" + raw + b"suffix")
    assert inspect_perfect_gene_shop(buf) is False
    assert apply_perfect_gene_shop(buf) == 2
    assert apply_perfect_gene_shop(buf) == 0
    assert inspect_perfect_gene_shop(buf) is True


def test_perfect_gene_shop_on_reference_so() -> None:
    apk_path = Path("source/fwt_0.682_offline_v1574.apk")
    if not apk_path.exists():
        pytest.skip("Reference APK not present")
    with zipfile.ZipFile(apk_path) as apk:
        so = apk.read("lib/arm64-v8a/libfwt_local_server.so")
        dex = apk.read("classes8.dex")
    res = apply_all_patches(
        so,
        dex,
        PatchOptions(
            event_discount=True,
            event_limits_daily=True,
            event_perfect_gene_1000=True,
        ),
    )
    assert res.counts["event_perfect_gene_1000"] == 2
    assert inspect_perfect_gene_shop(res.so_bytes) is True
