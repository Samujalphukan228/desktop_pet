#!/usr/bin/env bash
cd "$(dirname "$(readlink -f "$0")")"

# Force XWayland — native Wayland Qt plugin is often missing on Arch PyQt5.
export QT_QPA_PLATFORM=xcb
export RESOURCE_NAME=desktop_pet
unset WAYLAND_QT_PORTAL_DIALOG_INTERFACE 2>/dev/null || true

if [[ -z "${DISPLAY:-}" && -n "${WAYLAND_DISPLAY:-}" ]]; then
  export DISPLAY=:0
fi

exec python3 pet.py "$@"