#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Installing Desktop Cat dependencies..."

if command -v pacman >/dev/null 2>&1; then
  sudo pacman -S --needed python-pyqt5 python-psutil xorg-xprop curl
  if pacman -Si python-pynput >/dev/null 2>&1; then
    sudo pacman -S --needed python-pynput || true
  fi
else
  echo "pacman not found — install PyQt5 and psutil with your package manager."
fi

if ! python3 -c "import pynput" 2>/dev/null; then
  echo "Installing optional pynput via pip..."
  pip install -r "$ROOT/requirements-optional.txt" --break-system-packages 2>/dev/null \
    || pip install --user -r "$ROOT/requirements-optional.txt"
fi

chmod +x "$ROOT/run.sh"

echo ""
echo "Done. Run:"
echo "  $ROOT/run.sh"
echo ""
echo "Optional autostart: copy desktop-pet.desktop to ~/.config/autostart/"
echo "  and set Exec= to: cd $ROOT && ./run.sh"