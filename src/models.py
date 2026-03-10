from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

WindowType = Literal["daily", "weekly"]


@dataclass
class TrendingProject:
    rank: int
    repo_full_name: str
    description: str
    language: Optional[str]


@dataclass
class RepoMetrics:
    stars: int
    forks: int
    open_issues: int
    watchers: int
    pushed_at: Optional[str]
    release_tag: Optional[str]
    readme_sha: Optional[str]
    readme_excerpt: Optional[str]
    project_structure: Optional[str]


@dataclass
class SnapshotRecord:
    rank: int
    window: WindowType
    repo_full_name: str
    description: str
    language: Optional[str]
    stars: int
    forks: int
    open_issues: int
    watchers: int
    pushed_at: Optional[str]
    release_tag: Optional[str]
    readme_sha: Optional[str]
    readme_excerpt: Optional[str]
    project_structure: Optional[str]


@dataclass
class PreviousSnapshot:
    rank: int
    stars: int
    forks: int
    open_issues: int
    watchers: int
    pushed_at: Optional[str]
    release_tag: Optional[str]
    readme_sha: Optional[str]
    readme_excerpt: Optional[str]
    project_structure: Optional[str]
    captured_at: datetime


class ProjectAnalysis(BaseModel):
    summary: str = Field(min_length=10, max_length=400)
    new_project_desc: Optional[str] = Field(default=None, max_length=1200)
    update_intro: Optional[str] = Field(default=None, max_length=1200)
    highlights: List[str] = Field(min_length=2, max_length=4)
    risks: List[str] = Field(default_factory=list, max_length=3)
