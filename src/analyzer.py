from __future__ import annotations

import json
import subprocess
from typing import Optional, Protocol

from openai import OpenAI

from src.models import PreviousSnapshot, ProjectAnalysis, SnapshotRecord


class AnalysisBackend(Protocol):
    @property
    def model(self) -> str:
        ...

    def analyze(
        self,
        snapshot: SnapshotRecord,
        is_new_project: bool,
        previous_snapshot: Optional[PreviousSnapshot],
    ) -> ProjectAnalysis:
        ...


def build_diff_text(snapshot: SnapshotRecord, previous: Optional[PreviousSnapshot]) -> str:
    if previous is None:
        return "首次出现，无历史记录"

    deltas = {
        "rank": previous.rank - snapshot.rank,
        "stars": snapshot.stars - previous.stars,
        "forks": snapshot.forks - previous.forks,
        "open_issues": snapshot.open_issues - previous.open_issues,
        "watchers": snapshot.watchers - previous.watchers,
    }
    parts = [
        f"rank变化: {deltas['rank']} (正数代表排名上升)",
        f"stars变化: {deltas['stars']}",
        f"forks变化: {deltas['forks']}",
        f"open_issues变化: {deltas['open_issues']}",
        f"watchers变化: {deltas['watchers']}",
    ]

    if previous.release_tag != snapshot.release_tag:
        parts.append(f"release变化: {previous.release_tag or '无'} -> {snapshot.release_tag or '无'}")
    if previous.pushed_at != snapshot.pushed_at:
        parts.append(f"最近提交时间变化: {previous.pushed_at or '无'} -> {snapshot.pushed_at or '无'}")
    if previous.readme_sha != snapshot.readme_sha:
        parts.append("README内容有更新")
    if previous.project_structure != snapshot.project_structure:
        parts.append("项目目录结构可能有变化")

    return "; ".join(parts)


def _build_prompts(
    snapshot: SnapshotRecord,
    is_new_project: bool,
    previous_snapshot: Optional[PreviousSnapshot],
) -> tuple[str, str]:
    diff_text = build_diff_text(snapshot, previous_snapshot)
    system_prompt = (
        "你是资深 GitHub 技术分析师。任务目标是帮助读者理解项目“是什么、解决什么问题、如何使用”。"
        "趋势指标只作为辅助信息，不要让输出被 stars/forks 主导。"
        "输出必须是 JSON 且为中文，不要输出 Markdown。字段必须包含 summary, new_project_desc, update_intro, highlights, risks。"
    )
    user_prompt = (
        f"项目: {snapshot.repo_full_name}\n"
        f"当前窗口: {snapshot.window}\n"
        f"当前排名: {snapshot.rank}\n"
        f"描述: {snapshot.description or '无'}\n"
        f"语言: {snapshot.language or '未知'}\n"
        f"README内容: {(snapshot.readme_excerpt or '无')[:9000]}\n"
        f"项目结构:\n{(snapshot.project_structure or '无')[:2500]}\n"
        f"辅助指标: stars={snapshot.stars}, forks={snapshot.forks}, open_issues={snapshot.open_issues}, watchers={snapshot.watchers}, "
        f"pushed_at={snapshot.pushed_at or '未知'}, release_tag={snapshot.release_tag or '无'}\n"
        f"是否新项目: {'是' if is_new_project else '否'}\n"
        f"与历史对比: {diff_text}\n\n"
        "要求:\n"
        "1) summary: 重点回答项目是什么、核心能力和典型使用场景，避免只讲热度。\n"
        "2) 如果是新项目，new_project_desc 必填，写清目标用户、落地场景、上手方式；update_intro 置空。\n"
        "3) 如果是老项目，update_intro 必填，优先解释功能/文档/结构层面的变化及意义；new_project_desc 置空。\n"
        "4) highlights: 2-4 条，优先功能点、架构特点、易用性。\n"
        "5) risks: 0-3 条，可包含成熟度、维护风险、学习成本。"
    )
    return system_prompt, user_prompt


def _extract_json_text(raw_output: str) -> str:
    text = raw_output.strip()
    if not text:
        raise ValueError("Empty LLM output")

    try:
        json.loads(text)
        return text
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    while start != -1:
        depth = 0
        for idx in range(start, len(text)):
            char = text[idx]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start : idx + 1]
                    try:
                        json.loads(candidate)
                        return candidate
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)

    raise ValueError("No valid JSON object found in model output")


def _validate_analysis(is_new_project: bool, raw: str) -> ProjectAnalysis:
    payload = json.loads(_extract_json_text(raw))
    analysis = ProjectAnalysis.model_validate(payload)
    if is_new_project and not analysis.new_project_desc:
        raise ValueError("new project analysis missing new_project_desc")
    if not is_new_project and not analysis.update_intro:
        raise ValueError("existing project analysis missing update_intro")
    return analysis


class OpenAIAnalyzer:
    def __init__(self, api_key: str, model: str) -> None:
        self._model = model
        self._client = OpenAI(api_key=api_key)

    @property
    def model(self) -> str:
        return self._model

    def analyze(
        self,
        snapshot: SnapshotRecord,
        is_new_project: bool,
        previous_snapshot: Optional[PreviousSnapshot],
    ) -> ProjectAnalysis:
        system_prompt, user_prompt = _build_prompts(snapshot, is_new_project, previous_snapshot)

        response = self._client.chat.completions.create(
            model=self._model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        raw = response.choices[0].message.content or "{}"
        return _validate_analysis(is_new_project, raw)


class CodexExecAnalyzer:
    def __init__(
        self,
        command: str,
        model: Optional[str] = None,
        timeout_seconds: float = 180,
        skip_git_repo_check: bool = True,
    ) -> None:
        self._command = command.strip() or "codex"
        self._model = model or "codex-exec"
        self._timeout_seconds = timeout_seconds
        self._skip_git_repo_check = skip_git_repo_check

    @property
    def model(self) -> str:
        return self._model

    def analyze(
        self,
        snapshot: SnapshotRecord,
        is_new_project: bool,
        previous_snapshot: Optional[PreviousSnapshot],
    ) -> ProjectAnalysis:
        system_prompt, user_prompt = _build_prompts(snapshot, is_new_project, previous_snapshot)
        prompt = f"{system_prompt}\n\n{user_prompt}"

        cmd = [self._command, "exec", prompt]
        if self._skip_git_repo_check:
            cmd.append("--skip-git-repo-check")
        if self._model and self._model != "codex-exec":
            cmd.extend(["-m", self._model])

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=self._timeout_seconds,
            check=False,
        )

        if result.returncode != 0:
            stderr = (result.stderr or "").strip()
            raise RuntimeError(f"codex exec failed (code={result.returncode}): {stderr}")

        return _validate_analysis(is_new_project, result.stdout or "")
