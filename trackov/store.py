"""Everything the player has done, in one SQLite file, with undo."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from pathlib import Path

QUEST_SEEN = re.compile(r"[0-9a-f]{24}:\w+:([\d.]+)")
SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, label TEXT NOT NULL,
    source TEXT NOT NULL, before TEXT NOT NULL, undone INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS raids (
    id TEXT PRIMARY KEY, map TEXT, started REAL NOT NULL, ended REAL,
    outcome TEXT, note TEXT NOT NULL DEFAULT '', side TEXT, log_side TEXT, log_outcome TEXT);
CREATE TABLE IF NOT EXISTS seen (key TEXT PRIMARY KEY);
"""


def shifted(one: float, other: float) -> bool:
    """The same moment written with the clock in two time zones: whole quarters of an hour apart, to the millisecond."""
    apart = abs(one - other)
    return 1 < apart <= 26 * 3600 and abs(apart - 900 * round(apart / 900)) < .002


class Store:
    """Progress is a flat set of facts (`quest:<id>` -> "done"), so any change can be undone
    by putting back the values it replaced."""

    def __init__(self, path: Path | str):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        if str(path) != ":memory:":
            self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        there = {row[1] for row in self.db.execute("PRAGMA table_info(raids)")}
        for column in ("side", "log_side", "log_outcome"):  # files from before these were kept
            if column not in there:
                self.db.execute(f"ALTER TABLE raids ADD COLUMN {column} TEXT")
        self.version = 0  # goes up with every change
        self.facts = {k: json.loads(v) for k, v in self.db.execute("SELECT key, value FROM facts")}
        self.settled = -1
        self.settle()

    def settle(self) -> None:
        """SQLite writes the last changes to a file beside this one. Put into it often, so that a copy
        of `progress.db` is a whole copy, also after the PC went off."""
        with self.lock:
            if self.db.total_changes != self.settled:
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
                self.settled = self.db.total_changes

    def get(self, key: str, default=None):
        return self.facts.get(key, default)

    def group(self, prefix: str) -> dict:
        size = len(prefix)
        with self.lock:
            return {k[size:]: v for k, v in self.facts.items() if k.startswith(prefix)}

    def _write(self, values: dict) -> None:
        self.version += 1
        for key, value in values.items():
            if value is None:
                self.db.execute("DELETE FROM facts WHERE key = ?", (key,))
                self.facts.pop(key, None)
            else:
                self.db.execute(
                    "INSERT INTO facts VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, json.dumps(value)),
                )
                self.facts[key] = value

    def change(self, label: str, values: dict, source: str = "you", at: float | None = None) -> int | None:
        """Apply new values (None deletes). Returns the change id, or None if nothing moved.
        `at` is when it happened, if that was not now: the logs may tell of last week."""
        with self.lock:
            values = {k: v for k, v in values.items() if self.facts.get(k) != v}
            if not values:
                return None
            before = {k: self.facts.get(k) for k in values}
            return self._together(values, "INSERT INTO changes (at, label, source, before) VALUES (?, ?, ?, ?)",
                                  (at or time.time(), label, source, json.dumps(before)))

    def _together(self, values: dict, *note) -> int:
        """Writes the values and the note about them, or neither: the file may be in use."""
        before = {k: self.facts.get(k) for k in values}
        try:
            self.db.execute("BEGIN")
            self._write(values)
            cursor = self.db.execute(*note)
            self.db.execute("COMMIT")
        except Exception:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            self.version += 1
            for key, value in before.items():
                if value is None:
                    self.facts.pop(key, None)
                else:
                    self.facts[key] = value
            raise
        return cursor.lastrowid

    def keep(self, values: dict) -> None:
        """Settings: written like any other fact, but undo does not touch them."""
        with self.lock:
            self._write(values)

    def undo(self) -> str | None:
        with self.lock:
            row = self.db.execute(
                "SELECT id, label, before FROM changes WHERE undone = 0 ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            self._together(json.loads(row[2]), "UPDATE changes SET undone = 1 WHERE id = ?", (row[0],))
            return row[1]

    def born(self) -> float:
        """When this player started with Trackov: what the game tells of before is history."""
        return self.facts.get("logs:born") or (self.db.execute("SELECT at FROM changes ORDER BY id LIMIT 1").fetchone() or [0.0])[0]

    def last_change(self) -> dict | None:
        row = self.db.execute(
            "SELECT id, label, source, at FROM changes WHERE undone = 0 ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(zip(("id", "label", "source", "at"), row)) if row else None

    def history(self, source: str = "%", limit: int = 2000) -> list[dict]:
        """What was done, the last first. The journal wants what the game told of, on the day it happened."""
        rows = self.db.execute(
            "SELECT id, label, source, at FROM changes WHERE undone = 0 AND source LIKE ? ORDER BY at DESC, id DESC LIMIT ?", (source, limit)
        )
        return [dict(zip(("id", "label", "source", "at"), row)) for row in rows]

    # Raids and log events -------------------------------------------------

    def first_time(self, key: str) -> bool:
        """True once per key, so a log line is never applied twice."""
        with self.lock:
            return self.db.execute("INSERT OR IGNORE INTO seen VALUES (?)", (key,)).rowcount == 1

    def seen_quest(self, quest: str, status: str, at: float) -> bool:
        """Notes a quest event. True if it was known, also when the clock of this PC was in another zone then."""
        with self.lock:
            head = f"{quest}:{status}:"
            known = [float(k[len(head):]) for (k,) in self.db.execute("SELECT key FROM seen WHERE key BETWEEN ? AND ?", (head, head + "~"))]
            return any(shifted(at, other) for other in known) or not self.first_time(f"{head}{at}")

    def save_raid(self, raid: dict) -> None:
        """What the logs tell. Your own word about the side and the end is kept apart, and goes first."""
        with self.lock:
            game = raid["id"].rpartition("-")[0]
            for other, started in self.db.execute("SELECT id, started FROM raids WHERE id BETWEEN ? AND ?", (f"{game}-", f"{game}-~")).fetchall():
                if shifted(raid["started"], started):  # the same one, told with the clock in another zone
                    raid = {**raid, "id": other}
            self.db.execute(
                "INSERT INTO raids (id, map, started, ended, log_side, log_outcome) VALUES (:id, :map, :started, :ended, :side, :fate) "
                "ON CONFLICT(id) DO UPDATE SET map = excluded.map, ended = excluded.ended, "
                "log_side = COALESCE(excluded.log_side, log_side), log_outcome = COALESCE(excluded.log_outcome, log_outcome)",
                {"side": None, "fate": None, **raid},
            )

    def seen(self, key: str) -> bool:
        with self.lock:
            return bool(self.db.execute("SELECT 1 FROM seen WHERE key = ?", (key,)).fetchone())

    def forget(self, at: float, launches: list[str]) -> None:
        """So that what the logs say of the quests from then on counts again."""
        with self.lock:
            late = [k for (k,) in self.db.execute("SELECT key FROM seen") if (m := QUEST_SEEN.fullmatch(k)) and float(m[1]) >= at
                    or k.startswith("whole:") and k.split(":", 2)[2] in launches]
            self.db.executemany("DELETE FROM seen WHERE key = ?", [(k,) for k in late])

    def annotate_raid(self, raid_id: str, outcome: str | None, note: str, side: str | None = None) -> None:
        with self.lock:
            self.db.execute("UPDATE raids SET outcome = ?, note = ?, side = ? WHERE id = ?", (outcome, note, side, raid_id))

    def move_raids(self, places: dict) -> None:
        """Puts the raids of a map under the name of another: {old: new}."""
        with self.lock:
            self.db.executemany("UPDATE raids SET map = ? WHERE map = ?", [(new, old) for old, new in places.items()])

    def remove_raid(self, raid_id: str, gone: bool = True) -> None:
        """Out of the journal, or back in. The game's logs keep telling of it, so it is only marked."""
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO seen VALUES (?)" if gone else "DELETE FROM seen WHERE key = ?", (f"gone:{raid_id}",))

    def raids(self) -> list[dict]:
        rows = self.db.execute("SELECT id, map, started, ended, COALESCE(outcome, log_outcome), note, COALESCE(side, log_side) FROM raids "
                               "WHERE NOT EXISTS (SELECT 1 FROM seen WHERE key = 'gone:' || raids.id) ORDER BY started DESC")
        return [dict(zip(("id", "map", "started", "ended", "outcome", "note", "side"), row)) for row in rows]
