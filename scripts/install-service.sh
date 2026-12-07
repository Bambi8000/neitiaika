#!/usr/bin/env bash
# Asenna palvelu tähän projektiin valmistellulle neitiaika-käyttäjälle.
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Suorita tämä asennus sudo bash -komennolla." >&2
    exit 1
fi

app_dir=/home/neitiaika/neitiaika
if [[ ! -f "$app_dir/neitiaika.py" || ! -f "$app_dir/systemd/neitiaika.service" ]]; then
    echo "Neiti Ajan ohjelma tai palvelutiedosto puuttuu kansiosta $app_dir." >&2
    exit 1
fi
id neitiaika >/dev/null
command -v espeak-ng >/dev/null
command -v aplay >/dev/null
if grep -q -- '--voice noora-local' "$app_dir/systemd/neitiaika.service"; then
    if [[ ! -s "$app_dir/.local/voices/noora-clock-v1/manifest.json" ]]; then
        echo "Paikallinen Noora-kirjasto puuttuu. Valmistele ensin scripts/prepare-noora-clock.py." >&2
        exit 1
    fi
fi
systemd-analyze verify "$app_dir/systemd/neitiaika.service"

service_file=/etc/systemd/system/neitiaika.service
if [[ -f "$service_file" ]] && ! cmp -s "$app_dir/systemd/neitiaika.service" "$service_file"; then
    cp -p "$service_file" "$service_file.$(date -u +%Y%m%dT%H%M%SZ).bak"
fi
install -m 0644 "$app_dir/systemd/neitiaika.service" "$service_file"
systemctl daemon-reload
systemctl enable neitiaika.service
systemctl restart neitiaika.service
echo "Neiti Aika käynnistyy nyt automaattisesti Pi:n mukana."
systemctl --no-pager --full status neitiaika.service
