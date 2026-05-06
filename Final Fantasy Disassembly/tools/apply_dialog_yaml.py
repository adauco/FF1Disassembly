#!/usr/bin/env python3
"""
Apply data_files/dialog/*.yaml to ROM build inputs.

opening.yaml:
  intro_story_hex      — optional: 448 hex chars (= 224 bytes). If non-empty, written verbatim
                         (preserves vanilla DTE layout). Checked before intro_story.
  intro_story          — multiline plain text; \\n = line break ($05), \\n\\n = paragraph gap ($01).
                         Tiles use table_standard.tbl (+ @ icon tokens). Compressed with DTE using the
                         same lut_DTE tables as in-game text (minimal-byte encoding per line). Must fit
                         in 224 bytes total (including terminator $00; remainder padded with $00).

  title_screen.continue / new_game / respond_rate — short strings; padded with spaces if shorter than slot.

Patches:
  bin/0D_BF20_introtext.bin
  bin/0E_title_continue.bin, bin/0E_title_newgame.bin, bin/0E_title_respond_rate.bin

Usage:
  python3 tools/apply_dialog_yaml.py [--yaml path/to/opening.yaml]

Requires PyYAML. Invoke from build_nes.sh after apply_data_yaml.py.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("Missing PyYAML.", file=sys.stderr)
    sys.exit(1)

# Import tbl encoder from sibling module (expects cwd or path such that tools/ is importable)
_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import apply_data_yaml as ady  # noqa: E402

INTRO_BIN_SIZE = 224

# Bytes per title bin (= encoded tiles + trailing $00), padded with space tiles.
# BANK_0E must stay within MEM_0E ($4000); oversized bins overflow the linker.
# Sizes must match longest strings in opening.yaml title_screen (tile count + 1).
TITLE_SLOTS = {
    "continue": ("bin/0E_title_continue.bin", 10),
    "new_game": ("bin/0E_title_newgame.bin", 8),
    "respond_rate": ("bin/0E_title_respond_rate.bin", 10),
}


def parse_asm_dte_tables(bank_0f: Path) -> tuple[bytes, bytes]:
    """Read lut_DTE2 / lut_DTE1 from bank_0F.asm (all $xx bytes between labels)."""
    text = bank_0f.read_text(encoding="utf-8")

    def pull(start: str, stop: str) -> bytes:
        a = text.index(start) + len(start)
        b = text.index(stop, a)
        hex_bytes = re.findall(r"\$([0-9A-Fa-f]{2})", text[a:b])
        return bytes(int(h, 16) for h in hex_bytes)

    # Labels appear earlier as operands (e.g. LDA lut_DTE2); use defining lines only.
    dte2 = pull("lut_DTE2:\n", "lut_DTE1:\n")
    dte1 = pull("lut_DTE1:\n", "\n\n;;\n;;  ???")
    return dte2, dte1


def load_decode_byte_to_str(tbl_path: Path) -> dict[int, str]:
    """Single-byte tile → best display char (for dump); multi-char tbl values become full token."""
    m: dict[int, str] = {}
    for raw in tbl_path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip("\r\n")
        if not line.strip() or "=" not in line:
            continue
        key_s, val = line.split("=", 1)
        try:
            key = int(key_s.strip(), 16)
        except ValueError:
            continue
        if key not in m:
            m[key] = val
    return m


def decode_intro_blob(data: bytes, dec: dict[int, str], dte2: bytes, dte1: bytes) -> str:
    """Approximate inverse of DrawComplexString + tbl + DTE (for --dump-intro)."""
    parts: list[str] = []
    i = 0
    n = len(data)
    while i < n:
        b = data[i]
        if b == 0:
            break
        if b < 0x1A:
            if b == 0x01:
                parts.append("\n\n")
            elif b == 0x05:
                parts.append("\n")
            elif b == 0x02 and i + 1 < n:
                parts.append(f"[item:{data[i + 1]}]")
                i += 1
            else:
                parts.append("\n")
            i += 1
            continue
        if b < 0x7A:
            idx = b - 0x1A
            if idx < 0 or idx >= len(dte1) or idx >= len(dte2):
                parts.append(f"[{b:02x}]")
                i += 1
                continue
            c1 = dte1[idx]
            c2 = dte2[idx]
            parts.append(dec.get(c1, f"·{c1:02x}") + dec.get(c2, f"·{c2:02x}"))
            i += 1
            continue
        parts.append(dec.get(b, f"[{b:02x}]"))
        i += 1
    return "".join(parts).strip()


def build_dte_pair_to_code(dte2_asm: bytes, dte1_asm: bytes) -> dict[tuple[int, int], int]:
    """Map (lut_DTE1[i], lut_DTE2[i]) → single-byte DTE code ($1A–…)."""
    m: dict[tuple[int, int], int] = {}
    n = min(len(dte1_asm), len(dte2_asm))
    for idx in range(n):
        m[(dte1_asm[idx], dte2_asm[idx])] = idx + 0x1A
    return m


def dp_encode_tile_run(tiles: list[int], pair_to_code: dict[tuple[int, int], int]) -> list[int]:
    """
    Shortest byte encoding of a tile sequence: raw bytes (tile >= $7A) or one DTE byte per table pair.
    Tiles in $1A–$79 must appear only via DTE pairs (cannot be emitted alone).
    """
    n = len(tiles)
    inf = 10**9
    dp = [inf] * (n + 1)
    choice: list[tuple[str, int] | None] = [None] * (n + 1)
    dp[n] = 0
    for i in range(n - 1, -1, -1):
        b = tiles[i]
        if b >= 0x7A:
            c = 1 + dp[i + 1]
            if c <= dp[i]:
                dp[i] = c
                choice[i] = ("raw", 1)
        if i + 1 < n:
            pr = (tiles[i], tiles[i + 1])
            if pr in pair_to_code:
                c = 1 + dp[i + 2]
                if c < dp[i]:
                    dp[i] = c
                    choice[i] = ("dte", 2)
    if dp[0] >= inf:
        bad = []
        for j, t in enumerate(tiles):
            if t < 0x7A:
                bad.append(j)
        hint = f" (tiles < $7A at indices {bad[:8]!r} cannot be drawn without a valid DTE pair)" if bad else ""
        raise ValueError(
            "intro_story: cannot compress tile sequence with DTE tables (check spelling / table_standard.tbl)."
            + hint
        )
    out: list[int] = []
    i = 0
    while i < n:
        ch = choice[i]
        assert ch is not None
        if ch[0] == "raw":
            out.append(tiles[i])
            i += 1
        else:
            out.append(pair_to_code[(tiles[i], tiles[i + 1])])
            i += 2
    return out


def encode_intro_from_plain(text: str, enc: ady.TblEncoding, bank_0f: Path) -> bytes:
    dte2_asm, dte1_asm = parse_asm_dte_tables(bank_0f)
    pair_to_code = build_dte_pair_to_code(dte2_asm, dte1_asm)

    text = text.replace("\r\n", "\n").strip()
    paras = [p.strip() for p in text.split("\n\n")]
    paras = [p for p in paras if p]
    out: list[int] = []
    for pi, p in enumerate(paras):
        lines = [ln.strip() for ln in p.split("\n") if ln.strip()]
        if not lines:
            continue
        for li, line in enumerate(lines):
            tiles = ady.encode_tiles(line, enc)
            out.extend(dp_encode_tile_run(tiles, pair_to_code))
            if li < len(lines) - 1:
                out.append(0x05)
        if pi < len(paras) - 1:
            out.append(0x01)
    out.append(0x00)
    if len(out) > INTRO_BIN_SIZE:
        raise ValueError(
            f"intro_story encodes to {len(out)} bytes; maximum is {INTRO_BIN_SIZE}. "
            "Shorten text, tighten line breaks, or use intro_story_hex."
        )
    while len(out) < INTRO_BIN_SIZE:
        out.append(0x00)
    return bytes(out)


def encode_title_padded(label: str, s: str, enc: ady.TblEncoding, max_bytes: int) -> bytes:
    """Null-terminated string; total length must equal max_bytes (pad with space tiles)."""
    tiles = ady.encode_tiles(s, enc)
    body_max = max_bytes - 1
    if len(tiles) > body_max:
        raise ValueError(f"title_screen.{label}: encodes to {len(tiles)} tiles; max {body_max}")
    while len(tiles) < body_max:
        tiles.append(enc.singles.get(" ", 0xC1))
    tiles.append(0x00)
    return bytes(tiles)


def apply_opening(disasm: Path, yaml_path: Path) -> None:
    tbl = disasm / "table_standard.tbl"
    enc = ady.load_tbl_encoding(tbl)
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))

    intro_hex = (data.get("intro_story_hex") or "").strip()
    intro_bin = disasm / "bin" / "0D_BF20_introtext.bin"

    if intro_hex:
        raw = bytes.fromhex(intro_hex.replace(" ", "").replace("\n", ""))
        if len(raw) != INTRO_BIN_SIZE:
            raise ValueError(f"intro_story_hex must be {INTRO_BIN_SIZE * 2} hex digits ({INTRO_BIN_SIZE} bytes)")
        intro_bin.write_bytes(raw)
        print(f"apply_dialog_yaml: wrote {intro_bin} from intro_story_hex")
    elif data.get("intro_story") is not None:
        story = data["intro_story"]
        if story == "":
            print("apply_dialog_yaml: intro_story empty — skipping intro bin patch")
        elif isinstance(story, str):
            blob = encode_intro_from_plain(story, enc, disasm / "bank_0F.asm")
            old = intro_bin.read_bytes() if intro_bin.is_file() else b""
            intro_bin.write_bytes(blob)
            if blob != old:
                print(f"apply_dialog_yaml: wrote {intro_bin} ({INTRO_BIN_SIZE} bytes) from intro_story")
            else:
                print(f"apply_dialog_yaml: intro story unchanged ({intro_bin})")
        else:
            raise ValueError("intro_story must be a string (or null with intro_story_hex)")
    else:
        print("apply_dialog_yaml: no intro_story / intro_story_hex — skipping intro bin patch")

    ts = data.get("title_screen")
    if not isinstance(ts, dict):
        raise ValueError("title_screen must be a mapping")

    for key, (rel, max_b) in TITLE_SLOTS.items():
        if key not in ts:
            raise ValueError(f"title_screen.{key} is required")
        s = ts[key]
        if not isinstance(s, str):
            raise ValueError(f"title_screen.{key} must be a string")
        path = disasm / rel
        new_b = encode_title_padded(key, s, enc, max_b)
        old_b = path.read_bytes() if path.is_file() else b""
        path.write_bytes(new_b)
        if new_b != old_b:
            print(f"apply_dialog_yaml: wrote {path}")
        else:
            print(f"apply_dialog_yaml: title {key} unchanged")


def main() -> None:
    ap = argparse.ArgumentParser(description="Apply dialog YAML to bin fragments")
    ap.add_argument("--yaml", type=Path, default=None, help="Path to opening.yaml")
    ap.add_argument(
        "--dump-intro",
        action="store_true",
        help="Print decoded intro blob (approximate) and exit",
    )
    args = ap.parse_args()

    disasm = Path(__file__).resolve().parent.parent

    if args.dump_intro:
        intro_path = disasm / "bin" / "0D_BF20_introtext.bin"
        raw = intro_path.read_bytes()
        bank_0f = disasm / "bank_0F.asm"
        dte2, dte1 = parse_asm_dte_tables(bank_0f)
        dec = load_decode_byte_to_str(disasm / "table_standard.tbl")
        print(decode_intro_blob(raw, dec, dte2, dte1))
        return

    yaml_path = args.yaml or (disasm / "data_files" / "dialog" / "opening.yaml")
    if not yaml_path.is_file():
        print(f"Not found: {yaml_path}", file=sys.stderr)
        sys.exit(1)
    apply_opening(disasm, yaml_path)


if __name__ == "__main__":
    main()
