from __future__ import annotations

import base64
import re
from typing import Optional

import httpx

from src.models import RepoMetrics


class GitHubClient:
    BASE_URL = "https://api.github.com"

    def __init__(self, token: str | None, timeout_seconds: float = 20.0) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "github-daily-trending-agent/0.1",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        self._client = httpx.Client(timeout=timeout_seconds, headers=headers)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "GitHubClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def get_repo_metrics(self, repo_full_name: str) -> RepoMetrics:
        repo_data = self._get_json(f"/repos/{repo_full_name}")

        latest_release_tag = None
        release_response = self._client.get(f"{self.BASE_URL}/repos/{repo_full_name}/releases/latest")
        if release_response.status_code == 200:
            latest_release_tag = release_response.json().get("tag_name")
        elif release_response.status_code not in (404,):
            release_response.raise_for_status()

        readme_sha, readme_excerpt = self._get_readme_info(repo_full_name)
        project_structure = self._get_project_structure(repo_full_name)

        return RepoMetrics(
            stars=int(repo_data.get("stargazers_count", 0)),
            forks=int(repo_data.get("forks_count", 0)),
            open_issues=int(repo_data.get("open_issues_count", 0)),
            watchers=int(repo_data.get("subscribers_count", 0)),
            pushed_at=repo_data.get("pushed_at"),
            release_tag=latest_release_tag,
            readme_sha=readme_sha,
            readme_excerpt=readme_excerpt,
            project_structure=project_structure,
        )

    def _get_json(self, path: str) -> dict:
        response = self._client.get(f"{self.BASE_URL}{path}")
        response.raise_for_status()
        return response.json()

    def _get_readme_info(self, repo_full_name: str) -> tuple[Optional[str], Optional[str]]:
        response = self._client.get(f"{self.BASE_URL}/repos/{repo_full_name}/readme")
        if response.status_code == 404:
            return None, None
        response.raise_for_status()

        payload = response.json()
        raw_content = payload.get("content", "") or ""
        encoding = payload.get("encoding", "")
        sha = payload.get("sha")
        if encoding != "base64" or not raw_content:
            return sha, None

        decoded = base64.b64decode(raw_content).decode("utf-8", errors="ignore")
        excerpt = self._extract_readme_excerpt(decoded)
        return sha, excerpt

    @staticmethod
    def _extract_readme_excerpt(readme_text: str, max_chars: int = 80000) -> str:
        text = readme_text.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not text:
            return ""

        lines = text.split("\n")
        sections: list[str] = []
        section_titles = (
            "about",
            "overview",
            "introduction",
            "features",
            "quick start",
            "getting started",
            "usage",
            "use cases",
            "installation",
        )

        current_block: list[str] = []
        current_title = ""
        for line in lines:
            if line.startswith("#"):
                if current_block and any(key in current_title for key in section_titles):
                    sections.append("\n".join(current_block).strip())
                current_title = line.lstrip("#").strip().lower()
                current_block = [line]
            else:
                current_block.append(line)
        if current_block and any(key in current_title for key in section_titles):
            sections.append("\n".join(current_block).strip())

        head = "\n".join(lines[:220])
        selected = "\n\n".join(sections) if sections else ""
        combined = (head + "\n\n" + selected).strip() if selected else head

        combined = re.sub(r"\n{3,}", "\n\n", combined).strip()
        return combined[:max_chars]

    def _get_project_structure(self, repo_full_name: str, max_entries: int = 120) -> Optional[str]:
        response = self._client.get(f"{self.BASE_URL}/repos/{repo_full_name}/contents")
        if response.status_code == 404:
            return None
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, list):
            return None

        lines: list[str] = []
        for item in payload:
            if len(lines) >= max_entries:
                break
            item_type = item.get("type")
            name = item.get("name")
            if not name or item_type not in ("dir", "file"):
                continue
            prefix = "[DIR]" if item_type == "dir" else "[FILE]"
            lines.append(f"{prefix} {name}")

        if not lines:
            return None
        return "\n".join(lines)
