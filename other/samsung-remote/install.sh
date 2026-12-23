#!/bin/bash
# Install the Samsung Smart Control remapper as a user systemd service.
# Usage: ./install.sh

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

if ! python3.14 -c 'import evdev' >/dev/null 2>&1; then
  echo "error: python3.14 with python-evdev is required" >&2
  exit 1
fi

install -Dm 755 samsung-remote-remap.py "$HOME/.local/bin/samsung-remote-remap.py"
install -Dm 644 samsung-remote-remap.service \
  "$HOME/.config/systemd/user/samsung-remote-remap.service"

systemctl --user daemon-reload
systemctl --user enable samsung-remote-remap.service
systemctl --user restart samsung-remote-remap.service
systemctl --user --no-pager status samsung-remote-remap.service
