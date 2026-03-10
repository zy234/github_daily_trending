from __future__ import annotations

import json
import sqlite3
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Optional

import streamlit as st


DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "trending.db"


@st.cache_data(ttl=30)
def _fetch_runs(db_path: str, limit: int = 50) -> List[Dict[str, Any]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT id, window, top_n, status, started_at, ended_at, error_message
            FROM runs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@st.cache_data(ttl=30)
def _fetch_run_analysis(db_path: str, run_id: int) -> List[Dict[str, Any]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT
                s.rank,
                s.window,
                p.repo_full_name,
                s.language,
                s.stars,
                s.forks,
                s.open_issues,
                s.watchers,
                s.readme_excerpt,
                s.project_structure,
                a.analysis_type,
                a.summary,
                a.new_project_desc,
                a.update_intro,
                a.highlights_json,
                a.risks_json,
                a.model,
                s.captured_at
            FROM snapshots s
            JOIN projects p ON p.id = s.project_id
            JOIN analyses a ON a.snapshot_id = s.id
            WHERE s.run_id = ?
            ORDER BY s.rank ASC
            """,
            (run_id,),
        ).fetchall()

        parsed: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["highlights"] = json.loads(item.pop("highlights_json") or "[]")
            item["risks"] = json.loads(item.pop("risks_json") or "[]")
            parsed.append(item)
        return parsed
    finally:
        conn.close()


@st.cache_data(ttl=30)
def _fetch_project_history(db_path: str, repo_full_name: str, window: str) -> List[Dict[str, Any]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT
                s.captured_at,
                s.rank,
                s.stars,
                s.forks,
                s.open_issues,
                s.watchers
            FROM snapshots s
            JOIN projects p ON p.id = s.project_id
            WHERE p.repo_full_name = ? AND s.window = ?
            ORDER BY s.captured_at ASC
            """,
            (repo_full_name, window),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _render_header() -> None:
    st.set_page_config(page_title="GitHub Trending Dashboard", layout="wide")
    st.markdown(
        """
        <style>
        :root {
            --bg-1: #f8fbff;
            --bg-2: #ffffff;
            --bg-3: #f6f7fb;
            --ink: #0f172a;
            --card-border: #cfd8e3;
            --panel-bg: #ffffff;
            --panel-shadow: 0 1px 0 rgba(15, 23, 42, 0.04);
            --hero-1: #0f172a;
            --hero-2: #1e293b;
            --hero-3: #334155;
        }

        .stApp, [data-testid="stAppViewContainer"] {
            background: linear-gradient(180deg, var(--bg-1) 0%, var(--bg-2) 45%, var(--bg-3) 100%);
            color: var(--ink);
        }

        [data-testid="stSidebar"] {
            background: var(--panel-bg);
            border-right: 1px solid var(--card-border);
        }

        .hero {
            padding: 18px 22px;
            border-radius: 14px;
            background: linear-gradient(135deg, var(--hero-1) 0%, var(--hero-2) 55%, var(--hero-3) 100%);
            color: #f8fafc;
            margin-bottom: 16px;
            border: 1px solid rgba(255,255,255,0.25);
        }
        .hero h1 {
            margin: 0 0 6px 0;
            font-size: 1.6rem;
            letter-spacing: 0.3px;
        }
        .hero p {
            margin: 0;
            opacity: 0.9;
        }
        .content-card {
            background: var(--panel-bg);
            border: 2px solid var(--card-border);
            border-radius: 12px;
            padding: 12px 14px;
            color: var(--ink);
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
            white-space: pre-wrap;
            max-height: 360px;
            overflow: auto;
            line-height: 1.35;
        }
        [data-testid="stExpander"] {
            border: 2px solid var(--card-border);
            border-radius: 12px;
            background: var(--panel-bg);
            box-shadow: var(--panel-shadow);
            margin-bottom: 8px;
        }

        @media (prefers-color-scheme: dark) {
            :root {
                --bg-1: #0b1220;
                --bg-2: #0f172a;
                --bg-3: #111827;
                --ink: #e2e8f0;
                --card-border: #334155;
                --panel-bg: #111827;
                --panel-shadow: 0 1px 0 rgba(2, 6, 23, 0.6);
                --hero-1: #020617;
                --hero-2: #0f172a;
                --hero-3: #1e293b;
            }
        }
        </style>
        <div class="hero">
            <h1>GitHub Trending Analytics</h1>
            <p>查看每次抓取运行状态、Top 项目分析内容和单项目历史趋势</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_text_card(title: str, content: str, max_len: int) -> None:
    st.write(f"**{title}**")
    safe = escape((content or "")[:max_len]).strip()
    if not safe:
        st.write("暂无")
        return
    st.markdown(f'<div class="content-card">{safe}</div>', unsafe_allow_html=True)


def _render_run_overview(db_path: str) -> Optional[int]:
    runs = _fetch_runs(db_path)
    if not runs:
        st.warning("当前数据库没有运行记录，请先执行一次抓取任务。")
        return None

    total = len(runs)
    success = sum(1 for run in runs if run["status"] == "success")
    failed = total - success

    c1, c2, c3 = st.columns(3)
    c1.metric("Runs", total)
    c2.metric("Success", success)
    c3.metric("Failed", failed)

    with st.container(border=True):
        st.markdown("#### 最近运行记录")
        st.dataframe(runs, width="stretch")

        run_ids = [run["id"] for run in runs]
        latest_success = next((run["id"] for run in runs if run["status"] == "success"), run_ids[0])
        chosen_run_id = st.selectbox("选择要查看的 run_id", options=run_ids, index=run_ids.index(latest_success))
    return chosen_run_id


def _render_run_details(db_path: str, run_id: int) -> None:
    details = _fetch_run_analysis(db_path, run_id)
    if not details:
        st.info("当前 run 暂无 analysis 数据。")
        return

    st.subheader(f"Run #{run_id} 项目理解视图")

    new_count = sum(1 for row in details if row["analysis_type"] == "new")
    update_count = sum(1 for row in details if row["analysis_type"] == "update")
    c1, c2 = st.columns(2)
    c1.metric("New 项目", new_count)
    c2.metric("Update 项目", update_count)

    with st.container(border=True):
        st.markdown("#### 项目是什么 / 有什么用")
        table_rows: List[Dict[str, Any]] = []
        for row in details:
            purpose = row["new_project_desc"] or row["update_intro"] or "暂无"
            table_rows.append(
                {
                    "项目": row["repo_full_name"],
                    "它是什么": row["summary"],
                    "有什么用": purpose[:180],
                    "类型": row["analysis_type"],
                    "语言": row["language"] or "未知",
                }
            )
        st.dataframe(table_rows, width="stretch")

    st.subheader("项目详情（面向理解）")
    for row in details:
        with st.expander(f"#{row['rank']} {row['repo_full_name']} ({row['analysis_type']})", expanded=False):
            st.write(f"**它是什么**: {row['summary']}")
            if row["new_project_desc"]:
                st.write(f"**有什么用（新项目）**: {row['new_project_desc']}")
            if row["update_intro"]:
                st.write(f"**本次有什么变化（老项目）**: {row['update_intro']}")
            if row["readme_excerpt"]:
                _render_text_card("README 关键内容", row["readme_excerpt"], 2500)
            if row["project_structure"]:
                _render_text_card("项目结构（根目录）", row["project_structure"], 1200)
            if row["highlights"]:
                st.write("**亮点**")
                for item in row["highlights"]:
                    st.write(f"- {item}")
            if row["risks"]:
                st.write("**风险/注意点**")
                for item in row["risks"]:
                    st.write(f"- {item}")


def _render_project_history(db_path: str, run_id: int) -> None:
    run_rows = _fetch_run_analysis(db_path, run_id)
    if not run_rows:
        return

    st.subheader("补充：单项目历史趋势")
    repo_options = sorted({row["repo_full_name"] for row in run_rows})
    repo = st.selectbox("选择项目", options=repo_options)
    window = st.selectbox("窗口", options=["daily", "weekly"], index=1)

    history = _fetch_project_history(db_path, repo, window)
    if not history:
        st.info("该项目在所选窗口暂无历史数据。")
        return

    st.write(f"共 {len(history)} 个历史点")
    st.line_chart(history, x="captured_at", y=["stars", "forks", "watchers"], width="stretch")
    st.line_chart(history, x="captured_at", y=["rank"], width="stretch")
    st.dataframe(history, width="stretch")


def main() -> None:
    _render_header()

    st.sidebar.header("配置")
    db_path = st.sidebar.text_input("SQLite 路径", value=str(DEFAULT_DB_PATH))
    if not Path(db_path).exists():
        st.error(f"数据库不存在: {db_path}")
        return

    run_id = _render_run_overview(db_path)
    if run_id is None:
        return

    _render_run_details(db_path, run_id)
    with st.expander("查看排名/指标趋势（可选）", expanded=False):
        _render_project_history(db_path, run_id)


if __name__ == "__main__":
    main()
