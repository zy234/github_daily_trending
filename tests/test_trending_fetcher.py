from __future__ import annotations

from src.trending_fetcher import TrendingFetcher


class DummyResponse:
    def __init__(self, text: str) -> None:
        self.text = text

    def raise_for_status(self) -> None:
        return None


class DummyClient:
    def __init__(self, *args, **kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def get(self, url: str, params: dict) -> DummyResponse:
        html = """
        <article class="Box-row">
          <h2><a href="/foo/bar">foo/bar</a></h2>
          <p>Test repo</p>
          <span itemprop="programmingLanguage">Python</span>
        </article>
        <article class="Box-row">
          <h2><a href="/abc/def">abc/def</a></h2>
          <p>Second repo</p>
        </article>
        """
        return DummyResponse(html)


def test_fetch_trending(monkeypatch) -> None:
    monkeypatch.setattr("src.trending_fetcher.httpx.Client", DummyClient)

    fetcher = TrendingFetcher(timeout_seconds=1)
    projects = fetcher.fetch(window="daily", top_n=2)

    assert len(projects) == 2
    assert projects[0].repo_full_name == "foo/bar"
    assert projects[0].language == "Python"
    assert projects[1].repo_full_name == "abc/def"
