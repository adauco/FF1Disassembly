#!/usr/bin/env python3
"""
Extract lut_BatSprCHR (CPU $9000, PRG bank $09): twelve 512-byte slices padded to 8 KiB CHR each.

Output:
  class_##_*_8192pad.chr — first 512 bytes are the class tiles; rest zero (editors that require one CHR bank)

Requires a built FinalFantasy.nes (same PRG bank order as build_mac.sh).

Usage:
  python3 tools/export_class_battle_chr.py
"""

from __future__ import annotations

from pathlib import Path

DISASM = Path(__file__).resolve().parent.parent
NES = DISASM / "FinalFantasy.nes"
OUT = DISASM / "bin" / "class_battle_chr"

NES_HDR = 16
PRG_BANK = 16384
PRG_BANK_SLOT = 9  # bank_09.bin in cat order
OFF_IN_BANK = 0x9000 - 0x8000  # lut_BatSprCHR

CHR_BANK_8K = 8192  # iNES CHR-RAM/ROM unit; many tools only accept this raw-CHR size

ROWS = [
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


def main() -> None:
    if not NES.is_file():
        raise SystemExit(f"Build ROM first; not found: {NES}")
    nes = NES.read_bytes()
    base = NES_HDR + PRG_BANK_SLOT * PRG_BANK + OFF_IN_BANK
    end = base + 12 * 512
    if len(nes) < end:
        raise SystemExit(f"ROM too short ({len(nes)} bytes); need at least {end}")

    blob = nes[base:end]
    OUT.mkdir(parents=True, exist_ok=True)

    for i, (_, sym) in enumerate(ROWS):
        chunk = blob[i * 512 : (i + 1) * 512]
        chr8 = chunk + bytes(CHR_BANK_8K - len(chunk))
        (OUT / f"class_{i:02d}_{sym}_8192pad.chr").write_bytes(chr8)

    readme = OUT / "README.txt"
    readme.write_text(
        """Class battle/menu CHR (NES raw, 16 bytes per 8x8 tile)

Extracted from FinalFantasy.nes PRG bank slot 9 at CPU $9000 (lut_BatSprCHR).
512 bytes per class = 2 CHR rows (16 tiles); padded with zeros to one 8 KiB CHR bank per file.

Many editors only accept a full CHR bank — use *_8192pad.chr. Edit only the first 32 tiles in the bank
(the first 512 bytes).

Patching FF1: write those 512 bytes back into FinalFantasy.nes at the same slot as export:
  offset = 16 + 9*16384 + 0x1000 + class_id*512   (see tools/export_class_battle_chr.py).

Regenerate after rebuilding ROM:
  python3 tools/export_class_battle_chr.py

ROM slice (reference): nes_bytes[%d:%d]
"""
        % (base, end),
        encoding="utf-8",
    )
    print(f"export_class_battle_chr: wrote {OUT}/ ({len(ROWS)}×8192pad.chr)")


if __name__ == "__main__":
    main()
