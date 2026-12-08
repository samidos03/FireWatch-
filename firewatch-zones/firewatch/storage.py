"""Journalisation des mesures et des événements dans SQLite (+ export CSV)."""
import csv
import os
import sqlite3
import threading
import time
from typing import List, Optional

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    zone TEXT NOT NULL,
    flame INTEGER, smoke REAL, slope REAL, temp REAL,
    ambient_temp REAL, humidity REAL,
    ai_level INTEGER, ai_conf REAL,
    state INTEGER
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    zone TEXT,
    kind TEXT NOT NULL,
    message TEXT
);
CREATE INDEX IF NOT EXISTS idx_meas_zone_ts ON measurements(zone, ts);
"""


class Storage:
    def __init__(self, path: str = config.DB_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._lock = threading.Lock()  # la base est partagée avec le serveur web
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.executescript(SCHEMA)
        self._db.commit()

    def log_measurement(self, zone: str, r, state: int) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO measurements (ts, zone, flame, smoke, slope, temp, ambient_temp, humidity,"
                " ai_level, ai_conf, state) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (time.time(), zone, int(r.flame), r.smoke_pct, r.smoke_slope, r.temp,
                 r.ambient_temp, r.humidity, r.ai_level, r.ai_conf, state))
            self._db.commit()

    def log_event(self, zone: Optional[str], kind: str, message: str) -> None:
        with self._lock:
            self._db.execute("INSERT INTO events (ts, zone, kind, message) VALUES (?,?,?,?)",
                             (time.time(), zone, kind, message))
            self._db.commit()

    def recent_events(self, limit: int = 30) -> List[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT ts, zone, kind, message FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"ts": r[0], "zone": r[1], "kind": r[2], "message": r[3]} for r in rows]

    def history(self, zone: str, seconds: int = 600) -> List[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT ts, smoke, temp, state FROM measurements WHERE zone=? AND ts>=? ORDER BY ts",
                (zone, time.time() - seconds)).fetchall()
        return [{"ts": r[0], "smoke": r[1], "temp": r[2], "state": r[3]} for r in rows]

    def export_csv(self, out_path: str) -> int:
        with self._lock:
            cur = self._db.execute("SELECT * FROM measurements ORDER BY ts")
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        return len(rows)

    def close(self):
        with self._lock:
            self._db.close()
