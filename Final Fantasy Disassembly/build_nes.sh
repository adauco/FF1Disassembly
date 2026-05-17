#!/usr/bin/env bash
# Patch bank_00.dat from YAML, sync edited class *_8192pad.chr → bank_09_data.bin, then assemble/link/cat ROM (build_mac.sh).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

VENV="$ROOT/tools/.venv"
REQ="$ROOT/tools/requirements.txt"
if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install -q -r "$REQ"

"$VENV/bin/python" "$ROOT/tools/apply_classes_yaml.py" "$ROOT/data_files/classes.yaml"
"$VENV/bin/python" "$ROOT/tools/apply_data_yaml.py"
"$VENV/bin/python" "$ROOT/tools/apply_dialog_yaml.py"
"$VENV/bin/python" "$ROOT/tools/apply_field_dialogue.py"
"$VENV/bin/python" "$ROOT/tools/apply_hero_palettes_yaml.py" "$ROOT/data_files/hero_battle_menu_palettes.yaml"
"$VENV/bin/python" "$ROOT/tools/sync_class_chr_to_bank09.py" --quiet
"$VENV/bin/python" "$ROOT/tools/sync_enemy_chr_to_banks.py" --quiet
bash "$ROOT/build_mac.sh"
