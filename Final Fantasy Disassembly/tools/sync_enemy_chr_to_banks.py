#!/usr/bin/env python3
"""
Patch bank_07.dat / bank_08.dat from bin/enemy_chr/regular/*_8192pad.chr.

Each CHR page is $0800 bytes at offset (page & 7) * $0800 within:
  bank_07.dat for pages 0–7
  bank_08.dat for pages 8–15

Only the first $0800 bytes of each 8192-byte .chr file are used; trailing padding is ignored.

Usage:
  python3 tools/sync_enemy_chr_to_banks.py [--quiet] [--strict-padding]

After running, rebuild the ROM (e.g. ./build_nes.sh).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

DISASM = Path(__file__).resolve().parent.parent

BANK07 = DISASM / "bank_07.dat"
BANK08 = DISASM / "bank_08.dat"
REGULAR = DISASM / "bin" / "enemy_chr" / "regular"

PAGE_SIZE = 0x0800
CHR_BANK_8K = 8192
PRG_BANK = 16384


def chr_path_for(page: int) -> Path:
    return REGULAR / f"enemy_chr_page_{page:02d}_8192pad.chr"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quiet", action="store_true", help="only print when banks changed")
    ap.add_argument(
        "--strict-padding",
        action="store_true",
        help=f"fail if any byte in bytes[{PAGE_SIZE}:{CHR_BANK_8K}] of a .chr file is non-zero",
    )
    args = ap.parse_args()

    if not BANK07.is_file() or not BANK08.is_file():
        print(f"missing {BANK07} or {BANK08}", file=sys.stderr)
        return 1

    b7 = bytearray(BANK07.read_bytes())
    b8 = bytearray(BANK08.read_bytes())
    if len(b7) != PRG_BANK or len(b8) != PRG_BANK:
        print("bank_07.dat / bank_08.dat must each be 16384 bytes", file=sys.stderr)
        return 1

    synced: list[str] = []
    skipped: list[str] = []
    dirty7 = False
    dirty8 = False

    for page in range(16):
        path = chr_path_for(page)
        if not path.is_file():
            skipped.append(f"page {page:02d} (no {path.name})")
            continue

        blob = path.read_bytes()
        if len(blob) != CHR_BANK_8K:
            print(f"{path}: expected {CHR_BANK_8K} bytes, got {len(blob)}", file=sys.stderr)
            return 1

        if args.strict_padding:
            pad = blob[PAGE_SIZE:CHR_BANK_8K]
            if any(pad):
                print(f"{path}: non-zero padding (use --strict-padding off or clear bytes {PAGE_SIZE}..8191)", file=sys.stderr)
                return 1

        new_slice = blob[:PAGE_SIZE]
        bank = b7 if page < 8 else b8
        off = (page & 7) * PAGE_SIZE
        if bank[off : off + PAGE_SIZE] == new_slice:
            skipped.append(f"page {page:02d} (unchanged)")
            continue

        bank[off : off + PAGE_SIZE] = new_slice
        synced.append(f"{page:02d}")
        if page < 8:
            dirty7 = True
        else:
            dirty8 = True

    if dirty7:
        BANK07.write_bytes(b7)
    if dirty8:
        BANK08.write_bytes(b8)

    if synced and (dirty7 or dirty8):
        print(f"Wrote {BANK07.name} / {BANK08.name}: patched pages {', '.join(synced)}")
    elif not args.quiet:
        print(f"No changes written to {BANK07.name} / {BANK08.name}")

    if skipped and not args.quiet:
        print(f"Skipped: {', '.join(skipped)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
