#!/usr/bin/env python3
"""Startet die LED-Steuerung: Webserver und LED-Ausgabe in einem Prozess."""
import argparse
import os
import signal
import sys
from pathlib import Path

from waitress import serve

from ledapp import create_app
from ledapp.leds import open_output


def main():
    state_dir = os.environ.get("STATE_DIRECTORY") or Path(__file__).resolve().parent / "instance"
    p = argparse.ArgumentParser(description="Websteuerung für SK6812-LEDs")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--output", choices=("auto", "spi", "sim"), default="auto")
    p.add_argument("--db", default=Path(state_dir) / "leds.sqlite3")
    a = p.parse_args()

    app = create_app(a.db, open_output(a.output))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    app.renderer.start()
    kind = "Simulation, keine echten LEDs" if app.renderer.simulated else "SPI, GPIO 10"
    print(f"LED-Steuerung läuft auf Port {a.port} ({kind})", flush=True)
    try:
        serve(app, host=a.host, port=a.port, threads=4)
    finally:
        app.renderer.stop()


if __name__ == "__main__":
    main()
