"""Run a single idempotent pass of all CampusTrade scheduled jobs (G-11, T-4)."""

from django.core.management.base import BaseCommand

from scheduler.api import run_jobs_once
from shared_kernel.actor import SYSTEM_ACTOR


class Command(BaseCommand):
    help = "Run all CampusTrade periodic jobs once (idempotent, SYSTEM actor)."

    def handle(self, *args, **options) -> None:
        result = run_jobs_once(actor=SYSTEM_ACTOR)
        self.stdout.write(f"[run_jobs_once] ran_at={result.ran_at.isoformat()}")
        for job in result.jobs:
            status = "OK" if job.ok else f"FAIL ({job.error})"
            self.stdout.write(f"  - {job.job_name}: {status} | {job.detail}")
