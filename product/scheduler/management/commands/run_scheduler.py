"""Long-running CampusTrade scheduler loop (~60 s interval, no Celery/cron — G-11)."""

import time

from django.conf import settings
from django.core.management.base import BaseCommand

from scheduler.api import run_jobs_once
from shared_kernel.actor import SYSTEM_ACTOR


class Command(BaseCommand):
    help = (
        "Run CampusTrade scheduled jobs in a loop (default 60 s). "
        "Press Ctrl+C to stop."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--interval",
            type=float,
            default=float(getattr(settings, "SCHEDULER_POLL_SECONDS", 60)),
            help="Seconds to sleep between job cycles (default: SCHEDULER_POLL_SECONDS).",
        )
        parser.add_argument(
            "--max-cycles",
            type=int,
            default=0,
            help="Optional maximum number of cycles before exiting (0 = run forever).",
        )

    def handle(self, *args, **options) -> None:
        interval: float = max(0.0, float(options["interval"]))
        max_cycles: int = max(0, int(options["max_cycles"]))
        cycles = 0

        self.stdout.write(
            f"[run_scheduler] starting (interval={interval}s, "
            f"max_cycles={'unlimited' if max_cycles == 0 else max_cycles})"
        )
        try:
            while True:
                cycles += 1
                result = run_jobs_once(actor=SYSTEM_ACTOR)
                summary = ", ".join(
                    f"{j.job_name}={'ok' if j.ok else 'fail'}({j.detail})"
                    for j in result.jobs
                )
                self.stdout.write(
                    f"[run_scheduler] cycle={cycles} at={result.ran_at.isoformat()} | {summary}"
                )
                if max_cycles and cycles >= max_cycles:
                    break
                if interval > 0:
                    time.sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write("[run_scheduler] stopped cleanly via KeyboardInterrupt.")
