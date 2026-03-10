from __future__ import annotations

from datetime import datetime, timezone

from src.main import _metrics_from_previous
from src.models import PreviousSnapshot


def test_metrics_from_previous_snapshot() -> None:
    previous = PreviousSnapshot(
        rank=5,
        stars=123,
        forks=22,
        open_issues=7,
        watchers=9,
        pushed_at="2026-03-05T00:00:00Z",
        release_tag="v1.0.0",
        readme_sha="sha123",
        readme_excerpt="readme excerpt",
        project_structure="[DIR] src\n[FILE] README.md",
        captured_at=datetime.now(timezone.utc),
    )

    metrics = _metrics_from_previous(previous)

    assert metrics.stars == 123
    assert metrics.readme_sha == "sha123"
    assert metrics.project_structure is not None

