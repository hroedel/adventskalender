# Adventskalender: LED-Steuerung

Web-App für SK6812-LEDs an einem Raspberry Pi 4 Model B, geschrieben mit Flask und SQLite.

- Die Startseite zeigt alle Gruppen. Jede lässt sich dort ein- und ausschalten und färben.
- In der Gruppenansicht ordnest du LEDs zu und gibst einzelnen eine eigene Farbe, zum Beispiel der 3. LED der Gruppe.
- Eine LED gehört zu höchstens einer Gruppe. Innerhalb der Gruppe zählt die Reihenfolge im Streifen.
- LEDs ohne Gruppe bleiben dunkel.

## Verkabelung

Pi und Netzteil beim Verkabeln ausschalten.

| Von | Nach |
|---|---|
| Pi Pin 19 (GPIO 10, SPI MOSI) | Eingang des Pegelwandlers, dessen Ausgang an DIN des Streifens |
| Pi Pin 6 (GND) | GND von Netzteil, Streifen und Pegelwandler |
| 5-V-Netzteil, Plus | 5V des Streifens und des Pegelwandlers |

- **Pegelwandler:** Der Pi liefert 3,3 V, die LEDs erwarten bei 5 V Versorgung ein höheres Datensignal. Ein 74AHCT125 macht daraus 5 V. Dessen Freigabe-Eingang (OE) gehört auf GND. Ohne Wandler klappt es bei sehr kurzen Leitungen manchmal, verlässlich ist es nicht.
- **Netzteil:** Den Streifen nicht aus dem Pi speisen. Grob gerechnet braucht eine LED bei voller Helligkeit bis zu 60 mA (RGB) oder 80 mA (RGBW).
- **Empfohlen:** 330 Ohm in der Datenleitung nahe am Streifen und 1000 µF zwischen 5V und GND. Auf die Polung des Kondensators achten.
- Am SPI-Bus 0 darf sonst nichts hängen.

## Installation mit Docker

Voraussetzung sind Raspberry Pi OS mit 64 Bit und [Docker mit Compose](https://docs.docker.com/engine/install/debian/).

```
git clone https://github.com/hroedel/adventskalender.git
cd adventskalender
bash install.sh --docker
sudo reboot
```

Nach dem Neustart im selben Ordner:

```
docker compose up -d
```

`install.sh --docker` stellt nur SPI und Boot-Dateien des Pi ein, das geht nicht aus dem Container heraus. Die Datenbank liegt im Docker-Volume `daten` und übersteht Updates.

Aktualisieren: `docker compose pull && docker compose up -d`

Das Image `ghcr.io/hroedel/adventskalender` baut GitHub Actions bei jedem Push auf `main` für x86_64 und ARM64. Veröffentlicht wird es erst, wenn die Tests in beiden Images bestanden sind. Selbst bauen: `docker compose up -d --build`

## Installation ohne Docker

Unter Raspberry Pi OS:

```
git clone https://github.com/hroedel/adventskalender.git
cd adventskalender
bash install.sh
sudo reboot
```

In beiden Fällen danach `http://<name-des-pi>.local:8080` öffnen und unter „Einstellungen“ Anzahl, Typ und Höchststrom eintragen. Voreingestellt sind 24 LEDs, RGB und 1500 mA.

`install.sh` installiert Flask, Waitress und spidev über apt, schaltet SPI ein und legt den Dienst `led-steuerung` an. Außerdem trägt es in `config.txt` einen festen Kerntakt und in `cmdline.txt` einen größeren SPI-Puffer ein. Die Originale liegen daneben mit der Endung `.vor-led`.

Aktualisieren: `git pull && sudo systemctl restart led-steuerung`

## Ohne Pi ausprobieren

Mit Docker auf einem x86_64- oder ARM64-Rechner:

```
docker run --rm -p 8080:8080 ghcr.io/hroedel/adventskalender --output sim
```

Oder direkt mit Python:

```
python3 -m venv .venv
.venv/bin/pip install flask waitress
.venv/bin/python run.py --output sim
```

Dann `http://localhost:8080` öffnen.

## Fehlersuche

| Beobachtung | Lösung |
|---|---|
| Farben wandern von LED zu LED | Typ zwischen RGB und RGBW wechseln |
| Rot und Grün vertauscht | andere Farbreihenfolge wählen |
| Flackern, falsche Farben | Pegelwandler, gemeinsame Masse und Leitungslänge prüfen |
| Nichts leuchtet | Log ansehen: `docker compose logs` oder `journalctl -u led-steuerung -n 30` |

## Sicherheit

Es gibt keine Anmeldung: Jeder im selben Netz kann die LEDs steuern. Den Port 8080 nicht ins Internet freigeben.

## Aufbau

| Datei | Aufgabe |
|---|---|
| `run.py` | Start von Webserver und LED-Ausgabe |
| `ledapp/web.py`, `templates/`, `static/` | Seiten und Formulare |
| `ledapp/store.py`, `schema.sql` | Datenbank: Einstellungen, Gruppen, LEDs |
| `ledapp/renderer.py` | überträgt den Datenbankstand auf die LEDs |
| `ledapp/leds.py` | SPI-Signal, Gammakorrektur, Strombegrenzung |

Die Datenbank liegt im Container unter `/data`, mit dem Dienst unter `/var/lib/led-steuerung/leds.sqlite3`, sonst unter `instance/`.

Tests: `.venv/bin/python -m unittest tests/test_app.py`
