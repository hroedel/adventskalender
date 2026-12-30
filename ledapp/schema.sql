CREATE TABLE IF NOT EXISTS settings (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    brightness INTEGER NOT NULL DEFAULT 40 CHECK (brightness BETWEEN 0 AND 100),
    led_count  INTEGER NOT NULL DEFAULT 24 CHECK (led_count BETWEEN 1 AND 1000),
    rgbw       INTEGER NOT NULL DEFAULT 0 CHECK (rgbw IN (0, 1)),
    led_order  TEXT    NOT NULL DEFAULT 'GRB',
    max_ma     INTEGER NOT NULL DEFAULT 1500
);
INSERT OR IGNORE INTO settings (id) VALUES (1);

CREATE TABLE IF NOT EXISTS groups (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE COLLATE NOCASE,
    color TEXT NOT NULL,
    power INTEGER NOT NULL DEFAULT 1 CHECK (power IN (0, 1))
);

-- Eine LED gehört zu höchstens einer Gruppe. color = NULL heißt: Gruppenfarbe.
CREATE TABLE IF NOT EXISTS leds (
    number   INTEGER PRIMARY KEY CHECK (number >= 1),  -- Platz im Streifen, ab 1
    group_id INTEGER NOT NULL REFERENCES groups (id) ON DELETE CASCADE,
    color    TEXT
);
CREATE INDEX IF NOT EXISTS leds_group ON leds (group_id, number);
