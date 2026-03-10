from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Optional

import httpx

from src.analyzer import AnalysisBackend, CodexExecAnalyzer, OpenAIAnalyzer
from src.config import Settings
from src.github_client import GitHubClient
from src.models import PreviousSnapshot, RepoMetrics, SnapshotRecord, WindowType
from src.storage import Storage
from src.trending_fetcher import TrendingFetcher


def _build_analyzer(settings: Settings, backend_override: Optional[str]) -> AnalysisBackend:
    backend = backend_override or settings.analyzer_backend
    if backend == "openai":
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when backend=openai")
        return OpenAIAnalyzer(api_key=settings.openai_api_key, model=settings.openai_model)
    if backend == "codex_exec":
        return CodexExecAnalyzer(
            command=settings.codex_exec_command,
            model=settings.codex_exec_model,
            timeout_seconds=settings.codex_exec_timeout_seconds,
            skip_git_repo_check=settings.codex_exec_skip_git_repo_check,
        )
    raise ValueError(f"Unsupported backend: {backend}")


def run_once(window: WindowType, top_n: int, backend_override: Optional[str] = None) -> None:
    project_root = Path(__file__).resolve().parents[1]
    settings = Settings.from_env(project_root)

    storage = Storage(settings.database_path)
    run_id = storage.create_run(window=window, top_n=top_n)

    try:
        fetcher = TrendingFetcher(timeout_seconds=settings.request_timeout_seconds)
        trending_projects = fetcher.fetch(window=window, top_n=top_n)

        analyzer = _build_analyzer(settings=settings, backend_override=backend_override)

        with GitHubClient(token=settings.github_token, timeout_seconds=settings.request_timeout_seconds) as github_client:
            for project in trending_projects:
                project_id, is_new_project = storage.get_or_create_project(project.repo_full_name)
                previous_snapshot = storage.get_previous_snapshot(project_id=project_id, window=window)
                try:
                    metrics = github_client.get_repo_metrics(project.repo_full_name)
                except httpx.HTTPStatusError as exc:
                    if _is_rate_limit_error(exc):
                        if previous_snapshot is None:
                            logging.warning(
                                "Rate limit reached and no previous snapshot. Skipping %s",
                                project.repo_full_name,
                            )
                            continue
                        metrics = _metrics_from_previous(previous_snapshot)
                        logging.warning(
                            "Rate limit reached. Reusing previous snapshot metrics for %s",
                            project.repo_full_name,
                        )
                    else:
                        raise

                snapshot = SnapshotRecord(
                    rank=project.rank,
                    window=window,
                    repo_full_name=project.repo_full_name,
                    description=project.description,
                    language=project.language,
                    stars=metrics.stars,
                    forks=metrics.forks,
                    open_issues=metrics.open_issues,
                    watchers=metrics.watchers,
                    pushed_at=metrics.pushed_at,
                    release_tag=metrics.release_tag,
                    readme_sha=metrics.readme_sha,
                    readme_excerpt=metrics.readme_excerpt,
                    project_structure=metrics.project_structure,
                )

                analysis = analyzer.analyze(
                    snapshot=snapshot,
                    is_new_project=is_new_project,
                    previous_snapshot=previous_snapshot,
                )

                snapshot_id = storage.create_snapshot(project_id=project_id, run_id=run_id, snapshot=snapshot)
                storage.create_analysis(
                    snapshot_id=snapshot_id,
                    analysis_type="new" if is_new_project else "update",
                    analysis=analysis,
                    model=analyzer.model,
                )

                logging.info("Processed #%s %s (%s)", project.rank, project.repo_full_name, "new" if is_new_project else "update")

        storage.finish_run(run_id=run_id, success=True)
        logging.info("Run %s finished successfully", run_id)
    except Exception as exc:  # pylint: disable=broad-except
        storage.finish_run(run_id=run_id, success=False, error_message=str(exc))
        logging.exception("Run %s failed", run_id)
        raise


def _is_rate_limit_error(exc: httpx.HTTPStatusError) -> bool:
    if exc.response is None:
        return False
    if exc.response.status_code != 403:
        return False
    body = (exc.response.text or "").lower()
    return "rate limit" in body


def _metrics_from_previous(previous: PreviousSnapshot) -> RepoMetrics:
    return RepoMetrics(
        stars=previous.stars,
        forks=previous.forks,
        open_issues=previous.open_issues,
        watchers=previous.watchers,
        pushed_at=previous.pushed_at,
        release_tag=previous.release_tag,
        readme_sha=previous.readme_sha,
        readme_excerpt=previous.readme_excerpt,
        project_structure=previous.project_structure,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GitHub Trending Agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run once")
    run_parser.add_argument("--window", choices=["daily", "weekly"], default="daily")
    run_parser.add_argument("--top", type=int, default=10)
    run_parser.add_argument("--backend", choices=["openai", "codex_exec"], default=None)

    schedule_parser = subparsers.add_parser("schedule", help="Run with local scheduler")
    schedule_parser.add_argument("--cron", required=True, help="Cron expression, e.g. 0 9 * * *")
    schedule_parser.add_argument("--window", choices=["daily", "weekly"], default="daily")
    schedule_parser.add_argument("--top", type=int, default=10)
    schedule_parser.add_argument("--backend", choices=["openai", "codex_exec"], default=None)

    return parser


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "run":
        run_once(window=args.window, top_n=args.top, backend_override=args.backend)
        return

    if args.command == "schedule":
        from src.scheduler import start_scheduler

        start_scheduler(cron_expr=args.cron, window=args.window, top_n=args.top, backend_override=args.backend)
        return

    parser.error(f"Unknown command: {args.command}")


if __name__ == "__main__":
    main()
