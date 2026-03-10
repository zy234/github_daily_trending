from __future__ import annotations

from datetime import datetime, timezone

from src.analyzer import build_diff_text
from src.models import PreviousSnapshot, SnapshotRecord


def test_build_diff_text_with_previous_snapshot() -> None:
    snapshot = SnapshotRecord(
        rank=3,
        window="daily",
        repo_full_name="owner/repo",
        description="desc",
        language="Python",
        stars=120,
        forks=35,
        open_issues=8,
        watchers=12,
        pushed_at="2026-03-03T12:00:00Z",
        release_tag="v1.2.0",
        readme_sha="newsha",
        readme_excerpt="new readme",
        project_structure="[DIR] src\n[FILE] README.md",
    )
    prev = PreviousSnapshot(
        rank=7,
        stars=100,
        forks=30,
        open_issues=10,
        watchers=10,
        pushed_at="2026-03-01T12:00:00Z",
        release_tag="v1.1.0",
        readme_sha="oldsha",
        readme_excerpt="old readme",
        project_structure="[DIR] lib\n[FILE] README.md",
        captured_at=datetime.now(timezone.utc),
    )

    diff = build_diff_text(snapshot, prev)

    assert "rank变化: 4" in diff
    assert "stars变化: 20" in diff
    assert "release变化: v1.1.0 -> v1.2.0" in diff
    assert "README内容有更新" in diff
    assert "项目目录结构可能有变化" in diff


def test_build_diff_text_for_first_seen() -> None:
    snapshot = SnapshotRecord(
        rank=1,
        window="weekly",
        repo_full_name="owner/repo",
        description="",
        language=None,
        stars=1,
        forks=1,
        open_issues=0,
        watchers=0,
        pushed_at=None,
        release_tag=None,
        readme_sha=None,
        readme_excerpt=None,
        project_structure=None,
    )

    diff = build_diff_text(snapshot, None)
    assert "首次出现" in diff
