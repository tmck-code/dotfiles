#!/bin/bash
# Install the scroll dial scaler as a udev-triggered systemd service.
# Usage: sudo ./install.sh

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

install -m 755 scroll-dial-scale.py /usr/local/bin/scroll-dial-scale
install -m 644 scroll-dial-scale.service /etc/systemd/system/scroll-dial-scale.service
install -m 644 70-scroll-dial-scale.rules /etc/udev/rules.d/70-scroll-dial-scale.rules

systemctl daemon-reload
udevadm control --reload
# udev only starts it on the next connect; start it now for the current one.
systemctl restart scroll-dial-scale.service
systemctl --no-pager status scroll-dial-scale.service
