"""Verifies a built release APK: packaged .so patches, cave/hook bytes, alignment.

Usage:
    python tools/verify_release_apk.py <apk> [--zipalign PATH]
"""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.apk_tooling import locate_tools  # noqa: E402
from core.elf_mapping import read_load_segments, translate_vaddr  # noqa: E402
from core.merlin_auto_support import (  # noqa: E402
    CAVE_VADDR,
    LATE_HOOK_SITE,
    PRIORITY_CAVE_BYTES,
    PRIORITY_CAVE_VADDR,
    PRIORITY_INSTALL_JUMP,
    merlin_auto_support_state,
)
from core.patch_inspector import inspect_apk, verify_release_report  # noqa: E402
from core.version import BUILD_IDENTITY_ENTRY  # noqa: E402

SO_MEMBER = "lib/arm64-v8a/libfwt_local_server.so"


def _recorded_merlin_option(archive: zipfile.ZipFile, names: list[str]) -> bool | None:
    if BUILD_IDENTITY_ENTRY not in names or names.count(BUILD_IDENTITY_ENTRY) != 1:
        return None
    try:
        payload = json.loads(archive.read(BUILD_IDENTITY_ENTRY))
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    options = payload.get("options")
    if not isinstance(options, dict):
        return None
    value = options.get("merlin_auto_support")
    return value if isinstance(value, bool) else None


def _elf_load_alignments(so: bytes) -> list[int]:
    """Bounds-checked read of every PT_LOAD p_align in an ELF64/AArch64 file."""
    if len(so) < 64 or bytes(so[:6]) != b"\x7fELF\x02\x01":
        raise ValueError("not a little-endian ELF64 file")
    if struct.unpack_from("<H", so, 18)[0] != 183:
        raise ValueError("ELF is not AArch64")
    phoff = struct.unpack_from("<Q", so, 32)[0]
    phentsize, phnum = struct.unpack_from("<HH", so, 54)
    if phentsize < 56 or phoff + phentsize * phnum > len(so):
        raise ValueError("invalid program header table")
    aligns: list[int] = []
    for index in range(phnum):
        at = phoff + index * phentsize
        kind = struct.unpack_from("<I", so, at)[0]
        if kind != 1:  # PT_LOAD
            continue
        aligns.append(struct.unpack_from("<Q", so, at + 48)[0])
    return aligns


