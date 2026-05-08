#!/usr/bin/env python3
"""
Apply data_files/dialog/field_dialogue.yaml to bank_0A.dat (NPC dialogue region only).

Per string: if verbatim_hex is set, that blob is used; otherwise text is DTE-encoded
(same rules as intro_story in apply_dialog_yaml). Delete verbatim_hex to edit the line
from text only. Total packed size must match meta.dialogue_blob_exclusive_end_file_offset.

Does not touch item names ($B700+) or enemy attack LUT ($B600).

Usage:
  python3 tools/apply_field_dialogue.py [--yaml path/to/field_dialogue.yaml]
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

import apply_data_yaml as ady  # noqa: E402
from field_dialogue_codec import (  # noqa: E402
    DIALOGUE_PTR_COUNT,
    DIALOGUE_TEXT_FILE_START,
    apply_packed_dialogue,
    dialogue_blob_exclusive_end,
    encode_field_plain,
)


def apply_field_dialogue(disasm: Path, yaml_path: Path) -> None:
    bank_path = disasm / "bank_0A.dat"
    tbl_path = disasm / "table_standard.tbl"
    bank_0f = disasm / "bank_0F.asm"

    doc = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "strings" not in doc:
        raise ValueError("YAML must contain a top-level 'strings' mapping")

    meta = doc.get("meta") or {}
    exclusive_end = meta.get("dialogue_blob_exclusive_end_file_offset")
    if exclusive_end is None:
        raw_pre = bank_path.read_bytes()
        exclusive_end = dialogue_blob_exclusive_end(raw_pre)
        print(
            "apply_field_dialogue: meta.dialogue_blob_exclusive_end_file_offset missing; "
            f"using {exclusive_end:#x} from current bank_0A.dat",
            file=sys.stderr,
        )
    exclusive_end = int(exclusive_end)
    region_bytes = exclusive_end - DIALOGUE_TEXT_FILE_START
    if region_bytes < 0:
        raise ValueError("invalid dialogue_blob_exclusive_end_file_offset")

    enc = ady.load_tbl_encoding(tbl_path)
    strings = doc["strings"]
    by_id: dict[int, tuple[str, dict]] = {}
    for key, entry in strings.items():
        if not isinstance(entry, dict):
            raise ValueError(f"strings.{key}: expected a mapping with id and text")
        dlg_id = entry.get("id")
        if dlg_id is None:
            raise ValueError(f"strings.{key}: missing id")
        dlg_id = int(dlg_id)
        if dlg_id < 0 or dlg_id >= DIALOGUE_PTR_COUNT:
            raise ValueError(f"strings.{key}: id must be 0-{DIALOGUE_PTR_COUNT - 1}")
        if dlg_id in by_id:
            raise ValueError(f"duplicate dialogue id {dlg_id}: {by_id[dlg_id][0]!r} and {key!r}")
        by_id[dlg_id] = (key, entry)

    missing = [i for i in range(DIALOGUE_PTR_COUNT) if i not in by_id]
    if missing:
        raise ValueError(f"missing dialogue ids: {missing[:20]}{'...' if len(missing) > 20 else ''}")

    blobs: list[bytes] = []
    total = 0
    for dlg_id in range(DIALOGUE_PTR_COUNT):
        key, entry = by_id[dlg_id]
        vh = entry.get("verbatim_hex")
        if isinstance(vh, str) and vh.strip():
            blob = bytes.fromhex(vh.replace(" ", "").replace("\n", ""))
            if len(blob) < 1 or blob[-1] != 0:
                raise ValueError(f"strings.{key}: verbatim_hex must end with 00")
        else:
            text = entry.get("text")
            if text is None:
                raise ValueError(
                    f"strings.{key}: need verbatim_hex or text (omit verbatim_hex to pack from text)"
                )
            if not isinstance(text, str):
                raise ValueError(f"strings.{key}: text must be a string")
            blob = encode_field_plain(text, enc, bank_0f)
        blobs.append(blob)
        total += len(blob)

    if total != region_bytes:
        raise ValueError(
            f"encoded dialogue is {total} bytes but bank region allows {region_bytes} "
            f"(exclusive_end={exclusive_end:#x}). Shorten text or restore meta offset after resize."
        )

    bank_a = bytearray(bank_path.read_bytes())
    apply_packed_dialogue(bank_a, blobs, exclusive_end)

    new_end = dialogue_blob_exclusive_end(bytes(bank_a))
    if new_end != exclusive_end:
        raise ValueError(f"internal error: packed end {new_end:#x} != meta {exclusive_end:#x}")

    if bytes(bank_a) != bank_path.read_bytes():
        bank_path.write_bytes(bank_a)
        print(f"apply_field_dialogue: updated {bank_path}")
    else:
        print(f"apply_field_dialogue: {bank_path} unchanged")


def main() -> None:
    ap = argparse.ArgumentParser(description="Apply field_dialogue.yaml to bank_0A.dat")
    ap.add_argument("--yaml", type=Path, default=None, help="Path to field_dialogue.yaml")
    args = ap.parse_args()
    disasm = Path(__file__).resolve().parent.parent
    yaml_path = args.yaml or (disasm / "data_files" / "dialog" / "field_dialogue.yaml")
    if not yaml_path.is_file():
        print(f"Not found: {yaml_path}", file=sys.stderr)
        sys.exit(1)
    apply_field_dialogue(disasm, yaml_path)


if __name__ == "__main__":
    main()
