# FF1 text encoding (human reference)

This project stores display strings in **tile IDs** defined by `table_standard.tbl` (hex byte → character or token). Tools such as `tools/apply_data_yaml.py` encode YAML names using **single characters** plus **multi-character tokens** (matched longest-first), so strings like `Wooden@N` become normal letters plus **one** icon tile for `@N`.

The authoritative list is always the `.tbl` file; this document is for quick reading only.

---

## Digits


| Hex     | Text    |
| ------- | ------- |
| $80–$89 | `0`–`9` |


## Letters (uppercase)


| Hex     | Text    |
| ------- | ------- |
| $8A–$A3 | `A`–`Z` |


## Letters (lowercase)


| Hex     | Text    |
| ------- | ------- |
| $A4–$BD | `a`–`z` |


## Punctuation and space


| Hex | Text                                                                             |
| --- | -------------------------------------------------------------------------------- |
| $BE | `"`                                                                              |
| $BF | `,`                                                                              |
| $C0 | `.`                                                                              |
| $C1 | space                                                                            |
| $C2 | `-`                                                                              |
| $C4 | `!`                                                                              |
| $C5 | `?`                                                                              |
| $FF | space (duplicate entry in table; encoder uses first-defined mapping for singles) |


---

## Icon tokens (two-character sequences → one tile)

In YAML or other sources, type the **two characters** exactly as shown (e.g. `@N`). They encode as a **single** byte, not two. In-game, each token is the **mini graphic** drawn beside the item name in shops, menus, and battle (weapon silhouette, shield, bottle, etc.). Names in `data_files/equipment.yaml` follow these conventions.


| Hex | Type this in YAML | What it represents                                                                                                                              |
| --- | ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| $D4 | `@S`              | **Sword** — blades such as Short Sword, Silver Sword, Dragon Sword                                                                              |
| $D5 | `@H`              | **Hammer** — war hammers (Iron Hammer, Thor Hammer, Silver Hammer)                                                                              |
| $D6 | `@K`              | **Knife** — daggers / small blades (Small Knife, Large Knife, Silver Knife)                                                                     |
| $D7 | `@X`              | **Axe** — axes (Hand Axe, Great Axe, Light Axe)                                                                                                 |
| $D8 | `@F`              | **Staff / rod / club** — staves and club-like weapons (e.g. Wooden Hammer, Power Staff, Heal Staff, Mage Staff; same tile family as vanilla UI) |
| $D9 | `@N`              | **Shield (large)** — shields such as Iron Shield, Wooden Shield, Large Shield                                                                   |
| $DA | `@A`              | **Armor / mail** — metal body armor (Chain Mail, Iron Armor, Flame Armor, Dragon Armor, …)                                                      |
| $DB | `@s`              | **Shield (small)** — small shields / bucklers (`Wooden@s`, `Iron@s`, …; note lowercase `**s`**)                                                 |
| $DC | `@h`              | **Helmet / cap** — head armor (Wooden Cap, Iron Helmet, Silver Helmet, Heal Helm)                                                               |
| $DD | `@G`              | **Gauntlets / gloves** — hand armor (Copper Gauntlets, Iron Gauntlets, Zeus Gauntlets)                                                          |
| $DE | `@B`              | **Bracelet** — bracelets / arm bands (Copper Bracelet, Silver Bracelet, …)                                                                      |
| $DF | `@T`              | **Shirt / cloth body** — cloth armor (White Shirt, Black Shirt)                                                                                 |
| $E1 | `@P`              | **Potion** — bottle icon for heal/pure/soft potions (`HEAL@P`, `PURE@P`, `SOFT@P`, …)                                                           |


There is **no** standalone `@` tile in this table; `@` must always appear as part of one of the tokens above.

---

## Enemy categories (bitmask)

Stored per enemy as `**category`** in `data_files/enemies.yaml` (byte **ENROMSTAT_CATEGORY** in ROM). Values are **decimal**, usually a sum of powers of two — combine bits with **bitwise OR** ($02|$08 → dragon+undead → decimal **10**).

