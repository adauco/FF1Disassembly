Enemy CHR — fiends and Chaos (boss-focused)

CHR tiles — four fiends ($0800 each, 8192-pad)
----------------------------------------------
Each fiend has its own CHR file (same layout as class_battle_chr):

  fiend_LICH_8192pad.chr     — Battle CHR page 13
  fiend_KARY_8192pad.chr     — page 13 (same tile bytes as LICH in vanilla)
  fiend_KRAKEN_8192pad.chr   — page 14
  fiend_TIAMAT_8192pad.chr   — page 14 (same tile bytes as KRAKEN in vanilla)

LICH/KARY share one CHR page in ROM; KRAKEN/TIAMAT share the other. Editing two fiends on the same page:
copy both edited files’ first $0800 bytes into the same regular/enemy_chr_page_## file, or they will
overwrite each other when syncing.

Chaos (still one file):

  chaos_chr_page_15_8192pad.chr — Battle CHR page 15

Sync workflow (CHR): sync_enemy_chr_to_banks.py reads ../regular/ only. After editing a fiend file,
copy its first $0800 bytes into the matching regular page:

  fiend_LICH_8192pad.chr  / fiend_KARY_8192pad.chr  → regular/enemy_chr_page_13_8192pad.chr
  fiend_KRAKEN_8192pad.chr / fiend_TIAMAT_8192pad.chr → regular/enemy_chr_page_14_8192pad.chr
  chaos_chr_page_15_8192pad.chr → regular/enemy_chr_page_15_8192pad.chr

Then: python3 tools/sync_enemy_chr_to_banks.py

TSA — four fiends ($50 bytes each, NOT CHR format)
--------------------------------------------------
One slice per fiend (nametable + attributes for that portrait):

  fiend_KARY_tsa_0B.bin
  fiend_LICH_tsa_0B.bin
  fiend_KRAKEN_tsa_0B.bin
  fiend_TIAMAT_tsa_0B.bin

Concatenate in ROM order (KARY, LICH, KRAKEN, TIAMAT) to recreate bin/0B_92E0_fiendtsa.bin (320 bytes).

Chaos TSA:

  chaos_tsa_0B_9420.bin — 192 bytes; mirrors bin/0B_9420_chaostsa.bin (data_ChaosTSA).

8192 padding applies only to *.chr files; TSA .bin files use exact slice sizes ($50 or 192 bytes).
