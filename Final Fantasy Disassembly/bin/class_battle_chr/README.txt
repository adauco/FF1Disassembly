Class battle/menu CHR (NES raw, 16 bytes per 8x8 tile)

Extracted from FinalFantasy.nes PRG bank slot 9 at CPU $9000 (lut_BatSprCHR).
512 bytes per class = 2 CHR rows (16 tiles); padded with zeros to one 8 KiB CHR bank per file.

Many editors only accept a full CHR bank — use *_8192pad.chr. Edit only the first 32 tiles in the bank
(the first 512 bytes).

Patching FF1: write those 512 bytes back into FinalFantasy.nes at the same slot as export:
  offset = 16 + 9*16384 + 0x1000 + class_id*512   (see tools/export_class_battle_chr.py).

Regenerate after rebuilding ROM:
  python3 tools/export_class_battle_chr.py

ROM slice (reference): nes_bytes[151568:157712]
