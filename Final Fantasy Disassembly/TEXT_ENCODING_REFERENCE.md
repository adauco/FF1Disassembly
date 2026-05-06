# FF1 text encoding (human reference)

This project stores display strings in **tile IDs** defined by `table_standard.tbl` (hex byte → character or token). Tools such as `tools/apply_data_yaml.py` encode YAML names using **single characters** plus **multi-character tokens** (matched longest-first), so strings like `Wooden@N` become normal letters plus **one** icon tile for `@N`.

The authoritative list is always the `.tbl` file; this document is for quick reading only.

---

## Digits

| Hex | Text |
|-----|------|
| $80–$89 | `0`–`9` |

## Letters (uppercase)

| Hex | Text |
|-----|------|
| $8A–$A3 | `A`–`Z` |

## Letters (lowercase)

| Hex | Text |
|-----|------|
| $A4–$BD | `a`–`z` |

## Punctuation and space

| Hex | Text |
|-----|------|
| $BE | `"` |
| $BF | `,` |
| $C0 | `.` |
| $C1 | space |
| $C2 | `-` |
| $C4 | `!` |
| $C5 | `?` |
| $FF | space (duplicate entry in table; encoder uses first-defined mapping for singles) |

---

## Icon tokens (two-character sequences → one tile)

In YAML or other sources, type the **two characters** exactly as shown (e.g. `@N`). They encode as a **single** byte, not two. In-game, each token is the **mini graphic** drawn beside the item name in shops, menus, and battle (weapon silhouette, shield, bottle, etc.). Names in `data_files/equipment.yaml` follow these conventions.

| Hex | Type this in YAML | What it represents |
|-----|-------------------|-------------------|
| $D4 | `@S` | **Sword** — blades such as Short Sword, Silver Sword, Dragon Sword |
| $D5 | `@H` | **Hammer** — war hammers (Iron Hammer, Thor Hammer, Silver Hammer) |
| $D6 | `@K` | **Knife** — daggers / small blades (Small Knife, Large Knife, Silver Knife) |
| $D7 | `@X` | **Axe** — axes (Hand Axe, Great Axe, Light Axe) |
| $D8 | `@F` | **Staff / rod / club** — staves and club-like weapons (e.g. Wooden Hammer, Power Staff, Heal Staff, Mage Staff; same tile family as vanilla UI) |
| $D9 | `@N` | **Shield (large)** — shields such as Iron Shield, Wooden Shield, Large Shield |
| $DA | `@A` | **Armor / mail** — metal body armor (Chain Mail, Iron Armor, Flame Armor, Dragon Armor, …) |
| $DB | `@s` | **Shield (small)** — small shields / bucklers (`Wooden@s`, `Iron@s`, …; note lowercase **`s`**) |
| $DC | `@h` | **Helmet / cap** — head armor (Wooden Cap, Iron Helmet, Silver Helmet, Heal Helm) |
| $DD | `@G` | **Gauntlets / gloves** — hand armor (Copper Gauntlets, Iron Gauntlets, Zeus Gauntlets) |
| $DE | `@B` | **Bracelet** — bracelets / arm bands (Copper Bracelet, Silver Bracelet, …) |
| $DF | `@T` | **Shirt / cloth body** — cloth armor (White Shirt, Black Shirt) |
| $E1 | `@P` | **Potion** — bottle icon for heal/pure/soft potions (`HEAL@P`, `PURE@P`, `SOFT@P`, …) |

There is **no** standalone `@` tile in this table; `@` must always appear as part of one of the tokens above.

---

## Enemy categories (bitmask)

Stored per enemy as **`category`** in `data_files/enemies.yaml` (byte **ENROMSTAT_CATEGORY** in ROM). Values are **decimal**, usually a sum of powers of two — combine bits with **bitwise OR** ($02|$08 → dragon+undead → decimal **10**).

Weapons use **`category_effectiveness`** in `equipment.yaml`: same bit meanings; when **(weapon bits ∧ enemy bits) ≠ 0**, battle code applies extra hit and damage vs that foe.

Definitions match **`Constants.inc`** (`CATEGORY_*`).

| Hex bit | Decimal | Name | Typical use |
|---------|---------|------|-------------|
| `$01` | 1 | **UNKNOWN** | Misc / generic flag |
| `$02` | 2 | **DRAGON** | Dragon-type monsters |
| `$04` | 4 | **GIANT** | Giant-type |
| `$08` | 8 | **UNDEAD** | Undead (relevant to healing/HARM-style logic) |
| `$10` | 16 | **WERE** | Were / lycanthrope-type |
| `$20` | 32 | **WATER** | Aquatic / water-associated |
| `$40` | 64 | **MAGE** | Mage / spellcaster-oriented |
| `$80` | 128 | **REGEN** | Regenerating enemies |

**Examples:** `category: 8` → undead only. `category: 145` → $91 → UNKNOWN \| WERE \| REGEN (1+16+128). Use the table above to decode any stored integer.

**Why `equipment.yaml` shows 65 or 136, not only 64 or 128:** The table lists **single-bit weights**. ROM/YAML store **one byte that can combine several bits** (logical OR). The decimal number is the **sum** of those weights — there is no error.

| `category_effectiveness` | Bits set | Meaning |
|--------------------------|---------|---------|
| 65 | 64 + 1 | **MAGE** \| **UNKNOWN** |
| 136 | 128 + 8 | **REGEN** \| **UNDEAD** |

Decode any value by subtracting the largest powers of two from the table until you reach zero, or convert to hex and read bits (`136` → `$88` → bits at `$80` and `$08`).

---

## Related files

| File | Role |
|------|------|
| `table_standard.tbl` | Source mapping used when patching names into the ROM |
| `tools/apply_data_yaml.py` | Encodes equipment/magic/consumable/enemy strings using singles + longest token match |
| `tools/apply_classes_yaml.py` | Class titles use **single-character** entries only (seven tiles + terminator), not `@` tokens |
| `data_files/enemies.yaml` | **`category`** field uses the bitmask above |
| `Constants.inc` | **`CATEGORY_*`** hex definitions |

If a character or token is missing from `table_standard.tbl`, the build tools cannot encode it until you add a line such as `NN=x` (one character on the right) or a multi-character token following the same pattern as `@N`.
