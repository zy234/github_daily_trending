from __future__ import annotations

import logging
from typing import Optional

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from src.main import run_once
from src.models import WindowType


def start_scheduler(cron_expr: str, window: WindowType, top_n: int, backend_override: Optional[str] = None) -> None:
    scheduler = BlockingScheduler(timezone="UTC")

    def _job() -> None:
        logging.info("Scheduled job started: window=%s top_n=%s", window, top_n)
        run_once(window=window, top_n=top_n, backend_override=backend_override)

    scheduler.add_job(_job, CronTrigger.from_crontab(cron_expr))
    logging.info("Scheduler started with cron=%s", cron_expr)
    scheduler.start()