Weapons use `**category_effectiveness`** in `equipment.yaml`: same bit meanings; when **(weapon bits ∧ enemy bits) ≠ 0**, battle code applies extra hit and damage vs that foe.

Definitions match `**Constants.inc`** (`CATEGORY_*`).


| Hex bit | Decimal | Name        | Typical use                                   |
| ------- | ------- | ----------- | --------------------------------------------- |
| `$01`   | 1       | **UNKNOWN** | Misc / generic flag                           |
| `$02`   | 2       | **DRAGON**  | Dragon-type monsters                          |
| `$04`   | 4       | **GIANT**   | Giant-type                                    |
| `$08`   | 8       | **UNDEAD**  | Undead (relevant to healing/HARM-style logic) |
| `$10`   | 16      | **WERE**    | Were / lycanthrope-type                       |
| `$20`   | 32      | **WATER**   | Aquatic / water-associated                    |
| `$40`   | 64      | **MAGE**    | Mage / spellcaster-oriented                   |
| `$80`   | 128     | **REGEN**   | Regenerating enemies                          |


**Examples:** `category: 8` → undead only. `category: 145` → $91 → UNKNOWN  WERE  REGEN (1+16+128). Use the table above to decode any stored integer.

**Why `equipment.yaml` shows 65 or 136, not only 64 or 128:** The table lists **single-bit weights**. ROM/YAML store **one byte that can combine several bits** (logical OR). The decimal number is the **sum** of those weights — there is no error.


| `category_effectiveness` | Bits set | Meaning                |
| ------------------------ | -------- | ---------------------- |
| 65                       | 64 + 1   | **MAGE** | **UNKNOWN** |
| 136                      | 128 + 8  | **REGEN** | **UNDEAD** |


Decode any value by subtracting the largest powers of two from the table until you reach zero, or convert to hex and read bits (`136` → `$88` → bits at `$80` and `$08`).

---

## NES PPU palette indices (for YAML colors, not text tiles)

Values such as `[0x0F, 0x28, 0x18, 0x21]` in `data_files/hero_battle_menu_palettes.yaml` are **not** font tiles — they are **single-byte NES PPU palette entries**. Only the **lower six bits** matter on hardware; valid range for edits is `**$00`–`3F`** (64 system colors).

On a real NES the TV converts each index to a color; emulators and editors use a **fixed reference palette**. The **sRGB hex** column below follows the common NTSC-style lookup used in many emulators (same ordering16 as `$00` … `$3F`). Use it to see “what color” a code represents when picking swaps next to sprite art.

**Example (cool scheme row):** `$0F` → black; `$28` → strong yellow; `$18` → brown/ochre; `$21` → light cyan-blue.


