"""Alle Datenbankzugriffe. Kennt weder Flask noch die LED-Hardware."""
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .leds import ORDERS

SCHEMA = Path(__file__).with_name("schema.sql")
MAX_ID = 2**63 - 1  # größte Ganzzahl, die SQLite speichern kann


class InputError(ValueError):
    """Ungültige Eingabe, die Meldung ist für den Nutzer gedacht."""


class NotFound(LookupError):
    pass


def check_color(value):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", value or ""):
        raise InputError("Die Farbe muss wie #ff9329 aussehen.")
    return value.lower()


def check_int(value, lo, hi, label):
    if not re.fullmatch(r"[0-9]{1,9}", str(value).strip()) or not lo <= int(value) <= hi:
        raise InputError(f"{label}: Bitte eine ganze Zahl von {lo} bis {hi} eingeben.")
    return int(value)


def check_name(value):
    name = " ".join((value or "").split())
    if not 1 <= len(name) <= 40:
        raise InputError("Der Gruppenname braucht 1 bis 40 Zeichen.")
    return name


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA.read_text(encoding="utf-8"))

    @contextmanager
    def _db(self):
        """Eine Verbindung je Vorgang: alles wird gespeichert oder nichts."""
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    # --- Einstellungen ---

    def settings(self):
        with self._db() as db:
            return dict(db.execute("SELECT * FROM settings").fetchone())

    def set_brightness(self, value):
        value = check_int(value, 0, 100, "Helligkeit")
        with self._db() as db:
            db.execute("UPDATE settings SET brightness = ?", (value,))

    def configure(self, led_count, rgbw, led_order, max_ma):
        if led_order not in ORDERS:
            raise InputError("Unbekannte Farbreihenfolge.")
        values = (
            check_int(led_count, 1, 1000, "Anzahl LEDs"), int(bool(rgbw)), led_order,
            check_int(max_ma, 100, 60000, "Höchststrom"),
        )
        with self._db() as db:
            db.execute("UPDATE settings SET led_count = ?, rgbw = ?, led_order = ?, max_ma = ?", values)

    # --- Gruppen ---

    def groups(self):
        with self._db() as db:
            rows = db.execute("SELECT * FROM groups ORDER BY id").fetchall()
        members = {}
        for led in self.strip():
            members.setdefault(led["group_id"], []).append(led)
        return [{**row, "leds": members.get(row["id"], [])} for row in map(dict, rows)]

    def group(self, group_id):
        """Gruppe mit ihren LEDs. Deren Platz in der Gruppe folgt dem Streifen."""
        for group in self.groups():
            if group["id"] == group_id:
                return group
        raise NotFound

    def create_group(self, name, color):
        with self._db() as db:
            return self._write_name(
                db, "INSERT INTO groups (name, color) VALUES (?, ?)", (check_name(name), check_color(color))
            ).lastrowid

    def rename_group(self, group_id, name):
        with self._db() as db:
            self._require(db, group_id)
            self._write_name(db, "UPDATE groups SET name = ? WHERE id = ?", (check_name(name), group_id))

    def set_group_color(self, group_id, color):
        with self._db() as db:
            self._require(db, group_id)
            db.execute("UPDATE groups SET color = ? WHERE id = ?", (check_color(color), group_id))

    def set_group_power(self, group_id, on):
        with self._db() as db:
            self._require(db, group_id)
            db.execute("UPDATE groups SET power = ? WHERE id = ?", (int(bool(on)), group_id))

    def set_all_power(self, on):
        with self._db() as db:
            db.execute("UPDATE groups SET power = ?", (int(bool(on)),))

    def delete_group(self, group_id):
        with self._db() as db:
            self._require(db, group_id)
            db.execute("DELETE FROM groups WHERE id = ?", (group_id,))

    # --- LEDs ---

    def strip(self):
        """Alle LEDs des Streifens mit Gruppe, eigener und wirksamer Farbe."""
        with self._db() as db:
            count = db.execute("SELECT led_count FROM settings").fetchone()[0]
            rows = db.execute(
                """SELECT leds.number, leds.group_id, leds.color AS own_color, groups.name AS group_name,
                          groups.power,
                          COALESCE(leds.color, groups.color) AS color
                   FROM leds JOIN groups ON groups.id = leds.group_id"""
            ).fetchall()
        known = {row["number"]: dict(row) for row in rows}
        free = {"group_id": None, "own_color": None, "group_name": None, "power": 0, "color": None}
        return [known.get(n) or {"number": n, **free} for n in range(1, count + 1)]

    def set_members(self, group_id, numbers):
        """Legt fest, welche LEDs zur Gruppe gehören. Andere Gruppen geben sie ab."""
        with self._db() as db:
            self._require(db, group_id)
            count = db.execute("SELECT led_count FROM settings").fetchone()[0]
            wanted = {check_int(n, 1, count, "LED-Nummer") for n in numbers}
            current = {
                r[0] for r in db.execute(
                    "SELECT number FROM leds WHERE group_id = ? AND number <= ?", (group_id, count))
            }
            db.executemany("DELETE FROM leds WHERE number = ?", [(n,) for n in current - wanted])
            # Neu aufgenommene LEDs starten in der Gruppenfarbe.
            db.executemany(
                "INSERT OR REPLACE INTO leds (number, group_id, color) VALUES (?, ?, NULL)",
                [(n, group_id) for n in wanted - current],
            )

    def add_range(self, group_id, first, last):
        count = self.settings()["led_count"]
        first, last = check_int(first, 1, count, "Von"), check_int(last, 1, count, "Bis")
        if first > last:
            raise InputError("„Von“ darf nicht größer als „Bis“ sein.")
        members = {led["number"] for led in self.group(group_id)["leds"]}
        self.set_members(group_id, members | set(range(first, last + 1)))

    def set_led_color(self, group_id, number, color):
        """color = None setzt die LED auf die Gruppenfarbe zurück."""
        color = None if color is None else check_color(color)
        with self._db() as db:
            changed = db.execute(
                "UPDATE leds SET color = ? WHERE group_id = ? AND number = ?", (color, group_id, number)
            ).rowcount
            if not changed:
                raise NotFound

    def reset_led_colors(self, group_id):
        with self._db() as db:
            self._require(db, group_id)
            db.execute("UPDATE leds SET color = NULL WHERE group_id = ?", (group_id,))

    # --- intern ---

    @staticmethod
    def _require(db, group_id):
        if not db.execute("SELECT 1 FROM groups WHERE id = ?", (group_id,)).fetchone():
            raise NotFound

    @staticmethod
    def _write_name(db, sql, values):
        try:
            return db.execute(sql, values)
        except sqlite3.IntegrityError:
            raise InputError("Eine Gruppe mit diesem Namen gibt es schon.") from None
