#!/usr/bin/env bash
# Richtet die LED-Steuerung auf Raspberry Pi OS ein.
#   bash install.sh           App als Systemdienst installieren
#   bash install.sh --docker  nur den Pi vorbereiten, die App läuft im Container
set -euo pipefail

case "${1:-}" in
  "") DOCKER=0 ;;
  --docker) DOCKER=1 ;;
  *) echo "Unbekannte Option: $1" >&2; exit 1 ;;
esac

if [ "$(id -u)" -eq 0 ]; then
  echo "Bitte ohne sudo starten: bash install.sh" >&2
  exit 1
fi
if ! command -v raspi-config >/dev/null; then
  echo "raspi-config fehlt. Dieses Skript ist für Raspberry Pi OS gedacht." >&2
  exit 1
fi

DIR="$(cd "$(dirname "$0")" && pwd)"
ME="$(id -un)"
case "$DIR" in *[[:space:]%]*)
  echo "Bitte den Ordner an einen Pfad ohne Leerzeichen und % verschieben." >&2
  exit 1;;
esac
BOOT=/boot/firmware
[ -f "$BOOT/config.txt" ] || BOOT=/boot
MODEL="$(tr -d '\0' </proc/device-tree/model)"
echo "Gefunden: $MODEL"

sudo raspi-config nonint do_spi 0

# Sicherungskopien vom Zustand vor der ersten Einrichtung
for f in config.txt cmdline.txt; do
  [ -f "$BOOT/$f.vor-led" ] || sudo cp "$BOOT/$f" "$BOOT/$f.vor-led"
done

# Fester Kerntakt, sonst schwankt der SPI-Takt. Der Pi 5 braucht das nicht.
if ! grep -q '^# led-steuerung' "$BOOT/config.txt"; then
  case "$MODEL" in
    *"Pi 5"*|*"Compute Module 5"*) FREQ="" ;;
    *"Pi 4"*|*"Compute Module 4"*) FREQ=$'core_freq=500\ncore_freq_min=500' ;;
    *) FREQ="core_freq=250" ;;
  esac
  if [ -n "$FREQ" ]; then
    printf '\n[all]\n# led-steuerung\n%s\n' "$FREQ" | sudo tee -a "$BOOT/config.txt" >/dev/null
  fi
fi
# Größerer SPI-Puffer für lange Streifen
if ! grep -q 'spidev.bufsiz=' "$BOOT/cmdline.txt"; then
  sudo sed -i '1s/[[:space:]]*$/ spidev.bufsiz=32768/' "$BOOT/cmdline.txt"
fi

if [ "$DOCKER" = 1 ]; then
  # Dienst und Container können sich Port und SPI nicht teilen.
  if [ -f /etc/systemd/system/led-steuerung.service ]; then
    sudo systemctl disable --now led-steuerung.service
  fi
  echo
  echo "Der Pi ist vorbereitet. Jetzt neu starten: sudo reboot"
  echo "Danach in diesem Ordner:                  docker compose up -d"
  exit 0
fi

sudo apt-get update
sudo apt-get install -y python3 python3-flask python3-waitress python3-spidev
sudo usermod -aG spi "$ME"

sudo tee /etc/systemd/system/led-steuerung.service >/dev/null <<UNIT
[Unit]
Description=LED-Steuerung (SK6812)
After=network.target

[Service]
User=$ME
SupplementaryGroups=spi
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 $DIR/run.py --output spi
StateDirectory=led-steuerung
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable led-steuerung.service

echo
echo "Fertig. Jetzt neu starten: sudo reboot"
echo "Danach im Browser öffnen:  http://$(hostname).local:8080"
