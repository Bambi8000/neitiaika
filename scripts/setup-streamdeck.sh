#!/usr/bin/env bash
# Täysin paikallinen USB-ohjaus; ei Companionia tai ulkoista palvelinta.
set -euo pipefail
if [[ ${EUID} -ne 0 ]]; then
    echo "Suorita asennus sudo bash -komennolla." >&2
    exit 1
fi
app_dir=/home/neitiaika/neitiaika
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends libhidapi-libusb0 fonts-dejavu-core
"$app_dir/.venv-control/bin/python" -c 'import StreamDeck; import PIL; import gpiozero; import lgpio'
rule_file=/etc/udev/rules.d/99-neitiaika-streamdeck.rules
if [[ -f "$rule_file" ]]; then
    cp -p "$rule_file" "$rule_file.$(date -u +%Y%m%dT%H%M%SZ).bak"
fi
cat > "$rule_file" <<'RULE'
SUBSYSTEM=="usb", ATTR{idVendor}=="0fd9", ATTR{idProduct}=="0060", GROUP="plugdev", MODE="0660"
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="0fd9", ATTRS{idProduct}=="0060", GROUP="plugdev", MODE="0660"
RULE
chmod 0644 "$rule_file"
udevadm control --reload-rules
udevadm trigger --action=add --subsystem-match=usb --attr-match=idVendor=0fd9 --attr-match=idProduct=0060
udevadm trigger --action=add --subsystem-match=hidraw
udevadm settle
bash "$app_dir/scripts/install-service.sh"
