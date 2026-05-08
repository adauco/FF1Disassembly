#!/usr/bin/env python3
"""
Backup vanilla Fighter CHR once, then patch first 6 tiles (96 bytes) from ASCII pixel art.

Also patches bin/bank_09_data.bin @ offset 0x1000 (CPU $9000 / lut_BatSprCHR start) with the same
96 bytes so ca65-built ROM matches the edited tiles.

ASCII digits 0–3 map directly to 2bpp indices 0–3 (PPU colors from hero palette YAML).

Usage:
  python3 tools/patch_fighter_chr_art.py
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROWS_ASCII = """
0002222222220000
0022222222222000
0222222222222200
0222111111112200
0212333333321200
0212300030321200
0212333333321200
0222222222222200
0222322222232200
0222111111112200
0222111111112200
0222111111112200
0222111111112200
0223111111113200
0223111111113200
0222111111112200
0222111111112200
0222111111112200
0222111111112200
0222222222222200
0223333333332200
0023333333332000
0001111111110000
0000111111100000
""".strip().splitlines()

CH_TO_IDX = {"0": 0, "1": 1, "2": 2, "3": 3}

DISASM = Path(__file__).resolve().parent.parent
CHR_PATH = DISASM / "bin" / "class_battle_chr" / "class_00_CLS_FT_8192pad.chr"
BACKUP_PATH = CHR_PATH.with_suffix(".chr.vanilla.bak")
BANK09_DATA = DISASM / "bin" / "bank_09_data.bin"
# lut_BatSprCHR @ CPU $9000 → offset 0x1000 within PRG bank 9 / first INCBIN slice
BAT_SPR_OFF = 0x1000


def encode_tile(tile_px: list[list[int]]) -> bytes:
    plane0 = [0] * 8
    plane1 = [0] * 8
    for y in range(8):
        for x in range(8):
            c = tile_px[y][x]
            if c & 1:
                plane0[y] |= 1 << (7 - x)
            if c & 2:
                plane1[y] |= 1 << (7 - x)
    return bytes(plane0 + plane1)


def build_first_six_tiles() -> bytes:
    if len(ROWS_ASCII) != 24 or any(len(r) != 16 for r in ROWS_ASCII):
        raise ValueError("expected 24 rows of 16 chars")

    pix = [[0] * 16 for _ in range(24)]
    for y in range(24):
        for x in range(16):
            pix[y][x] = CH_TO_IDX[ROWS_ASCII[y][x]]

    tiles_order = [(0, 0), (8, 0), (0, 8), (8, 8), (0, 16), (8, 16)]
    out = bytearray()
    for tx, ty in tiles_order:
        block = [[pix[ty + y][tx + x] for x in range(8)] for y in range(8)]
        out.extend(encode_tile(block))
    return bytes(out)


def main() -> None:
    patch = build_first_six_tiles()
    if len(patch) != 96:
        raise SystemExit(f"internal error: patch len {len(patch)}")

    if not CHR_PATH.is_file():
        raise SystemExit(f"missing {CHR_PATH}")

    if not BACKUP_PATH.is_file():
        shutil.copy2(CHR_PATH, BACKUP_PATH)
        print(f"Backed up original → {BACKUP_PATH}")
    else:
        print(f"Backup already exists (skip): {BACKUP_PATH}")

    blob = bytearray(CHR_PATH.read_bytes())
    if len(blob) != 8192:
        raise SystemExit(f"unexpected CHR size {len(blob)}")
    blob[:96] = patch
    CHR_PATH.write_bytes(blob)
    print(f"Patched first 96 bytes (6 tiles) → {CHR_PATH}")

    if not BANK09_DATA.is_file():
        print(f"warning: {BANK09_DATA} missing — ROM slice not patched")
        return
    b9 = bytearray(BANK09_DATA.read_bytes())
    if BAT_SPR_OFF + len(patch) > len(b9):
        raise SystemExit(f"{BANK09_DATA}: too small for patch @ 0x{BAT_SPR_OFF:X}")
    b9[BAT_SPR_OFF : BAT_SPR_OFF + len(patch)] = patch
    BANK09_DATA.write_bytes(b9)
    print(f"Patched {len(patch)} bytes @ 0x{BAT_SPR_OFF:X} → {BANK09_DATA}")


if __name__ == "__main__":
    main()
