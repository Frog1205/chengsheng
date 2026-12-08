"""SQLite history and on-disk audio."""

from __future__ import annotations

import sqlite3
import time
import uuid
from pathlib import Path


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.audio_dir = root / "audio"
        self.tmp_dir = root / "tmp"
        self.cache_dir = root / "cache"
        for path in (self.audio_dir, self.tmp_dir, self.cache_dir):
            path.mkdir(parents=True, exist_ok=True)
        self.db_path = root / "studio.sqlite"
        self._init()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    title TEXT NOT NULL,
                    preset_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    voice_id TEXT NOT NULL,
                    voice_name TEXT NOT NULL,
                    rate_pct INTEGER NOT NULL,
                    pitch_hz INTEGER NOT NULL,
                    volume_pct INTEGER NOT NULL,
                    style_instruction TEXT NOT NULL,
                    script TEXT NOT NULL,
                    duration_ms INTEGER NOT NULL,
                    srt TEXT NOT NULL,
                    notes TEXT NOT NULL
                )
                """
            )

    def cleanup_tmp(self, max_age_hours: int = 24) -> None:
        cutoff = time.time() - max_age_hours * 3600
        for path in self.tmp_dir.glob("*"):
            try:
                if path.is_file() and path.stat().st_mtime < cutoff:
                    path.unlink()
            except OSError:
                continue

    def new_id(self) -> str:
        return uuid.uuid4().hex[:16]

    def save_job(self, record: dict) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO jobs (
                    id, created_at, title, preset_id, provider, voice_id, voice_name,
                    rate_pct, pitch_hz, volume_pct, style_instruction, script,
                    duration_ms, srt, notes
                ) VALUES (
                    :id, :created_at, :title, :preset_id, :provider, :voice_id, :voice_name,
                    :rate_pct, :pitch_hz, :volume_pct, :style_instruction, :script,
                    :duration_ms, :srt, :notes
                )
                """,
                record,
            )

    def list_jobs(self, limit: int = 30) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, created_at, title, preset_id, provider, voice_id, voice_name,
                       duration_ms, rate_pct, pitch_hz
                FROM jobs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_job(self, job_id: str) -> dict | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    def delete_job(self, job_id: str) -> bool:
        job = self.get_job(job_id)
        if not job:
            return False
        for suffix in (".wav", ".mp3"):
            path = self.audio_dir / f"{job_id}{suffix}"
            path.unlink(missing_ok=True)
        with self._connect() as connection:
            connection.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        return True
