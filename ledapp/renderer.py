"""Überträgt den Stand der Datenbank in einem eigenen Thread auf die LEDs."""
import threading

from . import leds

REFRESH = 1.0  # Sekunden; holt LEDs zurück, die kurz ohne Strom waren


class Renderer:
    def __init__(self, store, output):
        self.store, self.output = store, output
        self.error, self.milliamps = None, 0
        self._changed = threading.Event()
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)

    @property
    def simulated(self):
        return self.output.simulated

    def start(self):
        self._thread.start()

    def notify(self):
        """Nach jeder Änderung an der Datenbank aufrufen."""
        self._changed.set()

    def stop(self):
        """Beendet den Thread und schaltet die LEDs aus."""
        self._stop = True
        self._changed.set()
        self._thread.join(timeout=3)
        self._send(self.frame(dark=True))

    def frame(self, dark=False):
        s = self.store.settings()
        colors = [
            tuple(bytes.fromhex(led["color"][1:])) if led["power"] and not dark else (0, 0, 0)
            for led in self.store.strip()
        ]
        channels, self.milliamps = leds.to_channels(colors, s["rgbw"], s["brightness"], s["max_ma"])
        return leds.encode(channels, s["led_order"])

    def _send(self, data):
        try:
            self.output.write(data)
            error = None
        except Exception as e:  # jeder Ausgabefehler soll in der Oberfläche stehen
            error = str(e) or type(e).__name__
            if error != self.error:
                print(f"LED-Ausgabe fehlgeschlagen: {error}", flush=True)
        self.error = error

    def _run(self):
        data = None
        while not self._stop:
            if data is None or self._changed.is_set():
                self._changed.clear()
                try:
                    data = self.frame()
                except Exception as e:
                    self.error = f"Datenbank nicht lesbar: {e}"
                    print(self.error, flush=True)
                    data = None
            if data is not None:
                self._send(data)
            self._changed.wait(REFRESH)
