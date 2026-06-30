#!/usr/bin/env bash
# Quick installer for Arch Linux
set -e
echo "Installing dependencies via pacman..."
sudo pacman -S --needed python-pyqt5 python-psutil python-pynput
echo ""
echo "If python-pynput isn't found in pacman, install it via pip instead:"
echo "  pip install pynput --break-system-packages"
echo ""
echo "Done! Run the pet with:"
echo "  QT_QPA_PLATFORM=xcb python3 $(dirname "$(readlink -f "$0")")/pet.py"
