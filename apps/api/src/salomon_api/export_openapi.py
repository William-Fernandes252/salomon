"""Deterministic OpenAPI JSON exporter for TypeScript client generation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from salomon_api.main import create_app
from salomon_core.settings import SalomonSettings


def export_schema(output_path: Path) -> None:
    """Writes FastAPI's OpenAPI schema with stable key ordering for clean diffs."""
    # The schema does not depend on storage; avoid constructing database or S3 clients.
    application = create_app(SalomonSettings(storage_backend="memory"))
    schema = application.openapi()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(f"{json.dumps(schema, indent=2, sort_keys=True)}\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    target = Path(args[0]) if args else Path("apps/web/src/api/openapi.json")
    export_schema(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
