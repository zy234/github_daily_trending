from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


DEFAULT_ENV_FILE = ".env"


def _load_dotenv(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return

    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass
class Settings:
    openai_api_key: Optional[str]
    openai_model: str
    github_token: Optional[str]
    database_path: Path
    request_timeout_seconds: float
    analyzer_backend: str
    codex_exec_command: str
    codex_exec_model: Optional[str]
    codex_exec_timeout_seconds: float
    codex_exec_skip_git_repo_check: bool

    @classmethod
    def from_env(cls, root_dir: Path) -> "Settings":
        _load_dotenv(root_dir / DEFAULT_ENV_FILE)

        backend = os.getenv("ANALYZER_BACKEND", "openai").strip() or "openai"
        if backend not in ("openai", "codex_exec"):
            raise ValueError("ANALYZER_BACKEND must be 'openai' or 'codex_exec'")

        api_key = os.getenv("OPENAI_API_KEY", "").strip() or None
        if backend == "openai" and not api_key:
            raise ValueError("OPENAI_API_KEY is required when ANALYZER_BACKEND=openai")

        db_path_value = os.getenv("DATABASE_PATH", "data/trending.db").strip() or "data/trending.db"
        db_path = (root_dir / db_path_value).resolve() if not Path(db_path_value).is_absolute() else Path(db_path_value)

        return cls(
            openai_api_key=api_key,
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip() or "gpt-4.1-mini",
            github_token=os.getenv("GITHUB_TOKEN", "").strip() or None,
            database_path=db_path,
            request_timeout_seconds=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "20")),
            analyzer_backend=backend,
            codex_exec_command=os.getenv("CODEX_EXEC_COMMAND", "codex").strip() or "codex",
            codex_exec_model=os.getenv("CODEX_EXEC_MODEL", "").strip() or None,
            codex_exec_timeout_seconds=float(os.getenv("CODEX_EXEC_TIMEOUT_SECONDS", "180")),
            codex_exec_skip_git_repo_check=(os.getenv("CODEX_EXEC_SKIP_GIT_REPO_CHECK", "1").strip() not in ("0", "false", "False")),
        )
