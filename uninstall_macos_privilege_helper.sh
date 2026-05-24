#!/bin/zsh
set -euo pipefail

HELPER_DIR="/usr/local/libexec/fake-location"
SUDOERS_PATH="/etc/sudoers.d/fake-location-realrun"

sudo rm -f "$SUDOERS_PATH"
sudo rm -rf "$HELPER_DIR"

echo "Removed Fake Location passwordless helper and sudoers rule."
