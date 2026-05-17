#!/usr/bin/env python3
"""
Populate data_files/*.yaml from ROM tables (bin extracts + FinalFantasy.nes prices).

Run from repo / anytime after building FinalFantasy.nes:
  python3 tools/export_data_yaml.py

Requires PyYAML (same venv as apply_classes_yaml.py).
"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("Install PyYAML: pip install -r tools/requirements.txt", file=sys.stderr)
    sys.exit(1)

DISASM = Path(__file__).resolve().parent.parent
BIN = DISASM / "bin"
NES = DISASM / "FinalFantasy.nes"
TBL = DISASM / "table_standard.tbl"

# --- addressing ---
TC_WEP_START = 0x1C
TC_ARM_START = 0x44
MG_START = 0xB0
LUT_ITEM_PTR = 0xB700
LUT_ENEMY_ATTACK_PTR = 0xB600  # enemy attack name strings (bank $0A)
LUT_ITEM_PRICES_CPU = 0xBC00
ENEMY_NAMES_CPU = 0x94E0

# Magic rows $40-$41 ($02 potions) match HEAL / PURE inventory items (IDs $19 / $1A).
POTION_ITEM_IDS = (0x19, 0x1A)

NUM_WEAPONS = 40
NUM_ARMOR = 40
NUM_SPELLS = 0x40
NUM_POTIONS = 0x02
NUM_ENEMY_ATTACKS = 0x1A
NUM_MAGIC_ROWS = NUM_SPELLS + NUM_POTIONS + NUM_ENEMY_ATTACKS  # 92

NUM_ENEMIES = 128
NUM_CONSUMABLES = TC_WEP_START  # items $00 .. $1B

# bin/0E_useitem_restores_hp.inc — USEITEM_LUT_* (item_ids 22–25)
SYM_USEITEM_RESTORES_HP = {
    "USEITEM_LUT_TENT": 22,
    "USEITEM_LUT_CABIN": 23,
    "USEITEM_LUT_HOUSE": 24,
    "USEITEM_LUT_HEAL": 25,
}
DEFAULT_USEITEM_RESTORES_HP = {22: 30, 23: 60, 24: 120, 25: 30}

PRG_BANK_SIZE = 16384
NES_HDR = 16
BANK_INDEX = {"0D": 13}


def load_tbl_decode(tbl_path: Path) -> dict[int, str]:
    dec: dict[int, str] = {}
    for line in tbl_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        k, v = line.split("=", 1)
        try:
            dec[int(k, 16)] = v
        except ValueError:
            continue
    return dec


def decode_string_tbl(raw: bytes, dec: dict[int, str]) -> str:
    parts: list[str] = []
    for b in raw:
        if b == 0:
            break
        parts.append(dec.get(b, f"<{b:02X}>"))
    return "".join(parts).rstrip()


def enemy_attack_name_from_bank_a(bank_a: bytes, attack_index: int, dec: dict[int, str]) -> str:
    """attack_index 0 .. NUM_ENEMY_ATTACKS-1 → lut_EnemyAttack ($B600)."""
    lut_base = LUT_ENEMY_ATTACK_PTR - 0x8000
    po = lut_base + attack_index * 2
    lo, hi = bank_a[po], bank_a[po + 1]
    ptr = lo | (hi << 8)
    off = ptr - 0x8000
    buf = bytearray()
    while bank_a[off] != 0:
        buf.append(bank_a[off])
        off += 1
        if len(buf) > 64:
            break
    return decode_string_tbl(bytes(buf), dec)


def item_name_from_bank_a(bank_a: bytes, item_id: int, dec: dict[int, str]) -> str:
    lut_base = LUT_ITEM_PTR - 0x8000
    x = (item_id * 2) & 0xFF
    po = lut_base + (0x100 + x if item_id >= 0x80 else x)
    lo, hi = bank_a[po], bank_a[po + 1]
    ptr = lo | (hi << 8)
    off = ptr - 0x8000
    buf = bytearray()
    while bank_a[off] != 0:
        buf.append(bank_a[off])
        off += 1
        if len(buf) > 64:
            break
    return decode_string_tbl(bytes(buf), dec)


def load_prices(nes_path: Path) -> list[int]:
    if not nes_path.is_file():
        raise FileNotFoundError(f"Need {nes_path.name} for shop prices (run build_mac.sh first).")
    nes = nes_path.read_bytes()
    bi = BANK_INDEX["0D"]
    chunk = nes[NES_HDR + bi * PRG_BANK_SIZE : NES_HDR + (bi + 1) * PRG_BANK_SIZE]
    off = LUT_ITEM_PRICES_CPU - 0x8000
    prices = chunk[off : off + 512]
    out = []
    for i in range(0, 512, 2):
        out.append(prices[i] | (prices[i + 1] << 8))
    return out


def enemy_name_from_bin(rawbin: bytes, enemy_id: int, dec: dict[int, str]) -> str:
    lo, hi = rawbin[enemy_id * 2], rawbin[enemy_id * 2 + 1]
    ptr = lo | (hi << 8)
    off = ptr - ENEMY_NAMES_CPU
    buf = bytearray()
    while off < len(rawbin) and rawbin[off] != 0:
        buf.append(rawbin[off])
        off += 1
        if len(buf) > 40:
            break
    return decode_string_tbl(bytes(buf), dec)


def u16_le(data: bytes, off: int) -> int:
    return data[off] | (data[off + 1] << 8)


def export_all() -> None:
    dec = load_tbl_decode(TBL)
    bank_a = (DISASM / "bank_0A.dat").read_bytes()
    prices = load_prices(NES)

    weapon_bin = (BIN / "0C_8000_weapondata.bin").read_bytes()
    armor_bin = (BIN / "0C_8140_armordata.bin").read_bytes()
    magic_bin = (BIN / "0C_81E0_magicdata.bin").read_bytes()
    enemy_bin = (BIN / "0C_8520_enemydata.bin").read_bytes()
    enemy_names_bin = (BIN / "0B_94E0_enemynames.bin").read_bytes()

    weapons: list[dict] = []
    for i in range(NUM_WEAPONS):
        row = weapon_bin[i * 8 : (i + 1) * 8]
        item_id = TC_WEP_START + i
        weapons.append(
            {
                "index": i,
                "item_id": item_id,
                "name": item_name_from_bank_a(bank_a, item_id, dec),
                "price_gold": prices[item_id],
                "hit_rate": row[0],
                "damage": row[1],
                "critical_rate": row[2],
                "spell_cast": row[3],
                "element": row[4],
                "category_effectiveness": row[5],
                "graphic": row[6],
                "palette": row[7],
            }
        )

    armor_list: list[dict] = []
    for i in range(NUM_ARMOR):
        row = armor_bin[i * 4 : (i + 1) * 4]
        item_id = TC_ARM_START + i
        armor_list.append(
            {
                "index": i,
                "item_id": item_id,
                "name": item_name_from_bank_a(bank_a, item_id, dec),
                "price_gold": prices[item_id],
                "evade_penalty": row[0],
                "absorb_boost": row[1],
                "elemental_defense": row[2],
                "spell_cast": row[3],
            }
        )

    spells: list[dict] = []
    for i in range(NUM_SPELLS):
        row = magic_bin[i * 8 : (i + 1) * 8]
        item_id = MG_START + i
        spells.append(
            {
                "index": i,
                "item_id": item_id,
                "name": item_name_from_bank_a(bank_a, item_id, dec),
                "price_gold": prices[item_id],
                "hit_rate": row[0],
                "effectivity": row[1],
                "element": row[2],
                "target": row[3],
                "effect": row[4],
                "graphic": row[5],
                "palette": row[6],
                "unused": row[7],
            }
        )

    potions: list[dict] = []
    base_p = NUM_SPELLS * 8
    for i in range(NUM_POTIONS):
        row = magic_bin[base_p + i * 8 : base_p + (i + 1) * 8]
        mi = NUM_SPELLS + i
        shop_item_id = POTION_ITEM_IDS[i]
        entry = {
            "magic_row": mi,
            "index_in_potions": i,
            "shop_item_id": shop_item_id,
            "hit_rate": row[0],
            "effectivity": row[1],
            "element": row[2],
            "target": row[3],
            "effect": row[4],
            "graphic": row[5],
            "palette": row[6],
            "unused": row[7],
        }
        # Names + shop prices for inventory items $00–$1B are exported in consumables.yaml only.
        if shop_item_id >= NUM_CONSUMABLES:
            entry["name"] = item_name_from_bank_a(bank_a, shop_item_id, dec)
            entry["price_gold"] = prices[shop_item_id]
        potions.append(entry)

    enemy_attacks: list[dict] = []
    base_e = base_p + NUM_POTIONS * 8
    for i in range(NUM_ENEMY_ATTACKS):
        row = magic_bin[base_e + i * 8 : base_e + (i + 1) * 8]
        mi = NUM_SPELLS + NUM_POTIONS + i
        price_idx = (MG_START + mi) & 0xFF
        enemy_attacks.append(
            {
                "magic_row": mi,
                "attack_index": i,
                "name": enemy_attack_name_from_bank_a(bank_a, i, dec),
                "price_gold": prices[price_idx],
                "hit_rate": row[0],
                "effectivity": row[1],
                "element": row[2],
                "target": row[3],
                "effect": row[4],
                "graphic": row[5],
                "palette": row[6],
                "unused": row[7],
            }
        )

    enemies: list[dict] = []
    for eid in range(NUM_ENEMIES):
        base = eid * 20
        row = enemy_bin[base : base + 20]
        enemies.append(
            {
                "id": eid,
                "name": enemy_name_from_bin(enemy_names_bin, eid, dec),
                "exp": u16_le(row, 0),
                "gp": u16_le(row, 2),
                "hp_max": u16_le(row, 4),
                "morale": row[6],
                "ai": row[7],
                "evade": row[8],
                "absorb": row[9],
                "num_hits": row[10],
                "hit_rate": row[11],
                "damage": row[12],
                "crit_rate": row[13],
                "unknown_e": row[14],
                "attack_ailment": row[15],
                "category": row[16],
                "mag_def": row[17],
                "elem_weak": row[18],
                "elem_resist": row[19],
            }
        )

    hp_inc = BIN / "0E_useitem_restores_hp.inc"
    restores_by_id = dict(DEFAULT_USEITEM_RESTORES_HP)
    if hp_inc.exists():
        for raw in hp_inc.read_text(encoding="utf-8").splitlines():
            line = raw.split(";", 1)[0].strip()
            if "=" not in line:
                continue
            left, _, right = line.partition("=")
            sym = left.strip()
            iid = SYM_USEITEM_RESTORES_HP.get(sym)
            if iid is None:
                continue
            try:
                restores_by_id[iid] = int(right.strip(), 0)
            except ValueError:
                continue

    consumables: list[dict] = []
    for item_id in range(NUM_CONSUMABLES):
        row: dict = {
            "item_id": item_id,
            "name": item_name_from_bank_a(bank_a, item_id, dec),
            "price_gold": prices[item_id],
        }
        if item_id in restores_by_id:
            row["restores_hp"] = restores_by_id[item_id]
        consumables.append(row)

    def dump(path: Path, header: str, payload: dict) -> None:
        text = header.rstrip() + "\n\n"
        text += yaml.safe_dump(
            payload,
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        )
        path.write_text(text, encoding="utf-8")

    df = DISASM / "data_files"

    dump(
        df / "equipment.yaml",
        """# Equipment — exported from bin/0C_8000_weapondata.bin, bin/0C_8140_armordata.bin,
