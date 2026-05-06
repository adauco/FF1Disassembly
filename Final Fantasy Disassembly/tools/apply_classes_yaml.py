#!/usr/bin/env python3
"""
Apply data_files/classes.yaml to the ROM data files:

1) bank_00.dat — lut_ClassStartingStats @ offset 0x3040 (CPU $B040).
   Optional `game:` — starting GP in lut_InitUnsramFirstPage (offset 0x301C, 3-byte LE) and
   default respond rate at offset 0x3FF0 (CPU $BFF0; 0–7 = title display 1–8).
2) bank_0A.dat — class display names (item IDs $F0–$FB), lut_ItemNamePtrTbl @ CPU $B700.

Class names use the same tile encoding as table_standard.tbl. Each name sits in a fixed
8-byte slot (7 tile bytes + $00); shorter names are padded with $FF like the vanilla ROM.

Usage:
  python3 tools/apply_classes_yaml.py [path/to/classes.yaml]

Requires PyYAML. Prefer the venv created by build_nes.sh (tools/.venv), or:
  pip install -r tools/requirements.txt
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import yaml
except ImportError as e:
    print("Missing PyYAML. Install with: pip install -r tools/requirements.txt", file=sys.stderr)
    raise SystemExit(1) from e

# --- bank 0: starting stats ---
TABLE_OFFSET = 0xB040 - 0x8000  # 0x3040
ROW_SIZE = 16
NUM_CLASSES = 12

# lut_InitUnsramFirstPage unsram+$1C .. +$1E (CPU $B01C file offset 0x301C)
STARTING_GOLD_OFFSET = 0x301C
# lut_DefaultRespondRate (CPU $BFF0); YAML uses title-screen values 1–8 → stored 0–7
DEFAULT_RESPOND_RATE_OFFSET = 0x3FF0
MAX_STARTING_GOLD = 999999

STAT_KEYS = (
    "starting_hp",
    "strength",
    "agility",
    "intelligence",
    "vitality",
    "luck",
    "damage",
    "hit_rate",
    "evade",
    "magic_defense",
)

# --- bank $0A: class title strings (indexed as item ID = class id + $F0) ---
LUT_ITEM_NAME_PTR_CPU = 0xB700
NAME_SLOT_BYTES = 8  # consecutive pointers are 8 bytes apart; byte 7 is always $00


def load_tbl_encode_map(tbl_path: Path) -> dict[str, int]:
    """Single-character tile values from table_standard.tbl → first hex wins for duplicates."""
    rev: dict[str, int] = {}
    for raw in tbl_path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip("\r\n")
        if not line.strip() or "=" not in line:
            continue
        key_s, val = line.split("=", 1)
        try:
            key = int(key_s.strip(), 16)
        except ValueError:
            continue
        if len(val) != 1:
            continue
        ch = val
        if ch not in rev:
            rev[ch] = key
    return rev


def encode_class_name(name: str, enc: dict[str, int]) -> bytes:
    """Return exactly NAME_SLOT_BYTES bytes: up to 7 tiles, $FF pad, trailing $00."""
    name = name.strip()
    if not name:
        raise ValueError("class name is empty")
    tiles: list[int] = []
    for ch in name:
        if ch not in enc:
            raise ValueError(
                f"Cannot encode character {ch!r} in class name {name!r} — not in table_standard.tbl (single-char entries)"
            )
        tiles.append(enc[ch])
    if len(tiles) > 7:
        raise ValueError(
            f"name {name!r} encodes to {len(tiles)} tile bytes; maximum is 7 "
            f"(slot is {NAME_SLOT_BYTES} bytes including the terminator)"
        )
    while len(tiles) < 7:
        tiles.append(0xFF)
    return bytes(tiles + [0x00])


def item_name_pointer_offset(item_id: int) -> int:
    """File offset within bank_0A.dat of the lo/hi pointer for this item ID."""
    lut_base = LUT_ITEM_NAME_PTR_CPU - 0x8000  # 0x3700
    x = (item_id * 2) & 0xFF
    return lut_base + (0x100 + x if item_id >= 0x80 else x)


def string_data_offset(bank_0a: bytes, item_id: int) -> int:
    """File offset of the null-terminated name blob for this item ID."""
    po = item_name_pointer_offset(item_id)
    lo = bank_0a[po]
    hi = bank_0a[po + 1]
    ptr = lo | (hi << 8)
    return ptr - 0x8000


def _byte(name: str, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name}: expected integer, got {value!r}")
    if value < 0 or value > 255:
        raise ValueError(f"{name}: must be 0..255, got {value}")
    return value


def pack_gold_le24(n: int) -> bytes:
    if not isinstance(n, int) or n < 0 or n > MAX_STARTING_GOLD:
        raise ValueError(f"starting_gold: must be integer 0..{MAX_STARTING_GOLD}, got {n!r}")
    return bytes([n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF])


def patch_bank00_game_settings(disasm_root: Path, game: dict) -> bool:
    """Patch starting gold and default respond rate in bank_00.dat. Caller validates game is a dict."""
    sg = game.get("starting_gold", 400)
    rr_ui = game.get("default_response_rate", 8)
    if not isinstance(sg, int):
        raise ValueError(f"game.starting_gold: expected integer, got {sg!r}")
    if not isinstance(rr_ui, int):
        raise ValueError(f"game.default_response_rate: expected integer, got {rr_ui!r}")
    new_gold = pack_gold_le24(sg)
    if rr_ui < 1 or rr_ui > 8:
        raise ValueError(f"game.default_response_rate: must be 1..8 (title screen), got {rr_ui}")
    new_rr = rr_ui - 1

    bank00 = disasm_root / "bank_00.dat"
    blob = bytearray(bank00.read_bytes())
    need = max(STARTING_GOLD_OFFSET + 3, DEFAULT_RESPOND_RATE_OFFSET + 1)
    if len(blob) < need:
        raise ValueError(f"{bank00.name} too short ({len(blob)} bytes); need at least {need}")

    changed = False
    lo = STARTING_GOLD_OFFSET
    old_gold = bytes(blob[lo : lo + 3])
    if old_gold != new_gold:
        blob[lo : lo + 3] = new_gold
        changed = True
        print(
            f"apply_classes_yaml: starting_gold {int.from_bytes(old_gold, 'little')}"
            f" → {sg} (bytes {old_gold.hex()} → {new_gold.hex()})"
        )

    old_rr = blob[DEFAULT_RESPOND_RATE_OFFSET]
    if old_rr != new_rr:
        blob[DEFAULT_RESPOND_RATE_OFFSET] = new_rr
        changed = True
        print(f"apply_classes_yaml: default_response_rate stored {old_rr} → {new_rr} (UI {rr_ui})")

    if changed:
        bank00.write_bytes(blob)
        print(f"  wrote game settings in {bank00}")
    return changed


def build_row(class_id: int, stats: dict) -> bytes:
    row = bytearray(ROW_SIZE)
    row[0] = class_id if class_id < 6 else 0
    row[1] = _byte("starting_hp", stats["starting_hp"])
    row[2] = _byte("strength", stats["strength"])
    row[3] = _byte("agility", stats["agility"])
    row[4] = _byte("intelligence", stats["intelligence"])
    row[5] = _byte("vitality", stats["vitality"])
    row[6] = _byte("luck", stats["luck"])
    row[7] = _byte("damage", stats["damage"])
    row[8] = _byte("hit_rate", stats["hit_rate"])
    row[9] = _byte("evade", stats["evade"])
    row[10] = _byte("magic_defense", stats["magic_defense"])
    return bytes(row)


def patch_bank00(disasm_root: Path, classes: list[dict]) -> bool:
    new_block = bytearray(NUM_CLASSES * ROW_SIZE)
    seen: set[int] = set()

    for entry in classes:
        cid = entry["id"]
        if not isinstance(cid, int) or cid < 0 or cid >= NUM_CLASSES:
            raise ValueError(f"Invalid id: {cid}")
        if cid in seen:
            raise ValueError(f"Duplicate id: {cid}")
        seen.add(cid)
        stats = entry.get("stats")
        if not isinstance(stats, dict):
            raise ValueError(f"Class {cid}: missing stats map")
        missing = [k for k in STAT_KEYS if k not in stats]
        if missing:
            raise ValueError(f"Class {cid}: missing stats keys: {missing}")
        new_block[cid * ROW_SIZE : (cid + 1) * ROW_SIZE] = build_row(cid, stats)

    if seen != set(range(NUM_CLASSES)):
        raise ValueError(f"Expected ids 0..{NUM_CLASSES - 1}, got {sorted(seen)}")

    bank00 = disasm_root / "bank_00.dat"
    blob = bytearray(bank00.read_bytes())
    need_len = TABLE_OFFSET + len(new_block)
    if len(blob) < need_len:
        raise ValueError(f"{bank00.name} too short ({len(blob)} bytes); need at least {need_len}")

    old_block = bytes(blob[TABLE_OFFSET : TABLE_OFFSET + len(new_block)])
    new_bytes = bytes(new_block)

    if old_block == new_bytes:
        return False

    labels = {entry["id"]: entry.get("name", "?") for entry in classes}
    print("apply_classes_yaml: patching lut_ClassStartingStats in bank_00.dat")
    for i in range(NUM_CLASSES):
        o = i * ROW_SIZE
        if old_block[o : o + ROW_SIZE] != new_bytes[o : o + ROW_SIZE]:
            print(f"  class {i} ({labels.get(i, '?')}):", old_block[o : o + ROW_SIZE].hex(), "→", new_bytes[o : o + ROW_SIZE].hex())

    blob[TABLE_OFFSET : TABLE_OFFSET + len(new_bytes)] = new_bytes
    bank00.write_bytes(blob)
    print(f"  wrote {bank00}")
    return True


def patch_bank0a_names(disasm_root: Path, classes: list[dict]) -> bool:
    tbl = disasm_root / "table_standard.tbl"
    enc = load_tbl_encode_map(tbl)

    bank_path = disasm_root / "bank_0A.dat"
    blob = bytearray(bank_path.read_bytes())

    changed = False
    labels = {}

    print_name_updates = []

    for entry in classes:
        cid = entry["id"]
        name = entry.get("name")
        if name is None or not isinstance(name, str):
            raise ValueError(f"Class {cid}: missing string name")
        labels[cid] = name

        item_id = 0xF0 + cid
        off = string_data_offset(bytes(blob), item_id)
        if off < 0 or off + NAME_SLOT_BYTES > len(blob):
            raise ValueError(f"class {cid}: name string offset {off:#x} out of range for {bank_path.name}")

        new_slot = encode_class_name(name, enc)
        old_slot = bytes(blob[off : off + NAME_SLOT_BYTES])
        if old_slot != new_slot:
            print_name_updates.append((cid, name, old_slot.hex(), new_slot.hex()))
            blob[off : off + NAME_SLOT_BYTES] = new_slot
            changed = True

    if changed:
        print("apply_classes_yaml: patching class names in bank_0A.dat (lut_ItemNamePtrTbl targets)")
        for cid, name, oh, nh in print_name_updates:
            print(f"  class {cid} ({name!r}): {oh} → {nh}")
        bank_path.write_bytes(blob)
        print(f"  wrote {bank_path}")

    return changed


def apply_yaml(disasm_root: Path, yaml_path: Path) -> None:
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    classes = data.get("classes")
    if not isinstance(classes, list) or len(classes) != NUM_CLASSES:
        raise ValueError(f"Expected exactly {NUM_CLASSES} entries in classes:")

    g = False
    game = data.get("game")
    if game is not None:
        if not isinstance(game, dict):
            raise ValueError("classes.yaml: `game` must be a mapping")
        g = patch_bank00_game_settings(disasm_root, game)

    s = patch_bank00(disasm_root, classes)
    n = patch_bank0a_names(disasm_root, classes)

    if not g and not s and not n:
        print("apply_classes_yaml: no changes (ROM data already matches YAML).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Patch bank_00.dat and bank_0A.dat from classes.yaml")
    parser.add_argument(
        "yaml_path",
        nargs="?",
        default=None,
        help="Path to classes.yaml (default: <disassembly>/data_files/classes.yaml)",
    )
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    disasm_root = script_dir.parent
    yaml_path = Path(args.yaml_path) if args.yaml_path else disasm_root / "data_files" / "classes.yaml"

    if not yaml_path.is_file():
        print(f"Not found: {yaml_path}", file=sys.stderr)
        raise SystemExit(1)

    apply_yaml(disasm_root, yaml_path)


if __name__ == "__main__":
    main()
