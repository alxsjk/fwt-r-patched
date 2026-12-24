#!/usr/bin/env python3
"""Print (or verify) the baked Equipment Maze drop pool (feature 03.27).

The Equipment Maze reward tables (``equipreward`` in the reference
``libfwt_local_server.so``, ``0x639760``) are rewritten to the full star-tier
pool of every piece the client ships, so the patched library needs the pool
codes at patch time.  The server library carries no equipment table, so the
list is baked into ``core/equipment_maze_drops.py`` (``MAZE_POOL_CODES``) and
this tool is how it is regenerated from the client datatables:

* ``files/Resources/datatable/equiptable.unity3d`` -- every piece, its
  ``_secretegrade``, ``_equipGrade``, ``_setgroupid`` and ``_quality``;
* ``files/Resources/datatable/setitemtable.unity3d`` -- the set rows whose
  ``_setPreconditionid`` 101 marks a hero-exclusive set (same rule as the
  ticket work, 03.20/03.22).

Run with the optional data dependencies in the project venv::

    .venv/bin/python tools/gen_equipment_maze_pool.py [--apk <base.apk>]
    .venv/bin/python tools/gen_equipment_maze_pool.py --check

``--apk`` defaults to the reference APK in ``source/``; the datatable key/IV
come from the process environment or the project ``.env``.
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_APK = PROJECT_ROOT / "source" / "fwt_0.682_offline_v1574.apk"
RESOURCES_ENTRY = "assets/fwt_resources_v1.zip"
EQUIP_TABLE = "files/Resources/datatable/equiptable.unity3d"
SET_TABLE = "files/Resources/datatable/setitemtable.unity3d"
CODES_PER_LINE = 9


def load_reference_pool(apk: Path) -> dict[int, list[tuple[int, int]]]:
    """Derives the pool from the client datatables inside ``apk``."""
    from core.equipment_maze_drops import build_maze_pool
    from core.set_ticket_completion import _load_rows

    env_file = PROJECT_ROOT / ".env"
    if env_file.is_file():
        from dotenv import load_dotenv

        load_dotenv(env_file)

    with (
        zipfile.ZipFile(apk) as outer,
        zipfile.ZipFile(outer.open(RESOURCES_ENTRY)) as resources,
    ):
        equiptable = _load_rows(resources.read(EQUIP_TABLE))
        setitemtable = _load_rows(resources.read(SET_TABLE))
    return build_maze_pool(equiptable, setitemtable)


def render_block(pool: dict[int, list[tuple[int, int]]]) -> str:
    """Renders the ``MAZE_POOL_CODES`` literal for ``core/equipment_maze_drops.py``."""
    lines = ["MAZE_POOL_CODES: dict[int, tuple[int, ...]] = {"]
    for star in sorted(pool):
        codes = [code for code, _weight in pool[star]]
        lines.append(f"    {star}: (")
        for start in range(0, len(codes), CODES_PER_LINE):
            chunk = ", ".join(str(code) for code in codes[start:start + CODES_PER_LINE])
            lines.append(f"        {chunk},")
        lines.append("    ),")
    lines.append("}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apk", type=Path, default=DEFAULT_APK, help="base APK with the client datatables")
    parser.add_argument("--check", action="store_true", help="compare with the checked-in MAZE_POOL_CODES")
    args = parser.parse_args()

    if not args.apk.is_file():
        parser.error(f"base APK not found: {args.apk}")

    from core.equipment_maze_drops import MAZE_POOL_CODES

    pool = load_reference_pool(args.apk)
    if args.check:
        baked = {star: tuple(codes) for star, codes in MAZE_POOL_CODES.items()}
        derived = {star: tuple(code for code, _weight in rows) for star, rows in pool.items()}
        if baked != derived:
            print("MAZE_POOL_CODES is stale; regenerate with tools/gen_equipment_maze_pool.py", file=sys.stderr)
            return 1
        print(f"MAZE_POOL_CODES matches the client datatables ({sum(len(v) for v in baked.values())} pieces)")
        return 0
    print(render_block(pool))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
