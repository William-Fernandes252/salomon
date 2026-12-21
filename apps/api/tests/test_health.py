"""Smoke and Python-to-Rust round-trip tests for the Salomon FastAPI app."""

from decimal import Decimal

from fastapi.testclient import TestClient

from salomon_api.main import create_app
from salomon_core.settings import SalomonSettings


def test_health_endpoint_reports_rust_engine_version() -> None:
    client = TestClient(create_app(SalomonSettings(storage_backend="memory")))
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["deployment_mode"] == "self_hosted"
    assert body["edition"] == "mit"
    assert body["engine_version"] == "0.1.0"


def test_net_yield_endpoint_round_trips_rust_decimal_engine() -> None:
    client = TestClient(create_app(SalomonSettings(storage_backend="memory")))
    response = client.post(
        "/api/v1/calculations/net-yield",
        json={
            "principal": "100000",
            "annual_gross_income": "12000",
            "tax_pct": "15",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert Decimal(body["gross_yield_pct"]) == Decimal("12.0000")
    assert Decimal(body["net_yield_pct"]) == Decimal("10.2000")
    assert len(body["calculation_hash"]) == 64


def test_net_yield_rejects_percentage_above_hundred() -> None:
    client = TestClient(create_app(SalomonSettings(storage_backend="memory")))
    response = client.post(
        "/api/v1/calculations/net-yield",
        json={
            "principal": "100000",
            "annual_gross_income": "12000",
            "tax_pct": "150",
        },
    )

    assert response.status_code == 422