# names + prices from bank_0A.dat / lut_ItemPrices (FinalFantasy.nes PRG bank $0D @ $BC00).
#
# weapon fields (8 bytes): hit_rate, damage, critical_rate, spell_cast, element,
#   category_effectiveness, graphic, palette  (see bank_0C.asm lut_WeaponData).
# armor fields (4 bytes): evade_penalty, absorb_boost, elemental_defense, spell_cast.
#
# item_id: weapon = $1C + index; armor = $44 + index.
# Decimal values match ROM bytes (0–255) unless noted (price_gold is 16-bit).
""",
        {"weapons": weapons, "armor": armor_list},
    )

    dump(
        df / "magic.yaml",
        """# Magic — exported from bin/0C_81E0_magicdata.bin (bank_0C lut_MagicData).
#
# Layout: 8 bytes per row × ($40 spells + $02 potions + $1A enemy attacks) = $2E0 bytes.
# Field names match MAGDATA_* in Constants.inc + bank_0C.asm comments.
#
# spells: item_id = MG_START ($B0 = 176) + spell index (0..63). Names/prices from item table.
# potions: same 8-byte magic rows $40-$41; shop_item_id $19/$1A (HEAL/PURE). Name + price_gold are in consumables.yaml only.
# enemy_attacks: rows after spells+potions; names from lut_EnemyAttack ($B600), not the class-name block at $F0+.
""",
        {"spells": spells, "potions": potions, "enemy_attacks": enemy_attacks},
    )

    dump(
        df / "enemies.yaml",
        """# Enemies — stats from bin/0C_8520_enemydata.bin ($80 enemies × $14 bytes).
# Names from bin/0B_94E0_enemynames.bin (pointer table + strings @ CPU $94E0).
#
# See ENROMSTAT_* in Constants.inc for byte meanings. exp / gp / hp_max are little-endian words.
""",
        {"enemies": enemies},
    )

    dump(
        df / "consumables.yaml",
        """# Consumables — non-weapon/armor item IDs $00 .. $1B (28 entries before TCITYPE_WEPSTART).
# Names + prices from bank_0A / lut_ItemPrices (same as equipment export).
#
# restores_hp (item_ids 22–25): from bin/0E_useitem_restores_hp.inc (USEITEM_LUT_*).
#   Party-wide for TENT/CABIN/HOUSE; single target for HEAL potion.
#
# Includes keys, tents, herbs, etc. as unified by the original item table.
""",
        {"items": consumables},
    )

    print(f"Wrote {df / 'equipment.yaml'}")
    print(f"Wrote {df / 'magic.yaml'}")
    print(f"Wrote {df / 'enemies.yaml'}")
    print(f"Wrote {df / 'consumables.yaml'}")


if __name__ == "__main__":
    export_all()
