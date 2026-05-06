#!/usr/bin/env python3
"""
Apply data_files/equipment.yaml, magis.yaml, enemies.yaml, consumables.yaml to ROM inputs.

Phase A (run before ca65/ld65): patch bin/ fragments included by bank_0B.asm / bank_0C.asm.
Phase B (run after ld65): patch 512-byte lut_ItemPrices inside bank_0D.bin @ file offset $3C00.

Optional: patch item display names in bank_0A.dat and enemy names in bin/0B_94E0_enemynames.bin
when the encoded string fits in the existing slot (same rules as export_data_yaml / vanilla layout).
Multi-character entries in table_standard.tbl (e.g. D9=@N, E1=@P) encode as a single icon tile;
YAML strings like Wooden@N are parsed left-to-right with longest token match first.

Usage:
  python3 tools/apply_data_yaml.py [--phase-b path/to/bank_0D.bin]

Default: phase A only. build_mac.sh passes --phase-b bank_0D.bin after linking.

Requires PyYAML (tools/.venv).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

try:
    import yaml
except ImportError:
    print("Missing PyYAML.", file=sys.stderr)
    sys.exit(1)

# --- layout constants (keep in sync with export_data_yaml.py) ---
DISASM = Path(__file__).resolve().parent.parent

TC_WEP_START = 0x1C
TC_ARM_START = 0x44
MG_START = 0xB0
NUM_WEAPONS = 40
NUM_ARMOR = 40
NUM_SPELLS = 0x40
NUM_POTIONS = 2
NUM_ENEMY_ATTACKS = 0x1A
NUM_MAGIC_ROWS = NUM_SPELLS + NUM_POTIONS + NUM_ENEMY_ATTACKS
NUM_ENEMIES = 128

LUT_ITEM_PTR_CPU = 0xB700
LUT_ITEM_PRICES_CPU = 0xBC00
LUT_ITEM_PRICES_OFF = LUT_ITEM_PRICES_CPU - 0x8000  # 0x3C00 within bank_0D.bin

LUT_ENEMY_ATTACK_PTR_CPU = 0xB600
ENEMY_NAMES_CPU = 0x94E0

POTION_SHOP_ITEM_IDS = (0x19, 0x1A)


class TblEncoding(NamedTuple):
    """Single-character tiles plus multi-char sequences (e.g. @N → one icon byte)."""

    singles: dict[str, int]
    multi_tokens: list[tuple[str, int]]  # longest strings first for greedy match


def load_tbl_encoding(tbl_path: Path) -> TblEncoding:
    """Parse table_standard.tbl: single-char mappings and multi-char tokens (first hex wins)."""
    singles: dict[str, int] = {}
    multi_first: dict[str, int] = {}
    for raw in tbl_path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip("\r\n")
        if not line.strip() or "=" not in line:
            continue
        key_s, val = line.split("=", 1)
        try:
            key = int(key_s.strip(), 16)
        except ValueError:
            continue
        # Do not strip val — lines like "C1= " map space (full-line strip would erase it).
        if len(val) == 1:
            if val not in singles:
                singles[val] = key
        elif len(val) >= 2:
            if val not in multi_first:
                multi_first[val] = key
    multi_tokens = sorted(multi_first.items(), key=lambda item: -len(item[0]))
    return TblEncoding(singles=singles, multi_tokens=multi_tokens)


def encode_tiles(name: str, enc: TblEncoding) -> list[int]:
    """Turn a display string into tile bytes (longest multi-char token match, then single chars)."""
    name = name.strip()
    tiles: list[int] = []
    i = 0
    n = len(name)
    while i < n:
        for token, key in enc.multi_tokens:
            if name.startswith(token, i):
                tiles.append(key)
                i += len(token)
                break
        else:
            ch = name[i]
            if ch not in enc.singles:
                raise ValueError(f"cannot encode character {ch!r} in {name!r}")
            tiles.append(enc.singles[ch])
            i += 1
    return tiles


def encode_string_to_slot(name: str, enc: TblEncoding, slot_bytes: int) -> bytes:
    """Encode name; pad with $FF; trailing $00; total length == slot_bytes."""
    tiles = encode_tiles(name, enc)
    if len(tiles) > slot_bytes - 1:
        raise ValueError(f"name {name!r}: need <= {slot_bytes - 1} tiles in slot of {slot_bytes} bytes")
    while len(tiles) < slot_bytes - 1:
        tiles.append(0xFF)
    return bytes(tiles + [0x00])


def _ptr_item_name(bank_a: bytes, item_id: int) -> int:
    lut_base = LUT_ITEM_PTR_CPU - 0x8000
    x = (item_id * 2) & 0xFF
    po = lut_base + (0x100 + x if item_id >= 0x80 else x)
    lo, hi = bank_a[po], bank_a[po + 1]
    return lo | (hi << 8)


def item_name_slot_len(bank_a: bytes, item_id: int) -> int:
    """Bytes available for item_id string including terminator (vanilla packed layout)."""
    p0 = _ptr_item_name(bank_a, item_id)
    p1 = _ptr_item_name(bank_a, (item_id + 1) & 0xFF)
    # When item_id == 255, avoid wrap — use bank end
    if item_id == 255:
        end_cpu = 0xC000
    else:
        end_cpu = p1
    return max(1, end_cpu - p0)


def patch_item_name_if_changed(
    bank_a: bytearray,
    item_id: int,
    new_name: str | None,
    enc: TblEncoding,
    label: str,
) -> bool:
    if new_name is None:
        return False
    slot = item_name_slot_len(bank_a, item_id)
    pcpu = _ptr_item_name(bank_a, item_id)
    off = pcpu - 0x8000
    try:
        new_bytes = encode_string_to_slot(new_name, enc, slot)
    except ValueError as ex:
        print(f"  skip {label} item_id={item_id:#x} name={new_name!r}: {ex}", file=sys.stderr)
        return False
    old = bytes(bank_a[off : off + len(new_bytes)])
    if old == new_bytes:
        return False
    bank_a[off : off + len(new_bytes)] = new_bytes
    print(f"  {label} item_id={item_id:#x}: name patch ({slot} byte slot)")
    return True


def enemy_ptr_cpu(rawbin: bytes, eid: int) -> int:
    lo, hi = rawbin[eid * 2], rawbin[eid * 2 + 1]
    return lo | (hi << 8)


def enemy_name_slot_len(rawbin: bytes, eid: int) -> int:
    p0 = enemy_ptr_cpu(rawbin, eid)
    fo0 = p0 - ENEMY_NAMES_CPU
    if eid < NUM_ENEMIES - 1:
        p1 = enemy_ptr_cpu(rawbin, eid + 1)
        return max(1, p1 - p0)
    return max(1, len(rawbin) - fo0)


def patch_enemy_name_if_changed(
    rawbin: bytearray,
    eid: int,
    new_name: str | None,
    enc: TblEncoding,
) -> bool:
    if new_name is None:
        return False
    slot = enemy_name_slot_len(rawbin, eid)
    pcpu = enemy_ptr_cpu(rawbin, eid)
    off = pcpu - ENEMY_NAMES_CPU
    try:
        new_bytes = encode_string_to_slot(new_name, enc, slot)
    except ValueError as ex:
        print(f"  skip enemy id={eid} name={new_name!r}: {ex}", file=sys.stderr)
        return False
    old = bytes(rawbin[off : off + len(new_bytes)])
    if old == new_bytes:
        return False
    rawbin[off : off + len(new_bytes)] = new_bytes
    print(f"  enemy id={eid}: name patch ({slot} byte slot)")
    return True


def _byte(v: object, field: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"{field}: expected int, got {v!r}")
    if v < 0 or v > 255:
        raise ValueError(f"{field}: must be 0..255, got {v}")
    return v


def _u16(v: object, field: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"{field}: expected int, got {v!r}")
    if v < 0 or v > 65535:
        raise ValueError(f"{field}: must be 0..65535, got {v}")
    return v


def collect_prices(data_files: Path) -> dict[int, int]:
    """Merge price_gold from all YAMLs; error if same item_id differs."""
    prices: dict[int, int] = {}

    def add(item_id: int, price: int, src: str) -> None:
        if item_id in prices and prices[item_id] != price:
            raise ValueError(
                f"Conflicting price for item_id {item_id}: {prices[item_id]} vs {price} ({src})"
            )
        prices[item_id] = price

    eq = yaml.safe_load((data_files / "equipment.yaml").read_text(encoding="utf-8"))
    for w in eq.get("weapons") or []:
        add(int(w["item_id"]), _u16(w["price_gold"], "price_gold"), "equipment.weapons")
    for a in eq.get("armor") or []:
        add(int(a["item_id"]), _u16(a["price_gold"], "price_gold"), "equipment.armor")

    mg = yaml.safe_load((data_files / "magis.yaml").read_text(encoding="utf-8"))
    for s in mg.get("spells") or []:
        add(int(s["item_id"]), _u16(s["price_gold"], "price_gold"), "magis.spells")
    for p in mg.get("potions") or []:
        add(int(p["shop_item_id"]), _u16(p["price_gold"], "price_gold"), "magis.potions")
    for e in mg.get("enemy_attacks") or []:
        mi = int(e["magic_row"])
        idx = (MG_START + mi) & 0xFF
        add(idx, _u16(e["price_gold"], "price_gold"), "magis.enemy_attacks")

    cons = yaml.safe_load((data_files / "consumables.yaml").read_text(encoding="utf-8"))
    for it in cons.get("items") or []:
        add(int(it["item_id"]), _u16(it["price_gold"], "price_gold"), "consumables.items")

    return prices


def patch_weapon_bin(path: Path, weapons: list[dict]) -> bool:
    if len(weapons) != NUM_WEAPONS:
        raise ValueError(f"weapons: expected {NUM_WEAPONS} entries, got {len(weapons)}")
    blob = bytearray(path.read_bytes())
    changed = False
    for w in weapons:
        i = int(w["index"])
        row = bytes(
            [
                _byte(w["hit_rate"], "hit_rate"),
                _byte(w["damage"], "damage"),
                _byte(w["critical_rate"], "critical_rate"),
                _byte(w["spell_cast"], "spell_cast"),
                _byte(w["element"], "element"),
                _byte(w["category_effectiveness"], "category_effectiveness"),
                _byte(w["graphic"], "graphic"),
                _byte(w["palette"], "palette"),
            ]
        )
        off = i * 8
        if blob[off : off + 8] != row:
            blob[off : off + 8] = row
            changed = True
    if changed:
        path.write_bytes(blob)
    return changed


def patch_armor_bin(path: Path, armor: list[dict]) -> bool:
    if len(armor) != NUM_ARMOR:
        raise ValueError(f"armor: expected {NUM_ARMOR} entries, got {len(armor)}")
    blob = bytearray(path.read_bytes())
    changed = False
    for a in armor:
        i = int(a["index"])
        row = bytes(
            [
                _byte(a["evade_penalty"], "evade_penalty"),
                _byte(a["absorb_boost"], "absorb_boost"),
                _byte(a["elemental_defense"], "elemental_defense"),
                _byte(a["spell_cast"], "spell_cast"),
            ]
        )
        off = i * 4
        if blob[off : off + 4] != row:
            blob[off : off + 4] = row
            changed = True
    if changed:
        path.write_bytes(blob)
    return changed


def patch_magic_bin(path: Path, spells: list, potions: list, enemy_attacks: list) -> bool:
    if len(spells) != NUM_SPELLS or len(potions) != NUM_POTIONS or len(enemy_attacks) != NUM_ENEMY_ATTACKS:
        raise ValueError("magis: wrong spell/potion/enemy_attacks count")
    blob = bytearray(path.read_bytes())
    changed = False

    def pack_row(d: dict) -> bytes:
        return bytes(
            [
                _byte(d["hit_rate"], "hit_rate"),
                _byte(d["effectivity"], "effectivity"),
                _byte(d["element"], "element"),
                _byte(d["target"], "target"),
                _byte(d["effect"], "effect"),
                _byte(d["graphic"], "graphic"),
                _byte(d["palette"], "palette"),
                _byte(d["unused"], "unused"),
            ]
        )

    for i, s in enumerate(spells):
        row = pack_row(s)
        off = i * 8
        if blob[off : off + 8] != row:
            blob[off : off + 8] = row
            changed = True
    base_p = NUM_SPELLS * 8
    for i, p in enumerate(potions):
        row = pack_row(p)
        off = base_p + i * 8
        if blob[off : off + 8] != row:
            blob[off : off + 8] = row
            changed = True
    base_e = base_p + NUM_POTIONS * 8
    for i, e in enumerate(enemy_attacks):
        row = pack_row(e)
        off = base_e + i * 8
        if blob[off : off + 8] != row:
            blob[off : off + 8] = row
            changed = True
    if changed:
        path.write_bytes(blob)
    return changed


def patch_enemy_stats_bin(path: Path, enemies: list[dict]) -> bool:
    if len(enemies) != NUM_ENEMIES:
        raise ValueError(f"enemies: expected {NUM_ENEMIES}, got {len(enemies)}")
    blob = bytearray(path.read_bytes())
    changed = False
    for e in enemies:
        eid = int(e["id"])
        base = eid * 20
        exp = _u16(e["exp"], "exp")
        gp = _u16(e["gp"], "gp")
        hp = _u16(e["hp_max"], "hp_max")
        row = bytearray(20)
        row[0] = exp & 0xFF
        row[1] = (exp >> 8) & 0xFF
        row[2] = gp & 0xFF
        row[3] = (gp >> 8) & 0xFF
        row[4] = hp & 0xFF
        row[5] = (hp >> 8) & 0xFF
        row[6] = _byte(e["morale"], "morale")
        row[7] = _byte(e["ai"], "ai")
        row[8] = _byte(e["evade"], "evade")
        row[9] = _byte(e["absorb"], "absorb")
        row[10] = _byte(e["num_hits"], "num_hits")
        row[11] = _byte(e["hit_rate"], "hit_rate")
        row[12] = _byte(e["damage"], "damage")
        row[13] = _byte(e["crit_rate"], "crit_rate")
        row[14] = _byte(e["unknown_e"], "unknown_e")
        row[15] = _byte(e["attack_ailment"], "attack_ailment")
        row[16] = _byte(e["category"], "category")
        row[17] = _byte(e["mag_def"], "mag_def")
        row[18] = _byte(e["elem_weak"], "elem_weak")
        row[19] = _byte(e["elem_resist"], "elem_resist")
        if blob[base : base + 20] != row:
            blob[base : base + 20] = row
            changed = True
    if changed:
        path.write_bytes(blob)
    return changed


def patch_bank0d_prices(path: Path, prices: dict[int, int]) -> bool:
    data = bytearray(path.read_bytes())
    if len(data) != 16384:
        raise ValueError(f"bank_0D.bin expected 16384 bytes, got {len(data)}")
    changed = False
    for item_id, price in prices.items():
        if item_id < 0 or item_id > 255:
            raise ValueError(f"item_id out of range: {item_id}")
        off = LUT_ITEM_PRICES_OFF + item_id * 2
        lo = price & 0xFF
        hi = (price >> 8) & 0xFF
        if data[off] != lo or data[off + 1] != hi:
            data[off] = lo
            data[off + 1] = hi
            changed = True
    if changed:
        path.write_bytes(data)
    return changed


def phase_a(disasm: Path, data_files: Path) -> None:
    enc = load_tbl_encoding(disasm / "table_standard.tbl")
    any_change = False
    b = disasm / "bin"

    eq = yaml.safe_load((data_files / "equipment.yaml").read_text(encoding="utf-8"))
    if patch_weapon_bin(b / "0C_8000_weapondata.bin", eq["weapons"]):
        print("apply_data_yaml: updated bin/0C_8000_weapondata.bin")
        any_change = True
    if patch_armor_bin(b / "0C_8140_armordata.bin", eq["armor"]):
        print("apply_data_yaml: updated bin/0C_8140_armordata.bin")
        any_change = True

    mg = yaml.safe_load((data_files / "magis.yaml").read_text(encoding="utf-8"))
    if patch_magic_bin(
        b / "0C_81E0_magicdata.bin",
        mg["spells"],
        mg["potions"],
        mg["enemy_attacks"],
    ):
        print("apply_data_yaml: updated bin/0C_81E0_magicdata.bin")
        any_change = True

    en = yaml.safe_load((data_files / "enemies.yaml").read_text(encoding="utf-8"))
    if patch_enemy_stats_bin(b / "0C_8520_enemydata.bin", en["enemies"]):
        print("apply_data_yaml: updated bin/0C_8520_enemydata.bin")
        any_change = True

    # --- names (best-effort) ---
    bank_a = bytearray((disasm / "bank_0A.dat").read_bytes())
    na = False
    for w in eq.get("weapons") or []:
        if patch_item_name_if_changed(bank_a, int(w["item_id"]), w.get("name"), enc, "weapon"):
            na = True
    for a in eq.get("armor") or []:
        if patch_item_name_if_changed(bank_a, int(a["item_id"]), a.get("name"), enc, "armor"):
            na = True
    for s in mg.get("spells") or []:
        if patch_item_name_if_changed(bank_a, int(s["item_id"]), s.get("name"), enc, "spell"):
            na = True
    for p in mg.get("potions") or []:
        if patch_item_name_if_changed(
            bank_a, int(p["shop_item_id"]), p.get("name"), enc, "potion"
        ):
            na = True
    # Enemy attack display names: lut_EnemyAttack ($B600)
    lut_ea = LUT_ENEMY_ATTACK_PTR_CPU - 0x8000
    for e in mg.get("enemy_attacks") or []:
        idx = int(e.get("attack_index", -1))
        if idx < 0 or idx >= NUM_ENEMY_ATTACKS:
            continue
        name = e.get("name")
        if name is None:
            continue
        p0 = bank_a[lut_ea + idx * 2] | (bank_a[lut_ea + idx * 2 + 1] << 8)
        if idx < NUM_ENEMY_ATTACKS - 1:
            p1 = bank_a[lut_ea + (idx + 1) * 2] | (bank_a[lut_ea + (idx + 1) * 2 + 1] << 8)
        else:
            p1 = p0 + 16
        atk_slot = max(1, p1 - p0)
        off = p0 - 0x8000
        try:
            new_b = encode_string_to_slot(name, enc, atk_slot)
        except ValueError as ex:
            print(f"  skip enemy_attack name idx={idx}: {ex}", file=sys.stderr)
            continue
        old = bytes(bank_a[off : off + len(new_b)])
        if old != new_b:
            bank_a[off : off + len(new_b)] = new_b
            na = True
            print(f"  enemy_attack attack_index={idx}: name patch ({atk_slot} byte slot)")

    cons = yaml.safe_load((data_files / "consumables.yaml").read_text(encoding="utf-8"))
    for it in cons.get("items") or []:
        if patch_item_name_if_changed(
            bank_a, int(it["item_id"]), it.get("name"), enc, "consumable"
        ):
            na = True

    if na:
        (disasm / "bank_0A.dat").write_bytes(bank_a)
        print("apply_data_yaml: updated bank_0A.dat (item/attack names)")
        any_change = True

    raw_en = bytearray((b / "0B_94E0_enemynames.bin").read_bytes())
    ne = False
    for e in en["enemies"]:
        if patch_enemy_name_if_changed(raw_en, int(e["id"]), e.get("name"), enc):
            ne = True
    if ne:
        (b / "0B_94E0_enemynames.bin").write_bytes(raw_en)
        print("apply_data_yaml: updated bin/0B_94E0_enemynames.bin")
        any_change = True

    if not any_change:
        print("apply_data_yaml (phase A): no changes needed for data YAML → bin/bank patches.")


def phase_b(disasm: Path, data_files: Path, bank_0d: Path) -> None:
    prices = collect_prices(data_files)
    if patch_bank0d_prices(bank_0d, prices):
        print(f"apply_data_yaml: patched lut_ItemPrices in {bank_0d}")
    else:
        print(f"apply_data_yaml (phase B): prices already match YAML in {bank_0d}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Apply data_files YAML to ROM build inputs")
    ap.add_argument(
        "--phase-b",
        metavar="BANK_0D_BIN",
        help="After ld65: patch lut_ItemPrices inside this bank_0D.bin",
    )
    ap.add_argument(
        "--disasm",
        type=Path,
        default=DISASM,
        help="Final Fantasy Disassembly directory",
    )
    ap.add_argument(
        "--data-files",
        type=Path,
        default=None,
        help="Directory with YAML files (default: DISASM/data_files)",
    )
    args = ap.parse_args()
    data_files = args.data_files or (args.disasm / "data_files")

    if args.phase_b:
        phase_b(args.disasm, data_files, Path(args.phase_b))
    else:
        phase_a(args.disasm, data_files)


if __name__ == "__main__":
    main()
