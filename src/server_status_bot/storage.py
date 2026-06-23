from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path


class MonitorStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def setup(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS points("
                "ts INTEGER NOT NULL, "
                "players INTEGER NOT NULL"
                ")"
            )
            con.execute("CREATE INDEX IF NOT EXISTS idx_points_ts ON points(ts)")
            con.execute(
                "CREATE TABLE IF NOT EXISTS meta("
                "key TEXT PRIMARY KEY, "
                "value TEXT NOT NULL"
                ")"
            )
            con.commit()

    def save_point(self, ts: int, players: int) -> None:
        with closing(self._connect()) as con:
            con.execute("INSERT INTO points(ts, players) VALUES(?, ?)", (ts, players))
            con.commit()

    def points_since(self, seconds_back: int) -> list[tuple[int, int]]:
        cutoff = int(time.time()) - seconds_back
        with closing(self._connect()) as con:
            rows = con.execute(
                "SELECT ts, players FROM points WHERE ts >= ? ORDER BY ts ASC",
                (cutoff,),
            ).fetchall()
        return [(int(ts), int(players)) for ts, players in rows]

    def trim_old(self, keep_seconds: int = 7 * 24 * 3600) -> None:
        cutoff = int(time.time()) - keep_seconds
        with closing(self._connect()) as con:
            con.execute("DELETE FROM points WHERE ts < ?", (cutoff,))
            con.commit()

    def get_meta(self, key: str) -> str | None:
        with closing(self._connect()) as con:
            row = con.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row else None

    def set_meta(self, key: str, value: object) -> None:
        with closing(self._connect()) as con:
            con.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
            con.commit()

