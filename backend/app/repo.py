import os
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.environ.get("METEO_DB_PATH", "/data/meteo.db")

DEFAULT_CONFIG = {
    "sample_interval": "0.5",
    "buffer_size": "10",
    "height_asl": "15",
    "led_state": "0",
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
    db.execute(
        """CREATE TABLE IF NOT EXISTS config (
               key TEXT PRIMARY KEY,
               value TEXT NOT NULL
           )"""
    )
    for key, value in DEFAULT_CONFIG.items():
        db.execute(
            "INSERT OR IGNORE INTO config (key, value) VALUES (?, ?)", (key, value)
        )
    db.commit()
    db.close()


def insert_reading(seq, temperature, pressure):
    now = time_now()
    db = get_db()
    db.execute(
        "INSERT INTO readings (seq, temperature, pressure, received_at) VALUES (?, ?, ?, ?)",
        (seq, temperature, pressure, now),
    )
    db.commit()
    db.close()
    return now


def recent_readings(limit=50):
    db = get_db()
    rows = db.execute(
        "SELECT seq, temperature, pressure, received_at FROM readings "
        "ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    db.close()
    return [dict(r) for r in reversed(rows)]


def get_config():
    db = get_db()
    rows = db.execute("SELECT key, value FROM config").fetchall()
    db.close()
    return {r["key"]: float(r["value"]) for r in rows}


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
