from __future__ import annotations

from pathlib import Path

from src.models import ProjectAnalysis, SnapshotRecord
from src.storage import Storage


def test_storage_new_then_update(tmp_path: Path) -> None:
    db_path = tmp_path / "trending.db"
    storage = Storage(db_path)

    run_id = storage.create_run(window="daily", top_n=10)

    project_id, is_new = storage.get_or_create_project("owner/repo")
    assert is_new is True

    previous = storage.get_previous_snapshot(project_id=project_id, window="daily")
    assert previous is None

    snapshot = SnapshotRecord(
        rank=1,
        window="daily",
        repo_full_name="owner/repo",
        description="desc",
        language="Python",
        stars=100,
        forks=20,
        open_issues=5,
        watchers=10,
        pushed_at="2026-03-04T00:00:00Z",
        release_tag="v1.0.0",
        readme_sha="abc123",
        readme_excerpt="README excerpt",
        project_structure="[DIR] src\n[FILE] README.md",
    )

    snapshot_id = storage.create_snapshot(project_id=project_id, run_id=run_id, snapshot=snapshot)
    analysis = ProjectAnalysis(
        summary="这是一个测试项目总结，用于验证存储逻辑。",
        new_project_desc="这是新项目描述。",
        update_intro=None,
        highlights=["亮点1", "亮点2"],
        risks=[],
    )
    storage.create_analysis(snapshot_id=snapshot_id, analysis_type="new", analysis=analysis, model="test-model")

    project_id2, is_new2 = storage.get_or_create_project("owner/repo")
    assert project_id2 == project_id
    assert is_new2 is False

    previous2 = storage.get_previous_snapshot(project_id=project_id, window="daily")
    assert previous2 is not None
    assert previous2.stars == 100
    assert previous2.project_structure is not None

    storage.finish_run(run_id=run_id, success=True)
