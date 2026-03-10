# GitHub Daily Trending Agent

抓取 GitHub Trending 前 N 项目（默认 10），结合 GitHub API 增量信息，调用 OpenAI 生成中文分析，并将历史结果持久化到 SQLite。

## 功能

- 支持 `daily` / `weekly` Trending 抓取
- 抓取项目 README 较完整内容并参与分析（非只看摘要）
- 抓取仓库根目录结构并参与分析
- 对每个项目生成结构化分析：总结、亮点、风险
- 自动区分新项目与老项目（老项目生成更新介绍）
- 全量历史快照落库，便于后续追踪
- 支持手动执行与本地定时任务

## 安装

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

## 配置

复制环境变量模板并填写：

```bash
cp .env.example .env
```

后端切换：

- `ANALYZER_BACKEND=openai`（默认，使用 OpenAI API）
- `ANALYZER_BACKEND=codex_exec`（使用本地 `codex exec`）

可选：

- `OPENAI_API_KEY`（当后端是 `openai` 时必填）
- `OPENAI_MODEL`（默认 `gpt-4.1-mini`）
- `CODEX_EXEC_COMMAND`（默认 `codex`）
- `CODEX_EXEC_MODEL`（可选）
- `CODEX_EXEC_TIMEOUT_SECONDS`（默认 `180`）
- `CODEX_EXEC_SKIP_GIT_REPO_CHECK`（默认 `1`，会附加 `--skip-git-repo-check`）
- `GITHUB_TOKEN`（建议配置，提升 GitHub API 配额）
- `DATABASE_PATH`（默认 `data/trending.db`）
- `REQUEST_TIMEOUT_SECONDS`（默认 `20`）

## 使用

手动执行：

```bash
python -m src.main run --window daily --top 10
python -m src.main run --window weekly --top 10
python -m src.main run --window daily --top 10 --backend codex_exec
```

启动定时任务（示例：每天 09:00 跑 daily）：

```bash
python -m src.main schedule --cron "0 9 * * *" --window daily --top 10
python -m src.main schedule --cron "0 9 * * *" --window daily --top 10 --backend codex_exec
```

## 可视化

```bash
streamlit run src/dashboard.py
```

## 数据库表

- `runs`: 每次运行记录
- `projects`: 项目主表（首次/最近出现时间）
- `snapshots`: 项目快照（排行、stars、forks、release、readme_sha/readme_excerpt、project_structure 等）
- `analyses`: LLM 分析内容

## 测试

```bash
pytest
```
