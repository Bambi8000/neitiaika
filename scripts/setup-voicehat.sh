#!/usr/bin/env bash
# Asenna vain MVP:n paketit ja ota olemassa oleva Voice HAT V1 -ajuri käyttöön.
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Suorita tämä asennus sudo bash -komennolla." >&2
    exit 1
fi

if [[ ! -f /boot/firmware/config.txt || ! -f /boot/firmware/overlays/googlevoicehat-soundcard.dtbo ]]; then
    echo "Odotettua Raspberry Pi:n käynnistysasetusta tai Voice HAT V1 -ajuria ei löydy." >&2
    exit 1
fi

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    espeak-ng alsa-utils python3-gpiozero python3-lgpio tzdata

python3 - <<'PY'
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil

config = Path('/boot/firmware/config.txt')
text = config.read_text()
overlay = 'dtoverlay=googlevoicehat-soundcard'
if not re.search(r'^\s*dtoverlay=googlevoicehat-soundcard\s*(?:#.*)?$', text, re.MULTILINE):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup = config.with_name(f'config.txt.neitiaika-{stamp}.bak')
    shutil.copyfile(config, backup)
    with config.open('a') as output:
        output.write('\n# Neiti Aika: Google AIY Voice HAT V1\n[all]\n' + overlay + '\n')
    print(f'Käynnistysasetusten varmuuskopio: {backup}')
else:
    print('Voice HATin käynnistysasetus on jo olemassa.')
PY

if ! grep -q googlevoicehat /proc/asound/cards; then
    if ! /usr/bin/dtoverlay googlevoicehat-soundcard; then
        echo "Ajurin välitön lataaminen ei onnistunut. Käynnistysasetus on tallennettu."
    fi
fi

udevadm settle
for attempt in 1 2 3 4 5; do
    if grep -q googlevoicehat /proc/asound/cards; then
        echo "Voice HAT näkyy äänikorttina. Asennus valmis; ääntä ei vielä toistettu."
        aplay -l
        exit 0
    fi
    sleep 1
done

echo "Paketit ja käynnistysasetus on asennettu, mutta äänikortti ei vielä näy."
echo "Käynnistä Pi tarvittaessa uudelleen komennolla: sudo reboot"
aplay -l
