"""Smoke tests for Salomon's unified batch worker."""

from salomon_worker.main import main, run_once


def test_worker_run_once_resolves_default_docling_parser() -> None:
    assert run_once() == "docling"


def test_worker_cli_once_exits_cleanly() -> None:
    assert main([]) == 0
