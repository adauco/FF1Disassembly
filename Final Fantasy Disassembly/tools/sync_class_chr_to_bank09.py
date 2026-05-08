#!/usr/bin/env python3
"""
Sync edited per-class CHR files (bin/class_battle_chr/class_##_*_8192pad.chr) into the assembler
input bin/bank_09_data.bin so ca65 picks up the edits at lut_BatSprCHR (CPU $9000 in PRG bank 9).

Each *_8192pad.chr is 8 KiB; only the first 512 bytes are used (vanilla per-class tile slice).
Mapping inside bank_09_data.bin:
  offset = 0x1000 + class_id * 512   (class_id 0..11)

Usage:
  python3 tools/sync_class_chr_to_bank09.py [--only CLS_FT,CLS_TH,...] [--quiet]

After running, rebuild: ./build_nes.sh (or bash build_mac.sh)

Classes 8–11 (MA, RW, WW, BW): CHR lives in bank_09.asm as .BYTE after bin/bank_09_data.bin — this script cannot patch them until that layout is refactored.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

DISASM = Path(__file__).resolve().parent.parent
CHR_DIR = DISASM / "bin" / "class_battle_chr"
BANK09_DATA = DISASM / "bin" / "bank_09_data.bin"
BAT_SPR_OFF = 0x1000
SLICE_SIZE = 512

CLASSES = [
    (0, "CLS_FT"),
    (1, "CLS_TH"),
    (2, "CLS_BB"),
    (3, "CLS_RM"),
    (4, "CLS_WM"),
    (5, "CLS_BM"),
    (6, "CLS_KN"),
    (7, "CLS_NJ"),
    (8, "CLS_MA"),
    (9, "CLS_RW"),
    (10, "CLS_WW"),
    (11, "CLS_BW"),
]


def chr_path_for(class_id: int, sym: str) -> Path:
    return CHR_DIR / f"class_{class_id:02d}_{sym}_8192pad.chr"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--only",
        default="",
        help="comma-separated CLS_* names to sync (default: all 12)",
    )
    ap.add_argument(
        "--quiet",
        action="store_true",
        help="only print when bank_09_data.bin changed (for build scripts)",
    )
    args = ap.parse_args()

    only = {s.strip().upper() for s in args.only.split(",") if s.strip()}
    if only:
        unknown = only - {sym for _, sym in CLASSES}
        if unknown:
            print(f"unknown class names: {sorted(unknown)}", file=sys.stderr)
            return 2

    if not BANK09_DATA.is_file():
        print(f"missing {BANK09_DATA}", file=sys.stderr)
        return 1
    blob = bytearray(BANK09_DATA.read_bytes())

    synced: list[str] = []
    skipped: list[str] = []
    out_of_bin: list[str] = []
    for cid, sym in CLASSES:
        if only and sym not in only:
            continue
        chr_file = chr_path_for(cid, sym)
        if not chr_file.is_file():
            skipped.append(f"{sym} (no {chr_file.name})")
            continue
        chr_bytes = chr_file.read_bytes()
        if len(chr_bytes) < SLICE_SIZE:
            print(f"{chr_file}: smaller than {SLICE_SIZE} bytes", file=sys.stderr)
            return 1
        slice_off = BAT_SPR_OFF + cid * SLICE_SIZE
        if slice_off + SLICE_SIZE > len(blob):
            out_of_bin.append(sym)
            continue
        new_slice = chr_bytes[:SLICE_SIZE]
        if blob[slice_off : slice_off + SLICE_SIZE] == new_slice:
            skipped.append(f"{sym} (unchanged)")
            continue
        blob[slice_off : slice_off + SLICE_SIZE] = new_slice
        synced.append(sym)

    if synced:
        BANK09_DATA.write_bytes(blob)
        print(f"Wrote {BANK09_DATA}: synced {len(synced)} classes → {', '.join(synced)}")
    elif not args.quiet:
        print(f"No changes written to {BANK09_DATA}")
    if skipped and not args.quiet:
        print(f"Skipped: {', '.join(skipped)}")
    if out_of_bin and not args.quiet:
        print(
            "Note: these classes are not inside bin/bank_09_data.bin (still .BYTE in bank_09.asm): "
            + ", ".join(out_of_bin),
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
