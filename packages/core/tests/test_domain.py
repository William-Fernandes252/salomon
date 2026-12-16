"""Unit tests for core domain invariants and runtime settings."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from salomon_core.domain import CitationAnchor, GroundedMetric, InvestmentThesis
from salomon_core.settings import SalomonSettings


def test_verified_grounded_metric_requires_value_and_citation() -> None:
    with pytest.raises(ValidationError, match="CitationAnchor"):
        GroundedMetric(
            metric_name="physical_vacancy_pct",
            value=Decimal("4.5"),
            unit="pct",
            period="2026-10",
            status="verified",
            citations=[],
        )


def test_not_found_grounded_metric_rejects_value() -> None:
    with pytest.raises(ValidationError, match="null value"):
        GroundedMetric(
            metric_name="physical_vacancy_pct",
            value=Decimal("4.5"),
            unit="pct",
            period="2026-10",
            status="not_found",
        )


def test_verified_grounded_metric_accepts_valid_citation() -> None:
    anchor = CitationAnchor(
        document_sha256="a" * 64,
        visibility="public",
        file_name="hglg11-2026-10.pdf",
        page_number=3,
        cited_text="Vacancia fisica encerrou o mes em 4,5%.",
        bbox_coords=(0.1, 0.2, 0.8, 0.25),
    )
    metric = GroundedMetric(
        metric_name="physical_vacancy_pct",
        value=Decimal("4.5"),
        unit="pct",
        period="2026-10",
        status="verified",
        citations=[anchor],
    )
    assert metric.value == Decimal("4.5")


def test_investment_thesis_rejects_inverted_fair_value_range() -> None:
    with pytest.raises(ValidationError, match="lower bound"):
        InvestmentThesis(
            thesis_id="th-1",
            workspace_id="ws-1",
            asset_class="BR_FII",
            asset_identifier="HGLG11",
            buy_premises=["High-grade logistics portfolio"],
            fair_value_range=(Decimal("180"), Decimal("150")),
            invalidation_triggers=["physical_vacancy_pct > 15"],
            status="active_tracking",
        )


def test_default_settings_target_self_hosted_mit() -> None:
    settings = SalomonSettings(_env_file=None)
    assert settings.deployment_mode == "self_hosted"
    assert settings.edition == "mit"
    assert settings.storage_backend == "postgres"
    assert settings.document_parser == "auto"
