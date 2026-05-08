#!/usr/bin/env python3
"""
Export bank_0A.dat NPC dialogue (lut_DialoguePtrTbl) to data_files/dialog/field_dialogue.yaml.

Run from repo root or Final Fantasy Disassembly; requires tools/ on PYTHONPATH (same as other tools).

Usage:
  python3 tools/export_field_dialogue.py [--output path/to/field_dialogue.yaml]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("Missing PyYAML.", file=sys.stderr)
    sys.exit(1)

_DISASM = Path(__file__).resolve().parent.parent
if str(_DISASM / "tools") not in sys.path:
    sys.path.insert(0, str(_DISASM / "tools"))

from apply_dialog_yaml import parse_asm_dte_tables  # noqa: E402
from field_dialogue_codec import (  # noqa: E402
    DIALOGUE_CPU_BASE,
    DIALOGUE_PTR_COUNT,
    decode_field_blob,
    dialogue_blob_exclusive_end,
    load_tbl_decode_for_dump,
    read_dialogue_ptrs,
)


def export_yaml(disasm: Path, out_path: Path) -> None:
    bank_path = disasm / "bank_0A.dat"
    tbl_path = disasm / "table_standard.tbl"
    bank_0f = disasm / "bank_0F.asm"

    raw_bank = bank_path.read_bytes()
    exclusive_end = dialogue_blob_exclusive_end(raw_bank)
    ptrs = read_dialogue_ptrs(raw_bank)
    dte2, dte1 = parse_asm_dte_tables(bank_0f)
    dec = load_tbl_decode_for_dump(tbl_path)

    strings_block: dict[str, dict] = {}
    for dlg_id in range(DIALOGUE_PTR_COUNT):
        cpu = ptrs[dlg_id]
        off = cpu - DIALOGUE_CPU_BASE
        j = off
        while raw_bank[j] != 0:
            j += 1
        blob = raw_bank[off : j + 1]
        text = decode_field_blob(blob, dec, dte2, dte1)
        key = f"dlg_{dlg_id:03d}"
        strings_block[key] = {
            "id": dlg_id,
            "verbatim_hex": blob.hex(),
            "text": text,
        }

    doc = {
        "meta": {
            "bank": "0A",
            "description": "NPC field dialogue; keys are editable labels, id is the game string ID (0-255).",
            "dialogue_blob_exclusive_end_file_offset": exclusive_end,
            "encoding": "table_standard.tbl + DTE (bank_0F lut_DTE1/lut_DTE2); text uses \\n and \\n\\n like intro_story.",
            "pack_from": "hybrid",
            "pack_from_help": "apply uses verbatim_hex when present (lossless). Delete verbatim_hex on a line to pack only that string from text.",
        },
        "strings": strings_block,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        yaml.dump(doc, default_flow_style=False, allow_unicode=True, sort_keys=False, width=78),
        encoding="utf-8",
    )
    print(f"export_field_dialogue: wrote {out_path} ({DIALOGUE_PTR_COUNT} strings, end offset {exclusive_end:#x})")


def main() -> None:
    ap = argparse.ArgumentParser(description="Export bank $0A dialogue to YAML")
    ap.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output YAML path (default: data_files/dialog/field_dialogue.yaml)",
    )
    args = ap.parse_args()
    disasm = Path(__file__).resolve().parent.parent
    out_path = args.output or (disasm / "data_files" / "dialog" / "field_dialogue.yaml")
    export_yaml(disasm, out_path)


if __name__ == "__main__":
    main()