def main() -> int:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env", override=False)
    except ImportError:
        pass

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk")
    parser.add_argument("--zipalign", default=None)
    args = parser.parse_args()

    apk = Path(args.apk)
    problems: list[str] = []

    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        if names.count(SO_MEMBER) != 1:
            problems.append(f"{SO_MEMBER} must appear exactly once in the APK")
        info = archive.getinfo(SO_MEMBER)
        so = archive.read(SO_MEMBER)
        merlin_expected = _recorded_merlin_option(archive, names)
    if info.compress_type != zipfile.ZIP_STORED:
        problems.append(f"{SO_MEMBER} is compressed (type {info.compress_type}), must be stored")
    print(f"apk bytes        {apk.stat().st_size}")
    print(f"{SO_MEMBER}  {len(so)} bytes, compress_type={info.compress_type}")

    try:
        segments = read_load_segments(so)
        offset = lambda va: translate_vaddr(segments, va)  # noqa: E731
    except ValueError as exc:
        problems.append(f"invalid native ELF: {exc}")
        segments = ()
        offset = None

    # 16 KB paging requirement, as the project enforces it: the ELF's PT_LOAD
    # segments must declare p_align >= 16384 and the .so must be stored. The
    # final ZIP data offset is verified by check_apk_alignment() through
    # verify_release_report() below; this print remains informational because
    # apksigner can rewrite the archive while signing.
    with open(apk, "rb") as handle:
        handle.seek(info.header_offset + 26)
        name_len = int.from_bytes(handle.read(2), "little")
        extra_len = int.from_bytes(handle.read(2), "little")
    data_offset = info.header_offset + 30 + name_len + extra_len
    print(
        f"so data offset   0x{data_offset:X} (mod 16384 = {data_offset % 16384}; "
        "informational — verified by verify_release_report)"
    )

    try:
        aligns = _elf_load_alignments(so)
        print(f"PT_LOAD p_align  {[hex(a) for a in aligns]}")
        if not aligns or min(aligns) < 16384:
            problems.append(f"PT_LOAD p_align {aligns} is below 16384 (16 KB paging)")
    except (ValueError, struct.error) as exc:
        problems.append(f"invalid native ELF headers: {exc}")

    if offset is not None:
        if merlin_expected is not False:
            state = merlin_auto_support_state(so, offset)
            print(f"merlin state     {state}")
            if merlin_expected is None:
                print("merlin check     skipped (no recorded build recipe in the APK)")
            elif state != "patched":
                problems.append(f"merlin_auto_support state is {state}")

            if merlin_expected is True:
                entry = int.from_bytes(
                    so[offset(0xB2B244) : offset(0xB2B244) + 4], "little"
                )
                print(
                    f"installer entry  0x{entry:08X} "
                    f"(expected 0x{PRIORITY_INSTALL_JUMP:08X})"
                )
                if entry != PRIORITY_INSTALL_JUMP:
                    problems.append("installer entry word is not `b PRIORITY_CAVE_VADDR`")

                cave_off = offset(PRIORITY_CAVE_VADDR)
                installed = so[cave_off : cave_off + len(PRIORITY_CAVE_BYTES)]
                same = installed == PRIORITY_CAVE_BYTES
                print(
                    f"priority cave    0x{PRIORITY_CAVE_VADDR:X}.."
                    f"0x{PRIORITY_CAVE_VADDR + len(PRIORITY_CAVE_BYTES):X}"
                    f" ({len(PRIORITY_CAVE_BYTES)} B) byte-identical: {same}"
                )
                if not same:
                    problems.append("priority cave bytes differ from the generator output")

                hook_off = offset(LATE_HOOK_SITE)
                hook = int.from_bytes(so[hook_off : hook_off + 4], "little")
                print(f"server hook      0x{hook:08X} (installs 0x{CAVE_VADDR:X})")
                opcode = (hook >> 26) & 0x3F
                target = None
                if opcode == 0x25:  # BL
                    imm = hook & 0x03FFFFFF
                    if imm & (1 << 25):
                        imm -= 1 << 26
                    target = LATE_HOOK_SITE + imm * 4
                if opcode != 0x25 or target != CAVE_VADDR:
                    problems.append(
                        "server hook site is not `bl` to the Merlin cave "
                        f"(opcode=0x{opcode:02x}, target={target if target is None else hex(target)})"
                    )
        else:
            print("merlin checks    skipped (not recorded in the build recipe)")

    zipalign = args.zipalign or locate_tools().zipalign
    if not zipalign:
        problems.append("zipalign not found for the alignment check")
    else:
        # This is the general 4-byte ZIP alignment check; the 16 KB .so page
        # requirement is enforced by verify_release_report() below.
        result = subprocess.run(
            [zipalign, "-c", "-p", "4", str(apk)],
            capture_output=True,
            text=True,
            check=False,
        )
        ok = result.returncode == 0
        print(
            f"zipalign -c -p 4      {'OK' if ok else 'FAILED'} "
            f"{result.stdout.strip()}{result.stderr.strip()}"
        )
        if not ok:
            problems.append("APK fails `zipalign -c -p 4`")

    report = inspect_apk(apk)
    release_problems = verify_release_report(report)
    problems.extend(release_problems)
    merlin = report.features.get("merlin_auto_support")
    if merlin_expected is True:
        print(
            f"inspector        active={getattr(merlin, 'active', None)} "
            f"details={getattr(merlin, 'details', '')}"
        )
        if not getattr(merlin, "active", False):
            problems.append("patch inspector does not report merlin_auto_support active")

    print()
    if problems:
        for problem in problems:
            print("FAIL:", problem)
        return 1
    print("VERIFIED: release APK passed full inspection and 16 KB alignment")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
