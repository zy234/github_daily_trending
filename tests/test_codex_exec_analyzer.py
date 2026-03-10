from __future__ import annotations

import subprocess

from src.analyzer import CodexExecAnalyzer
from src.models import SnapshotRecord


def _sample_snapshot() -> SnapshotRecord:
    return SnapshotRecord(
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
        readme_sha="sha",
        readme_excerpt="excerpt",
        project_structure="[DIR] src\n[FILE] README.md",
    )


def test_codex_exec_analyzer_success_with_wrapped_output(monkeypatch) -> None:
    called = {}

    def _fake_run(*args, **kwargs):
        called["cmd"] = args[0]
        return subprocess.CompletedProcess(
            args=["codex", "exec"],
            returncode=0,
            stdout='noise {"summary":"这是一个足够长的项目总结内容","new_project_desc":"新项目描述内容","update_intro":null,"highlights":["亮点1","亮点2"],"risks":[]} tail',
            stderr="",
        )

    monkeypatch.setattr("src.analyzer.subprocess.run", _fake_run)
    analyzer = CodexExecAnalyzer(command="codex", model=None, timeout_seconds=10)

    analysis = analyzer.analyze(snapshot=_sample_snapshot(), is_new_project=True, previous_snapshot=None)

    assert analysis.new_project_desc is not None
    assert len(analysis.highlights) == 2
    assert "--skip-git-repo-check" in called["cmd"]


def test_codex_exec_analyzer_failure(monkeypatch) -> None:
    def _fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=["codex", "exec"],
            returncode=1,
            stdout="",
            stderr="boom",
        )

    monkeypatch.setattr("src.analyzer.subprocess.run", _fake_run)
    analyzer = CodexExecAnalyzer(command="codex", model=None, timeout_seconds=10)

    try:
        analyzer.analyze(snapshot=_sample_snapshot(), is_new_project=True, previous_snapshot=None)
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert "codex exec failed" in str(exc)
