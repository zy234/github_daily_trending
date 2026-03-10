from __future__ import annotations

import httpx
from bs4 import BeautifulSoup

from src.models import TrendingProject, WindowType


class TrendingFetcher:
    BASE_URL = "https://github.com/trending"

    def __init__(self, timeout_seconds: float = 20.0) -> None:
        self._timeout_seconds = timeout_seconds

    def fetch(self, window: WindowType, top_n: int) -> list[TrendingProject]:
        params = {"since": window}
        headers = {
            "User-Agent": "github-daily-trending-agent/0.1",
            "Accept": "text/html,application/xhtml+xml",
        }
        with httpx.Client(timeout=self._timeout_seconds, follow_redirects=True, headers=headers) as client:
            response = client.get(self.BASE_URL, params=params)
            response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        cards = soup.select("article.Box-row")
        projects: list[TrendingProject] = []

        for rank, card in enumerate(cards, start=1):
            repo_link = card.select_one("h2 a")
            if repo_link is None:
                continue

            href = (repo_link.get("href") or "").strip()
            if not href:
                continue

            normalized = href.strip("/")
            if normalized.count("/") != 1:
                continue

            desc_node = card.select_one("p")
            lang_node = card.select_one('[itemprop="programmingLanguage"]')

            description = desc_node.get_text(" ", strip=True) if desc_node else ""
            language = lang_node.get_text(" ", strip=True) if lang_node else None

            projects.append(
                TrendingProject(
                    rank=rank,
                    repo_full_name=normalized,
                    description=description,
                    language=language,
                )
            )

            if len(projects) >= top_n:
                break

        if len(projects) < top_n:
            raise RuntimeError(f"Trending parse failed: expected at least {top_n}, got {len(projects)}")

        return projects
