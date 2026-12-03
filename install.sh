#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Python 3 was not found. Install Python 3.11 or newer." >&2
  exit 1
fi

"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("RushBot requires Python 3.11 or newer")
print(f"Using Python {sys.version.split()[0]}")
PY

if ! "$PYTHON_BIN" -c "import tkinter" >/dev/null 2>&1; then
  echo "Tkinter is missing. Install your distribution's Python Tk package:" >&2
  echo "  Debian/Ubuntu: sudo apt install python3-tk" >&2
  echo "  Fedora:        sudo dnf install python3-tkinter" >&2
  echo "  Arch Linux:    sudo pacman -S tk" >&2
  exit 1
fi

# Use the same ADB lookup as the application, including SDK paths and ADB_PATH.
ADB_PATH_VALUE="$("$PYTHON_BIN" -c '
import sys
sys.path.insert(0, "Src")
from adb_backend import find_adb

try:
    print(find_adb())
except FileNotFoundError as exc:
    raise SystemExit(str(exc)) from None
')" || exit 1

if ! "$PYTHON_BIN" -m venv .bot_env; then
  echo "Could not create the virtual environment. On Debian/Ubuntu install python3-venv (or pythonX.Y-venv for your chosen PYTHON_BIN)." >&2
  exit 1
fi
.bot_env/bin/python -m pip install -r requirements.txt

echo "Installation complete."
echo "ADB: $ADB_PATH_VALUE"
echo "Start with: bash launch_gui.sh"
