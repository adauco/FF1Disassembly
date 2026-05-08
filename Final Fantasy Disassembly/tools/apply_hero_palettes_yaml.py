#!/usr/bin/env python3
"""
Apply data_files/hero_battle_menu_palettes.yaml before ca65:

1) bin/0F_battle_sprite_palettes.bin — 16 bytes (@BattleSpritePalettes): cool row, warm row,
   then two optional rows (cursor / UI).
2) bin/0F_class_bat_spr_palette.bin — 12 bytes: lutClassBatSprPalette (bank_0F) and lut_InBattleCharPaletteAssign
   (bank_0C) — same file, .INCBIN from both. $00 = cool row, $01 = warm row in @BattleSpritePalettes.
   Menus / mapman used the F table; battle was still using the C table until they were unified.
3) Optional: bank_00.dat @ offset 0x03A0 — 24 bytes (lut_MapmanPalettes, 12 classes × 2).
   Either two shared pairs (scheme_cool / scheme_warm, 2 bytes each) assigned per class using the
   same warm/cool LUT as battle, or explicit mapman_by_class (12 pairs). Mutually exclusive.

Usage:
  python3 tools/apply_hero_palettes_yaml.py [path/to/hero_battle_menu_palettes.yaml]

Requires PyYAML (tools/.venv from build_nes.sh).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError as e:
    print("Missing PyYAML. pip install -r tools/requirements.txt", file=sys.stderr)
    raise SystemExit(1) from e

DISASM = Path(__file__).resolve().parent.parent
DEFAULT_YAML = DISASM / "data_files" / "hero_battle_menu_palettes.yaml"
CLASSES_YAML = DISASM / "data_files" / "classes.yaml"

BIN_BATTLE = DISASM / "bin" / "0F_battle_sprite_palettes.bin"
BIN_CLASS_LUT = DISASM / "bin" / "0F_class_bat_spr_palette.bin"
BANK_00 = DISASM / "bank_00.dat"
MAPMAN_OFFSET = 0x03A0

REQUIRED_CLASS_CONSTANTS = (
    "CLS_FT",
    "CLS_TH",
    "CLS_BB",
    "CLS_RM",
    "CLS_WM",
    "CLS_BM",
    "CLS_KN",
    "CLS_NJ",
    "CLS_MA",
    "CLS_RW",
    "CLS_WW",
    "CLS_BW",
)


def load_class_constant_to_id(path: Path) -> dict[str, int]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    out: dict[str, int] = {}
    for row in data.get("classes", []):
        c = row.get("constant")
        i = row.get("id")
        if c is None or i is None:
            continue
        out[str(c)] = int(i)
    for name in REQUIRED_CLASS_CONSTANTS:
        if name not in out:
            raise ValueError(f"missing class constant {name!r} in {path}")
    return out


def parse_ppu_byte(raw: Any, *, context: str) -> int:
    if isinstance(raw, bool):
        raise ValueError(f"{context}: boolean not allowed")
    if isinstance(raw, int):
        v = raw
    else:
        s = str(raw).strip()
        if s.startswith("$"):
            v = int(s[1:], 16)
        elif s.lower().startswith("0x"):
            v = int(s, 0)
        else:
            v = int(s, 0)
    if v < 0 or v > 0xFF:
        raise ValueError(f"{context}: value {v!r} out of byte range")
    if v > 0x3F:
        raise ValueError(
            f"{context}: PPU palette indices should be 0x00–0x3F (got {v:#04x}); "
            "upper bits are not used as extra colors on the NES."
        )
    if (v & 0x0F) == 0x0D:
        print(f"warning: {context} uses {v:#04x} ($xD luma); some TVs mishandle this", file=sys.stderr)
    return v


def parse_scheme_token(raw: Any, *, context: str) -> int:
    if isinstance(raw, int):
        if raw not in (0, 1):
            raise ValueError(f"{context}: scheme byte must be 0 or 1 (got {raw})")
        return raw
    s = str(raw).strip().lower()
    if s in ("warm", "w", "$01", "1"):
        return 1
    if s in ("cool", "c", "$00", "0"):
        return 0
    raise ValueError(f"{context}: expected warm/cool or 0/1 (got {raw!r})")


def read_four(row: Any, *, label: str) -> list[int]:
    if not isinstance(row, (list, tuple)) or len(row) != 4:
        raise ValueError(f"{label}: need exactly 4 color bytes")
    return [parse_ppu_byte(x, context=f"{label}[{i}]") for i, x in enumerate(row)]


def read_two(row: Any, *, label: str) -> list[int]:
    if not isinstance(row, (list, tuple)) or len(row) != 2:
        raise ValueError(f"{label}: need exactly 2 color bytes")
    return [parse_ppu_byte(x, context=f"{label}[{i}]") for i, x in enumerate(row)]


def build_class_lut(
    doc: dict[str, Any],
    const_to_id: dict[str, int],
) -> bytes:
    lists = doc.get("class_scheme_lists")
    lut_map = doc.get("class_lut")
    if lists and lut_map:
        raise ValueError("use only one of class_scheme_lists or class_lut")
    if not lists and not lut_map:
        raise ValueError("need class_scheme_lists or class_lut")

    out = [0] * 12
    if lut_map:
        if not isinstance(lut_map, dict):
            raise ValueError("class_lut must be a mapping CLS_* → warm|cool")
        unknown = set(lut_map) - set(REQUIRED_CLASS_CONSTANTS)
        if unknown:
            raise ValueError(f"class_lut: unknown keys {sorted(unknown)}")
        for name in REQUIRED_CLASS_CONSTANTS:
            if name not in lut_map:
                raise ValueError(f"class_lut: missing key {name}")
            out[const_to_id[name]] = parse_scheme_token(lut_map[name], context=f"class_lut[{name}]")
        return bytes(out)

    assert isinstance(lists, dict)
    sw = lists.get("scheme_warm")
    sc = lists.get("scheme_cool")
    if not isinstance(sw, (list, tuple)) or not isinstance(sc, (list, tuple)):
        raise ValueError("class_scheme_lists needs scheme_warm and scheme_cool lists")
    assigned: dict[int, str] = {}
    for item in sw:
        name = str(item)
        cid = const_to_id.get(name)
        if cid is None:
            raise ValueError(f"scheme_warm: unknown class constant {name!r}")
        if cid in assigned:
            raise ValueError(f"class {name} appears more than once across lists")
        assigned[cid] = name
        out[cid] = 1
    for item in sc:
        name = str(item)
        cid = const_to_id.get(name)
        if cid is None:
            raise ValueError(f"scheme_cool: unknown class constant {name!r}")
        if cid in assigned:
            raise ValueError(f"class {name} appears more than once across lists")
        assigned[cid] = name
        out[cid] = 0
    if len(assigned) != 12:
        missing = [REQUIRED_CLASS_CONSTANTS[i] for i in range(12) if i not in assigned]
        raise ValueError(
            "class_scheme_lists must list all 12 classes exactly once; missing: " + ", ".join(missing)
        )
    return bytes(out)


def build_battle_sprite_bin(doc: dict[str, Any]) -> bytes:
    bms = doc.get("battle_menu_sprite_palettes")
    if not isinstance(bms, dict):
        raise ValueError("missing battle_menu_sprite_palettes")

    cool = bms.get("scheme_cool") or {}
    warm = bms.get("scheme_warm") or {}
    if not isinstance(cool, dict) or not isinstance(warm, dict):
        raise ValueError("scheme_cool / scheme_warm must be mappings with colors: [...]")
    cool_c = read_four(cool.get("colors"), label="battle_menu_sprite_palettes.scheme_cool.colors")
    warm_c = read_four(warm.get("colors"), label="battle_menu_sprite_palettes.scheme_warm.colors")

    extra = bms.get("sprite_rows_cursor_ui")
    if extra is None:
        row2 = [0x0F, 0x30, 0x22, 0x12]
        row3 = [0x0F, 0x30, 0x10, 0x00]
    else:
        if not isinstance(extra, (list, tuple)) or len(extra) != 2:
            raise ValueError("sprite_rows_cursor_ui must be a list of two rows of 4 bytes each")
        row2 = read_four(extra[0], label="sprite_rows_cursor_ui[0]")
        row3 = read_four(extra[1], label="sprite_rows_cursor_ui[1]")

    return bytes(cool_c + warm_c + row2 + row3)


def build_mapman_patch(doc: dict[str, Any], lut: bytes) -> bytes | None:
    m = doc.get("mapman_field_palettes")
    if m is None:
        return None
    if m is False:
        return None
    if not isinstance(m, dict):
        raise ValueError("mapman_field_palettes must be a mapping or omitted")

    explicit = m.get("mapman_by_class")
    cool_blk = m.get("scheme_cool") if isinstance(m.get("scheme_cool"), dict) else {}
    warm_blk = m.get("scheme_warm") if isinstance(m.get("scheme_warm"), dict) else {}
    cool_colors = cool_blk.get("colors") if isinstance(cool_blk, dict) else None
    warm_colors = warm_blk.get("colors") if isinstance(warm_blk, dict) else None
    has_shared = cool_colors is not None or warm_colors is not None

    if explicit is not None and has_shared:
        raise ValueError(
            "mapman_field_palettes: use either mapman_by_class (12 pairs) "
            "OR scheme_cool.colors + scheme_warm.colors (2 bytes each), not both"
        )

    if explicit is not None:
        if not isinstance(explicit, (list, tuple)) or len(explicit) != 12:
            raise ValueError("mapman_by_class must be a list of exactly 12 [byte, byte] pairs")
        out = bytearray()
        for i, pair in enumerate(explicit):
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError(f"mapman_by_class[{i}]: need [ppu_byte, ppu_byte]")
            out.append(parse_ppu_byte(pair[0], context=f"mapman_by_class[{i}][0]"))
            out.append(parse_ppu_byte(pair[1], context=f"mapman_by_class[{i}][1]"))
        return bytes(out)

    if not has_shared:
        return None

    if cool_colors is None or warm_colors is None:
        raise ValueError(
            "mapman_field_palettes: scheme_cool.colors and scheme_warm.colors must both be set "
            "(2 PPU bytes each) when using shared mapman mode"
        )

    cool_pair = read_two(cool_colors, label="mapman_field_palettes.scheme_cool.colors")
    warm_pair = read_two(warm_colors, label="mapman_field_palettes.scheme_warm.colors")

    out = bytearray()
    for cid in range(12):
        row = warm_pair if lut[cid] == 1 else cool_pair
        out.extend(row)
    return bytes(out)


def main() -> None:
    ap = argparse.ArgumentParser(description="Apply hero battle/menu palette YAML to bin fragments.")
    ap.add_argument(
        "yaml_path",
        nargs="?",
        default=str(DEFAULT_YAML),
        help=f"path to hero YAML (default: {DEFAULT_YAML})",
    )
    args = ap.parse_args()
    ypath = Path(args.yaml_path)
    if not ypath.is_file():
        print(f"not found: {ypath}", file=sys.stderr)
        raise SystemExit(1)

    const_to_id = load_class_constant_to_id(CLASSES_YAML)
    doc = yaml.safe_load(ypath.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise SystemExit("root YAML must be a mapping")

    battle = build_battle_sprite_bin(doc)
    lut = build_class_lut(doc, const_to_id)

    BIN_BATTLE.parent.mkdir(parents=True, exist_ok=True)
    BIN_BATTLE.write_bytes(battle)
    BIN_CLASS_LUT.write_bytes(lut)
    print(f"wrote {BIN_BATTLE} ({len(battle)} bytes)")
    print(f"wrote {BIN_CLASS_LUT} ({len(lut)} bytes)")

    mp = build_mapman_patch(doc, lut)
    if mp is not None:
        blob = bytearray(BANK_00.read_bytes())
        if len(blob) < MAPMAN_OFFSET + len(mp):
            raise SystemExit(f"{BANK_00}: file too small for mapman patch")
        blob[MAPMAN_OFFSET : MAPMAN_OFFSET + len(mp)] = mp
        BANK_00.write_bytes(blob)
        print(f"patched {BANK_00} @ 0x{MAPMAN_OFFSET:04X} ({len(mp)} bytes mapman)")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, yaml.YAMLError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        raise SystemExit(1) from e
