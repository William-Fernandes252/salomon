"""Smoke tests for Salomon's unified batch worker."""

from salomon_core.settings import SalomonSettings
from salomon_worker.main import main, run_once


def test_worker_run_once_resolves_default_auto_parser() -> None:
    assert run_once() in {"docling", "pdfplumber"}
    assert run_once(SalomonSettings(document_parser="docling")) == "docling"


def test_worker_cli_once_exits_cleanly() -> None:
    assert main([]) == 0