| Code  | Approximate color               | sRGB (reference) |
| ----- | ------------------------------- | ---------------- |
| `$00` | Gray                            | `#7C7C7C`        |
| `$01` | Deep blue                       | `#0000FC`        |
| `$02` | Dark blue                       | `#0000BC`        |
| `$03` | Purple-blue                     | `#4428BC`        |
| `$04` | Violet                          | `#940084`        |
| `$05` | Magenta rose                    | `#A80020`        |
| `$06` | Dark red                        | `#A81000`        |
| `$07` | Dark brown-red                  | `#881400`        |
| `$08` | Brown                           | `#503000`        |
| `$09` | Dark green                      | `#007800`        |
| `$0A` | Forest green                    | `#006800`        |
| `$0B` | Dark teal green                 | `#005800`        |
| `$0C` | Deep cyan-teal                  | `#004058`        |
| `$0D` | Black (problematic on some TVs) | `#000000`        |
| `$0E` | Black                           | `#000000`        |
| `$0F` | Black                           | `#000000`        |
| `$10` | Light gray                      | `#BCBCBC`        |
| `$11` | Sky blue                        | `#0078F8`        |
| `$12` | Bright blue                     | `#0058F8`        |
| `$13` | Light violet-blue               | `#6844FC`        |
| `$14` | Pink magenta                    | `#D800CC`        |
| `$15` | Bright red-pink                 | `#E40058`        |
| `$16` | Orange-red                      | `#F83800`        |
| `$17` | Orange                          | `#E45C10`        |
| `$18` | Brown / ochre                   | `#AC7C00`        |
| `$19` | Lime green                      | `#00B800`        |
| `$1A` | Green                           | `#00A800`        |
| `$1B` | Yellow-green                    | `#00A844`        |
| `$1C` | Teal                            | `#008888`        |
| `$1D` | Black                           | `#000000`        |
| `$1E` | Black                           | `#000000`        |
| `$1F` | Black                           | `#000000`        |
| `$20` | Off-white                       | `#F8F8F8`        |
| `$21` | Light cyan                      | `#3CBCFC`        |
| `$22` | Light periwinkle                | `#6888FC`        |
| `$23` | Lavender                        | `#9878F8`        |
| `$24` | Pink                            | `#F878F8`        |
| `$25` | Rose                            | `#F85898`        |
| `$26` | Peach orange                    | `#F87858`        |
| `$27` | Orange-yellow                   | `#FCA044`        |
| `$28` | Yellow / gold                   | `#F8B800`        |
| `$29` | Yellow-lime                     | `#B8F818`        |
| `$2A` | Spring green                    | `#58D854`        |
| `$2B` | Mint                            | `#58F898`        |
| `$2C` | Bright cyan                     | `#00E8D8`        |
| `$2D` | Medium gray                     | `#787878`        |
| `$2E` | Black                           | `#000000`        |
| `$2F` | Black                           | `#000000`        |
| `$30` | White                           | `#FCFCFC`        |
| `$31` | Pale icy blue                   | `#A4E4FC`        |
| `$32` | Pale lavender blue              | `#B8B8F8`        |
| `$33` | Pale lilac                      | `#D8B8F8`        |
| `$34` | Pale pink                       | `#F8B8F8`        |
| `$35` | Pale rose                       | `#F8A8C0`        |
| `$36` | Pale peach                      | `#F0D0B0`        |
| `$37` | Pale apricot                    | `#FCE0A8`        |
| `$38` | Pale yellow                     | `#F8D878`        |
| `$39` | Pale yellow-green               | `#D8F878`        |
| `$3A` | Pale mint                       | `#B8F8B8`        |
| `$3B` | Pale aqua                       | `#B8F8D8`        |
| `$3C` | Bright aqua                     | `#00FCFC`        |
| `$3D` | Pale pink-white                 | `#F8D8F8`        |
| `$3E` | Black                           | `#000000`        |
| `$3F` | Black                           | `#000000`        |


Avoid `**$xD`** if you care about oldest CRT quirks; use `**$0F` / `$1F` / `$2F` / `$3F**` for solid black instead.

---

## Related files


| File                                        | Role                                                                                          |
| ------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `data_files/hero_battle_menu_palettes.yaml` | Hero sprite **PPU palette bytes** (`$00`–`3F`); see NES PPU table above                       |
| `table_standard.tbl`                        | Source mapping used when patching names into the ROM                                          |
| `tools/apply_data_yaml.py`                  | Encodes equipment/magic/consumable/enemy strings using singles + longest token match          |
| `tools/apply_classes_yaml.py`               | Class titles use **single-character** entries only (seven tiles + terminator), not `@` tokens |
| `data_files/enemies.yaml`                   | `**category`** field uses the bitmask above                                                   |
| `Constants.inc`                             | `**CATEGORY_***` hex definitions                                                              |


If a character or token is missing from `table_standard.tbl`, the build tools cannot encode it until you add a line such as `NN=x` (one character on the right) or a multi-character token following the same pattern as `@N`.