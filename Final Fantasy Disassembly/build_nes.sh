#!/usr/bin/env bash
# Patch bank_00.dat from data_files/classes.yaml, then assemble/link/cat ROM (build_mac.sh).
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
bash "$ROOT/build_mac.sh"
