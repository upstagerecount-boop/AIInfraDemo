"""
Main entry point for AI Operations Monitor.

Usage:
    python -m ai_ops run               # Start scheduler
    python -m ai_ops detect [UC_ID]    # Run detection once
    python -m ai_ops list              # List use cases
"""

import argparse
import asyncio
import logging
import sys

from ai_ops.core.use_case_loader import load_all_use_cases
from ai_ops.scheduler.runner import SchedulerRunner


def setup_logging(verbose: bool = False):
    """Configure logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def cmd_run(args):
    """Start the scheduler."""
    setup_logging(args.verbose)
    runner = SchedulerRunner()
    asyncio.run(runner.start())


def cmd_detect(args):
    """Run detection once."""
    setup_logging(args.verbose)
    runner = SchedulerRunner()
    asyncio.run(runner.run_once(args.use_case))


def cmd_list(args):
    """List all use cases."""
    use_cases = load_all_use_cases()

    if not use_cases:
        print("No use cases found.")
        print("Add YAML files to config/use_cases/ directory.")
        return

    print(f"\nFound {len(use_cases)} use case(s):\n")

    for uc in use_cases:
        schedule_str = ""
        if uc.schedule.type == "interval":
            schedule_str = f"every {uc.schedule.every}"
        elif uc.schedule.type == "cron":
            schedule_str = f"cron: {uc.schedule.cron}"

        print(f"  {uc.id}")
        print(f"    Name: {uc.name}")
        print(f"    Schedule: {schedule_str}")
        print(f"    Collection: {uc.detection.collection}")
        print(f"    Categories: {len(uc.diagnosis.categories)}")
        print()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="AI Operations Monitor - Autonomous incident detection and remediation"
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # run command
    run_parser = subparsers.add_parser("run", help="Start the scheduler")
    run_parser.set_defaults(func=cmd_run)

    # detect command
    detect_parser = subparsers.add_parser("detect", help="Run detection once")
    detect_parser.add_argument(
        "use_case",
        nargs="?",
        help="Specific use case ID to run (default: all)"
    )
    detect_parser.set_defaults(func=cmd_detect)

    # list command
    list_parser = subparsers.add_parser("list", help="List all use cases")
    list_parser.set_defaults(func=cmd_list)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()
