Enemy Battle CHR — regular folder

Each file is one Battle CHR page ($0800 bytes of tile data), zero-padded to 8192 bytes so common
CHR editors can open it as one bank. Edit only the first $0800 bytes (128 tiles × 16 bytes).

Pages 0–7 live in bank_07.dat; pages 8–15 live in bank_08.dat (see LoadBattleBGCHRPointers in bank_0F.asm).

After editing, run:
  python3 tools/sync_enemy_chr_to_banks.py

Then rebuild (e.g. ./build_nes.sh).

Fiend/Chaos boss tiles also appear under bin/enemy_chr/fiends_chaos/ (per-fiend CHR + TSA slices).
