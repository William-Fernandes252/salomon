"""Unified ETL and batch ingestion worker shared across self-hosted Compose and lean AWS."""

from salomon_worker.main import run_once

__all__ = ["run_once"]
