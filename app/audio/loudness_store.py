"""The loudness of every song measured so far, in one SQLite file.

A cache like :mod:`app.artwork.cover_store`: it can be deleted at any time, and
each song is measured again when it is next wanted. A row counts only while the
file has the size and the time it had, which also covers a number that a new song
took over from a deleted one.

It keeps two things about a song: its levels along its length, for the seek bar, and
its loudness as a whole, which volume leveling goes by.

Used from several threads, each with a connection of its own.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path


class LoudnessStore:
    def __init__(self, db_path: Path) -> None:
        self._path = Path(db_path)
        self._local = threading.local()

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            try:
                conn = self._open()
            except sqlite3.OperationalError:
                raise
            except sqlite3.DatabaseError:   # not a database: nothing in it is worth keeping
                self._path.unlink(missing_ok=True)
                conn = self._open()
            self._local.conn = conn
        return conn

    def _open(self) -> sqlite3.Connection:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._path)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS loudness ("
                "track_id INTEGER NOT NULL, category TEXT NOT NULL, "
                "size INTEGER NOT NULL, modified INTEGER NOT NULL, levels BLOB NOT NULL, "
                "PRIMARY KEY (track_id, category))"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS integrated ("
                "track_id INTEGER PRIMARY KEY, size INTEGER NOT NULL, modified INTEGER NOT NULL, "
                "lufs REAL NOT NULL)"
            )
            conn.commit()
        except sqlite3.Error:
            conn.close()
            raise
        return conn

    def close(self) -> None:
        """Close the calling thread's connection; another use opens a new one."""
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            self._local.conn = None
            conn.close()

    def get(self, track_id: int, category: str, path: Path) -> bytes | None:
        """The levels of the file at *path*, or None if it is new or has changed."""
        file = path.stat()
        row = self._conn().execute(
            "SELECT levels FROM loudness WHERE track_id = ? AND category = ? AND size = ? AND modified = ?",
            (track_id, category, file.st_size, file.st_mtime_ns),
        ).fetchone()
        return bytes(row[0]) if row is not None else None

    def put(self, track_id: int, category: str, path: Path, levels: bytes) -> None:
        file = path.stat()
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO loudness (track_id, category, size, modified, levels) VALUES (?, ?, ?, ?, ?)",
                (track_id, category, file.st_size, file.st_mtime_ns, levels),
            )

    def all_integrated(self) -> dict[int, tuple[tuple[int, int], float]]:
        """Every song's loudness as a whole, with the size and the time its file had."""
        rows = self._conn().execute("SELECT track_id, size, modified, lufs FROM integrated")
        return {track_id: ((size, modified), lufs) for track_id, size, modified, lufs in rows}

    def put_integrated(self, track_id: int, file: tuple[int, int], lufs: float) -> None:
        with self._conn() as conn:
            conn.execute("INSERT OR REPLACE INTO integrated (track_id, size, modified, lufs) VALUES (?, ?, ?, ?)",
                         (track_id, *file, lufs))
