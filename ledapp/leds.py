"""SK6812-Ansteuerung über SPI (GPIO 10 / Pin 19).

Jedes LED-Bit wird als vier SPI-Bits bei 3,2 MHz gesendet (312,5 ns je SPI-Bit):
  0 -> 1000  (312 ns high)      1 -> 1100  (625 ns high)
Das trifft die SK6812-Vorgaben (T0H 0,3 us, T1H 0,6 us, je +/-0,15 us).
"""
import os

SPI_DEVICE = "/dev/spidev0.0"
SPI_HZ = 3_200_000
RESET = bytes(120)  # 300 us low, damit die LEDs die Daten übernehmen
ORDERS = ("GRB", "RGB", "BRG", "RBG", "GBR", "BGR")
MA_PER_CHANNEL = 20  # vorsichtige Schätzung je Farbkanal bei Vollaussteuerung
MA_IDLE = 1

_NIBBLE = (0b1000, 0b1100)
_ENCODE = [
    bytes(
        (_NIBBLE[(v >> hi) & 1] << 4) | _NIBBLE[(v >> (hi - 1)) & 1]
        for hi in (7, 5, 3, 1)
    )
    for v in range(256)
]
# Gammakorrektur; Werte über 0 bleiben mindestens 1, damit Dunkles nicht ausgeht.
_GAMMA = [0] + [max(1, round(255 * (v / 255) ** 2.2)) for v in range(1, 256)]


def to_channels(colors, rgbw, brightness, max_ma):
    """(r, g, b) je LED -> Helligkeit, Gamma, Strombegrenzung. Gibt (Kanäle, mA) zurück."""
    out = []
    for color in colors:
        if rgbw:  # gemeinsamen Weißanteil auf die weiße LED legen
            w = min(color)
            color = (*(c - w for c in color), w)
        out.append(tuple(_GAMMA[int(c * brightness / 100 + 0.5)] for c in color))
    idle = MA_IDLE * len(out)
    active = sum(map(sum, out)) / 255 * MA_PER_CHANNEL
    budget = max(0, max_ma - idle)
    if active > budget:
        factor = budget / active
        out = [tuple(int(c * factor) for c in p) for p in out]
        active = sum(map(sum, out)) / 255 * MA_PER_CHANNEL
    return out, round(idle + active)


def encode(channels, order):
    idx = ["RGB".index(c) for c in order]
    parts = [RESET]  # auch vorweg: MOSI kann im Leerlauf high sein
    for p in channels:
        parts.extend(_ENCODE[p[i]] for i in idx)
        if len(p) == 4:
            parts.append(_ENCODE[p[3]])
    parts.append(RESET)
    return b"".join(parts)


class SpiOutput:
    simulated = False

    def __init__(self):
        import spidev

        self.spi = spidev.SpiDev()
        self.spi.open(0, 0)
        self.spi.mode = 0
        self.spi.max_speed_hz = SPI_HZ
        try:
            with open("/sys/module/spidev/parameters/bufsiz") as f:
                self.bufsiz = int(f.read())
        except OSError:
            self.bufsiz = 4096

    def write(self, data):
        # Geteilte Übertragungen hätten Pausen, die die LEDs als Reset deuten.
        if len(data) > self.bufsiz:
            raise RuntimeError(
                f"SPI-Puffer zu klein ({self.bufsiz} Byte, nötig {len(data)}). "
                "install.sh ausführen und den Pi neu starten."
            )
        self.spi.writebytes2(data)


class SimulatedOutput:
    simulated = True

    def write(self, data):
        self.last = data


def open_output(mode="auto"):
    """auto: SPI, falls das Gerät existiert, sonst Simulation."""
    if mode == "sim" or (mode == "auto" and not os.path.exists(SPI_DEVICE)):
        return SimulatedOutput()
    return SpiOutput()
