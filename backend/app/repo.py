import os
import sqlite3
from datetime import datetime, timezone, timedelta

DB_PATH = os.environ.get("METEO_DB_PATH", "/data/meteo.db")

# Storage retention cap; tests override via METEO_MAX_READINGS.
MAX_READINGS = int(os.environ.get("METEO_MAX_READINGS", "100000"))

DEFAULT_CONFIG = {
    "sample_interval": "0.5",
    "buffer_size": "10",
    "height_asl": "15",
    "led_state": "WORKING",
}


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    db = get_db()
    db.execute(
        """CREATE TABLE IF NOT EXISTS readings (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               seq INTEGER NOT NULL,
               temperature REAL NOT NULL,
               pressure REAL NOT NULL,
               received_at TEXT NOT NULL
           )"""
    )
    # schema additions for device identity (harmless if the column exists)
    try:
        db.execute("ALTER TABLE readings ADD COLUMN device_id TEXT")
    except sqlite3.OperationalError:
        pass
    db.execute(
        """CREATE TABLE IF NOT EXISTS config (
               key TEXT PRIMARY KEY,
               value TEXT NOT NULL
           )"""
    )
    # older databases may still hold a numeric LED flag
    db.execute(
        "UPDATE config SET value = 'WORKING' WHERE key = 'led_state' "
        "AND value NOT IN ('OFF', 'WIFI', 'CONNECTED', 'WORKING')"
    )
    for key, value in DEFAULT_CONFIG.items():
        db.execute(
            "INSERT OR IGNORE INTO config (key, value) VALUES (?, ?)", (key, value)
        )
    db.commit()
    db.close()


def insert_reading(seq, temperature, pressure, device_id=None):
    now = time_now()
    db = get_db()
    db.execute(
        "INSERT INTO readings (seq, temperature, pressure, received_at, device_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (seq, temperature, pressure, now, device_id),
    )
    db.execute(
        "DELETE FROM readings WHERE id NOT IN "
        "(SELECT id FROM readings ORDER BY id DESC LIMIT ?)",
        (MAX_READINGS,),
    )
    db.commit()
    db.close()
    return now


def recent_readings(limit=50):
    db = get_db()
    rows = db.execute(
        "SELECT seq, temperature, pressure, received_at, device_id FROM readings "
        "ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    db.close()
    return [dict(r) for r in reversed(rows)]


def get_config():
    db = get_db()
    rows = db.execute("SELECT key, value FROM config").fetchall()
    db.close()
    out = {}
    for r in rows:
        # led_state is an enum string (OFF/WIFI/CONNECTED/WORKING), the rest are numbers
        out[r["key"]] = r["value"] if r["key"] == "led_state" else float(r["value"])
    return out


def update_config(values):
    db = get_db()
    for key, value in values.items():
        db.execute(
            "INSERT INTO config (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )
    db.commit()
    db.close()


def time_now():
    return datetime.now(timezone.utc).isoformat()

def recent_readings_since(hours=3):
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()

    db = get_db()
    rows = db.execute(
        """
        SELECT seq, temperature, pressure, received_at, device_id
        FROM readings
        WHERE received_at >= ?
        ORDER BY id DESC
        """,
        (cutoff,),
    ).fetchall()
    db.close()

    return [dict(row) for row in rows]