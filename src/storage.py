from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.models import PreviousSnapshot, ProjectAnalysis, SnapshotRecord, WindowType


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Storage:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.database_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    window TEXT NOT NULL,
                    top_n INTEGER NOT NULL,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    status TEXT NOT NULL,
                    error_message TEXT
                );

                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    repo_full_name TEXT NOT NULL UNIQUE,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    run_id INTEGER NOT NULL,
                    window TEXT NOT NULL,
                    rank INTEGER NOT NULL,
                    stars INTEGER NOT NULL,
                    forks INTEGER NOT NULL,
                    open_issues INTEGER NOT NULL,
                    watchers INTEGER NOT NULL,
                    language TEXT,
                    description TEXT,
                    pushed_at TEXT,
                    release_tag TEXT,
                    readme_sha TEXT,
                    readme_excerpt TEXT,
                    project_structure TEXT,
                    captured_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id),
                    FOREIGN KEY(run_id) REFERENCES runs(id)
                );

                CREATE TABLE IF NOT EXISTS analyses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    snapshot_id INTEGER NOT NULL,
                    analysis_type TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    new_project_desc TEXT,
                    update_intro TEXT,
                    highlights_json TEXT NOT NULL,
                    risks_json TEXT NOT NULL,
                    model TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(snapshot_id) REFERENCES snapshots(id)
                );
                """
            )
            if not self._column_exists(conn, "snapshots", "readme_sha"):
                conn.execute("ALTER TABLE snapshots ADD COLUMN readme_sha TEXT")
            if not self._column_exists(conn, "snapshots", "readme_excerpt"):
                conn.execute("ALTER TABLE snapshots ADD COLUMN readme_excerpt TEXT")
            if not self._column_exists(conn, "snapshots", "project_structure"):
                conn.execute("ALTER TABLE snapshots ADD COLUMN project_structure TEXT")

    def create_run(self, window: WindowType, top_n: int) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO runs (window, top_n, started_at, status)
                VALUES (?, ?, ?, 'running')
                """,
                (window, top_n, utc_now()),
            )
            return int(cur.lastrowid)

    def finish_run(self, run_id: int, success: bool, error_message: Optional[str] = None) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE runs
                SET ended_at = ?, status = ?, error_message = ?
                WHERE id = ?
                """,
                (utc_now(), "success" if success else "failed", error_message, run_id),
            )

    def get_or_create_project(self, repo_full_name: str) -> tuple[int, bool]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id FROM projects WHERE repo_full_name = ?",
                (repo_full_name,),
            ).fetchone()
            now = utc_now()
            if row:
                conn.execute(
                    "UPDATE projects SET last_seen_at = ?, is_active = 1 WHERE id = ?",
                    (now, row["id"]),
                )
                return int(row["id"]), False

            cur = conn.execute(
                """
                INSERT INTO projects (repo_full_name, first_seen_at, last_seen_at, is_active)
                VALUES (?, ?, ?, 1)
                """,
                (repo_full_name, now, now),
            )
            return int(cur.lastrowid), True

    def get_previous_snapshot(self, project_id: int, window: WindowType) -> Optional[PreviousSnapshot]:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT rank, stars, forks, open_issues, watchers, pushed_at, release_tag, readme_sha, readme_excerpt, project_structure, captured_at
                FROM snapshots
                WHERE project_id = ? AND window = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (project_id, window),
            ).fetchone()
            if not row:
                return None

            return PreviousSnapshot(
                rank=int(row["rank"]),
                stars=int(row["stars"]),
                forks=int(row["forks"]),
                open_issues=int(row["open_issues"]),
                watchers=int(row["watchers"]),
                pushed_at=row["pushed_at"],
                release_tag=row["release_tag"],
                readme_sha=row["readme_sha"],
                readme_excerpt=row["readme_excerpt"],
                project_structure=row["project_structure"],
                captured_at=datetime.fromisoformat(row["captured_at"]),
            )

    def create_snapshot(self, project_id: int, run_id: int, snapshot: SnapshotRecord) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO snapshots (
                    project_id, run_id, window, rank, stars, forks, open_issues,
                    watchers, language, description, pushed_at, release_tag, readme_sha, readme_excerpt, project_structure, captured_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    run_id,
                    snapshot.window,
                    snapshot.rank,
                    snapshot.stars,
                    snapshot.forks,
                    snapshot.open_issues,
                    snapshot.watchers,
                    snapshot.language,
                    snapshot.description,
                    snapshot.pushed_at,
                    snapshot.release_tag,
                    snapshot.readme_sha,
                    snapshot.readme_excerpt,
                    snapshot.project_structure,
                    utc_now(),
                ),
            )
            return int(cur.lastrowid)

    def _column_exists(self, conn: sqlite3.Connection, table_name: str, column_name: str) -> bool:
        rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return any(row["name"] == column_name for row in rows)

    def create_analysis(
        self,
        snapshot_id: int,
        analysis_type: str,
        analysis: ProjectAnalysis,
        model: str,
    ) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO analyses (
                    snapshot_id, analysis_type, summary, new_project_desc, update_intro,
                    highlights_json, risks_json, model, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    analysis_type,
                    analysis.summary,
                    analysis.new_project_desc,
                    analysis.update_intro,
                    json.dumps(analysis.highlights, ensure_ascii=False),
                    json.dumps(analysis.risks, ensure_ascii=False),
                    model,
                    utc_now(),
                ),
            )
            return int(cur.lastrowid)
