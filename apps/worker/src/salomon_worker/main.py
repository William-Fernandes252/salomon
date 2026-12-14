"""Entrypoint for Salomon's unified worker (--once for EventBridge, --loop for Compose cron)."""

from __future__ import annotations

import argparse
import logging
import time
from collections.abc import Sequence

from salomon_core.settings import SalomonSettings
from salomon_parsing.registry import create_default_registry

logger = logging.getLogger("salomon.worker")


def run_once(settings: SalomonSettings | None = None) -> str:
    """Executes one deterministic worker pass and returns the resolved parser adapter name."""
    runtime_settings = settings or SalomonSettings()
    registry = create_default_registry()
    parser = registry.resolve(runtime_settings.document_parser)
    logger.info(
        "Worker tick complete (mode=%s, edition=%s, parser=%s)",
        runtime_settings.deployment_mode,
        runtime_settings.edition,
        parser.parser_name,
    )
    return parser.parser_name


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="salomon-worker")
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Run continuously on an interval (for self-hosted Docker Compose).",
    )
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=3600,
        help="Sleep duration between ticks when --loop is enabled.",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    if not args.loop:
        run_once()
        return 0

    while True:
        run_once()
        time.sleep(max(args.interval_seconds, 1))


if __name__ == "__main__":
    raise SystemExit(main())
