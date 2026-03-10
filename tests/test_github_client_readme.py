from __future__ import annotations

from src.github_client import GitHubClient


def test_extract_readme_excerpt_prefers_key_sections() -> None:
    readme = """
# Project

Random intro.

## Features
- f1
- f2

## Usage
do this

## Changelog
v1
""".strip()

    excerpt = GitHubClient._extract_readme_excerpt(readme, max_chars=500)

    assert "## Features" in excerpt
    assert "## Usage" in excerpt
    assert "Random intro." in excerpt


def test_extract_readme_excerpt_truncates() -> None:
    readme = "# Intro\n" + ("a" * 10000)
    excerpt = GitHubClient._extract_readme_excerpt(readme, max_chars=600)
    assert len(excerpt) <= 600
