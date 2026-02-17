"""
Scheduler Runner.

Runs detection for all use cases on their configured schedules.
Uses APScheduler for flexible scheduling (intervals and cron).
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from ai_ops.core.config import get_settings
from ai_ops.core.use_case_loader import UseCaseConfig, load_all_use_cases
from ai_ops.llm.client import LLMClient
from ai_ops.llm.mock_client import MockLLMClient
from ai_ops.connectors.mongodb import MongoDBConnector
from ai_ops.workflow.graph import build_workflow


logger = logging.getLogger(__name__)


class SchedulerRunner:
    """
    Manages scheduled execution of use case detection.

    Supports:
    - Interval-based scheduling (every 5m, 10m, 1h, etc.)
    - Cron-based scheduling (standard cron expressions)
    """

    def __init__(self):
        """Initialize scheduler."""
        self.scheduler = AsyncIOScheduler()
        self.llm: Optional[LLMClient] = None
        self.mongo: Optional[MongoDBConnector] = None
        self.use_cases: list[UseCaseConfig] = []

    async def setup(self) -> None:
        """Set up connections and load use cases."""
        import os
        settings = get_settings()

        # Initialize LLM client (use mock if configured)
        use_mock = os.environ.get("USE_MOCK_LLM", "").lower() in ("true", "1", "yes")
        if use_mock:
            logger.info("Using Mock LLM client for testing")
            self.llm = MockLLMClient()
        else:
            self.llm = LLMClient()

        # Initialize MongoDB connector
        self.mongo = MongoDBConnector()
        await self.mongo.connect()

        # Load all use cases
        self.use_cases = load_all_use_cases()
        logger.info(f"Loaded {len(self.use_cases)} use cases")

    async def teardown(self) -> None:
        """Clean up connections."""
        if self.mongo:
            await self.mongo.disconnect()

    def _parse_interval(self, interval_str: str) -> dict:
        """
        Parse interval string to scheduler parameters.

        Supports: 5m, 10m, 30m, 1h, 2h, etc.
        """
        interval_str = interval_str.strip().lower()

        if interval_str.endswith("m"):
            minutes = int(interval_str[:-1])
            return {"minutes": minutes}
        elif interval_str.endswith("h"):
            hours = int(interval_str[:-1])
            return {"hours": hours}
        elif interval_str.endswith("s"):
            seconds = int(interval_str[:-1])
            return {"seconds": seconds}
        else:
            # Default to minutes
            return {"minutes": int(interval_str)}

    def _create_job(self, use_case: UseCaseConfig) -> None:
        """Create a scheduled job for a use case."""
        schedule = use_case.schedule

        # Create the job function
        async def run_use_case():
            await self._run_detection(use_case)

        job_id = f"usecase_{use_case.id}"

        if schedule.type == "interval" and schedule.every:
            interval_params = self._parse_interval(schedule.every)
            trigger = IntervalTrigger(**interval_params)
            self.scheduler.add_job(
                run_use_case,
                trigger=trigger,
                id=job_id,
                name=f"Detection: {use_case.name}",
                replace_existing=True,
            )
            logger.info(f"Scheduled {use_case.id} to run every {schedule.every}")

        elif schedule.type == "cron" and schedule.cron:
            # Parse cron expression (minute hour day month day_of_week)
            parts = schedule.cron.split()
            if len(parts) >= 5:
                trigger = CronTrigger(
                    minute=parts[0],
                    hour=parts[1],
                    day=parts[2],
                    month=parts[3],
                    day_of_week=parts[4],
                )
                self.scheduler.add_job(
                    run_use_case,
                    trigger=trigger,
                    id=job_id,
                    name=f"Detection: {use_case.name}",
                    replace_existing=True,
                )
                logger.info(f"Scheduled {use_case.id} with cron: {schedule.cron}")

    async def _run_detection(self, use_case: UseCaseConfig) -> None:
        """Run detection for a single use case."""
        logger.info(f"Running detection for: {use_case.id}")
        start_time = datetime.utcnow()

        try:
            workflow = build_workflow(use_case, self.llm, self.mongo)

            incident_count = 0
            resolved_count = 0
            escalated_count = 0

            async for final_state in workflow.detect_and_process():
                incident_count += 1
                outcome = final_state.get("outcome", "UNKNOWN")

                if outcome == "SUCCESS":
                    resolved_count += 1
                elif outcome == "ESCALATED":
                    escalated_count += 1

                logger.info(
                    f"Incident {final_state.get('incident_id')}: {outcome}"
                )

            duration = (datetime.utcnow() - start_time).total_seconds()
            logger.info(
                f"Detection complete for {use_case.id}: "
                f"{incident_count} incidents, {resolved_count} resolved, "
                f"{escalated_count} escalated ({duration:.1f}s)"
            )

        except Exception as e:
            logger.error(f"Detection failed for {use_case.id}: {e}", exc_info=True)

    def schedule_all(self) -> None:
        """Schedule all loaded use cases."""
        for use_case in self.use_cases:
            self._create_job(use_case)

    async def run_once(self, use_case_id: Optional[str] = None) -> None:
        """
        Run detection once (for testing or manual trigger).

        Args:
            use_case_id: Specific use case to run, or None for all
        """
        await self.setup()

        try:
            if use_case_id:
                use_cases = [uc for uc in self.use_cases if uc.id == use_case_id]
                if not use_cases:
                    logger.error(f"Use case not found: {use_case_id}")
                    return
            else:
                use_cases = self.use_cases

            for use_case in use_cases:
                await self._run_detection(use_case)

        finally:
            await self.teardown()

    async def start(self) -> None:
        """Start the scheduler."""
        await self.setup()
        self.schedule_all()

        logger.info("Starting scheduler...")
        self.scheduler.start()

        try:
            # Keep running until interrupted
            while True:
                await asyncio.sleep(1)
        except (KeyboardInterrupt, asyncio.CancelledError):
            logger.info("Shutting down scheduler...")
        finally:
            self.scheduler.shutdown()
            await self.teardown()


async def main():
    """Main entry point for scheduler."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    runner = SchedulerRunner()
    await runner.start()


if __name__ == "__main__":
    asyncio.run(main())
