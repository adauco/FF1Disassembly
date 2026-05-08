#!/usr/bin/env python3
"""
Encode/decode NPC field dialogue strings (bank $0A, DrawDialogueString).

Uses the same DTE tables and table_standard.tbl tile encoding as apply_dialog_yaml.intro_story.
Plaintext convention: \\n\\n = paragraph ($01), single \\n = line ($05), matching encode_intro_from_plain.
"""

from __future__ import annotations

from pathlib import Path

import apply_data_yaml as ady
from apply_dialog_yaml import (
    build_dte_pair_to_code,
    decode_intro_blob,
    dp_encode_tile_run,
    load_decode_byte_to_str,
    parse_asm_dte_tables,
)

# Pointer table at CPU $8000 (file offset 0); strings packed from $8200.
DIALOGUE_PTR_COUNT = 256
DIALOGUE_PTR_TABLE_BYTES = DIALOGUE_PTR_COUNT * 2
DIALOGUE_CPU_BASE = 0x8000
DIALOGUE_TEXT_CPU_START = 0x8200
DIALOGUE_TEXT_FILE_START = DIALOGUE_TEXT_CPU_START - DIALOGUE_CPU_BASE  # 0x200


def read_dialogue_ptrs(bank_a: bytes) -> list[int]:
    if len(bank_a) < DIALOGUE_PTR_TABLE_BYTES:
        raise ValueError("bank_0A.dat too small for dialogue pointer table")
    out: list[int] = []
    for i in range(DIALOGUE_PTR_COUNT):
        lo, hi = bank_a[i * 2], bank_a[i * 2 + 1]
        out.append(lo | (hi << 8))
    return out


def write_dialogue_ptrs(bank_a: bytearray, ptrs: list[int]) -> None:
    if len(ptrs) != DIALOGUE_PTR_COUNT:
        raise ValueError(f"expected {DIALOGUE_PTR_COUNT} pointers, got {len(ptrs)}")
    for i, cpu in enumerate(ptrs):
        if cpu < DIALOGUE_CPU_BASE or cpu > 0xFFFF:
            raise ValueError(f"dialogue pointer {i}: invalid CPU address {cpu:#06x}")
        bank_a[i * 2] = cpu & 0xFF
        bank_a[i * 2 + 1] = (cpu >> 8) & 0xFF


def dialogue_blob_exclusive_end(bank_a: bytes) -> int:
    """
    File offset (exclusive) after the last byte of the contiguous dialogue blob
    starting at DIALOGUE_TEXT_FILE_START. Vanilla packs 256 strings back-to-back.
    """
    ptrs = read_dialogue_ptrs(bank_a)
    max_end = DIALOGUE_TEXT_FILE_START
    base = DIALOGUE_CPU_BASE
    for i in range(DIALOGUE_PTR_COUNT):
        cpu = ptrs[i]
        off = cpu - base
        if off < DIALOGUE_TEXT_FILE_START or off >= len(bank_a):
            raise ValueError(f"dialogue id={i}: pointer {cpu:#06x} out of range")
        j = off
        while j < len(bank_a) and bank_a[j] != 0:
            j += 1
        if j >= len(bank_a):
            raise ValueError(f"dialogue id={i}: unterminated string")
        max_end = max(max_end, j + 1)
    return max_end


def encode_field_plain(text: str, enc: ady.TblEncoding, bank_0f: Path) -> bytes:
    """Multiline plaintext → DTE-compressed bytes ending with $00 (same rules as intro_story)."""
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
    return bytes(out)


def decode_field_blob(
    raw: bytes,
    dec: dict[int, str],
    dte2: bytes,
    dte1: bytes,
) -> str:
    """Single dialogue blob bytes → approximate plaintext (inverse of DTE + tbl)."""
    return decode_intro_blob(raw, dec, dte2, dte1)


def load_tbl_decode_for_dump(tbl_path: Path) -> dict[int, str]:
    return load_decode_byte_to_str(tbl_path)


def apply_packed_dialogue(
    bank_a: bytearray,
    blobs: list[bytes],
    exclusive_end: int,
) -> None:
    """
    Overwrite pointer table + dialogue region [DIALOGUE_TEXT_FILE_START, exclusive_end).
    blobs must be length 256; sum(len(b)) must equal exclusive_end - DIALOGUE_TEXT_FILE_START.
    """
    if len(blobs) != DIALOGUE_PTR_COUNT:
        raise ValueError(f"expected {DIALOGUE_PTR_COUNT} strings")
    total = sum(len(b) for b in blobs)
    region = exclusive_end - DIALOGUE_TEXT_FILE_START
    if total != region:
        raise ValueError(
            f"packed dialogue size {total} does not fill region {region} "
            f"(exclusive_end={exclusive_end:#x})"
        )
    cursor = DIALOGUE_TEXT_FILE_START
    ptrs: list[int] = []
    for blob in blobs:
        cpu = DIALOGUE_CPU_BASE + cursor
        ptrs.append(cpu)
        bank_a[cursor : cursor + len(blob)] = blob
        cursor += len(blob)
    write_dialogue_ptrs(bank_a, ptrs)
    if cursor != exclusive_end:
        raise ValueError("internal pack error: cursor mismatch")
