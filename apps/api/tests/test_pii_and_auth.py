"""PII redaction, fail-closed auth selection, credential resolution, and performance-fee folding."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from salomon_api.auth import (
    AuthNotConfiguredError,
    EnvironmentCredentialProvider,
    LocalSingleUserAuthProvider,
    create_auth_provider,
)
from salomon_api.extraction.pii import scrub_pii
from salomon_api.main import create_app
from salomon_api.services.fii_audit_service import (
    ExtractionNotConfiguredError,
    FIIAuditService,
    _non_recurring_net_after_performance_fee,
    verify_report_with_rust,
)
from salomon_api.storage.in_memory_fii_repo import (
    InMemoryDocumentStore,
    InMemoryFIIAuditRepository,
)
from salomon_core.domain import GroundedMetric
from salomon_core.fii import FIIExtractedReport
from salomon_core.ports import AuthenticatedMember
from salomon_core.settings import SalomonSettings

FUND_CNPJ = "11.728.688/0001-47"


def test_scrub_pii_redacts_cpf_cnpj_accounts_and_emails() -> None:
    raw = (
        "Cotista 123.456.789-09 joao@example.com CNPJ 12.345.678/0001-95 "
        "Ag. 1234-5 Conta Corrente: 98765-4 C/C 99.887-1"
    )
    scrubbed = scrub_pii(raw)

    for leaked in ("123.456.789-09", "joao@example.com", "12.345.678/0001-95", "1234-5"):
        assert leaked not in scrubbed
    assert "98765-4" not in scrubbed
    assert "99.887-1" not in scrubbed
    assert "[REDACTED-CPF]" in scrubbed
    assert "[REDACTED-CNPJ]" in scrubbed
    assert "[REDACTED-ACCOUNT]" in scrubbed
    assert "[REDACTED-EMAIL]" in scrubbed


def test_scrub_pii_preserves_public_fund_cnpj_only_when_flagged_safe() -> None:
    text = f"Fundo {FUND_CNPJ} e terceiro 12.345.678/0001-95"

    flagged = scrub_pii(text, safe_public_cnpjs=frozenset({"11728688000147"}))
    assert FUND_CNPJ in flagged
    assert "12.345.678/0001-95" not in flagged

    assert FUND_CNPJ not in scrub_pii(text)


def test_oidc_mode_without_provider_fails_closed_and_explicit_provider_wins() -> None:
    settings = SalomonSettings(deployment_mode="saas", auth_mode="oidc")
    with pytest.raises(AuthNotConfiguredError):
        create_auth_provider(settings)
    with pytest.raises(AuthNotConfiguredError):
        create_app(
            settings,
            repository=InMemoryFIIAuditRepository(),
            document_store=InMemoryDocumentStore(),
        )

    class _StubAuth:
        async def authenticate(self, authorization_header: str | None) -> AuthenticatedMember:
            _ = authorization_header
            return AuthenticatedMember(member_id="m", workspace_id="w", role="member")

    stub = _StubAuth()
    assert create_auth_provider(settings, auth_provider=stub) is stub
    assert isinstance(
        create_auth_provider(SalomonSettings(auth_mode="local_single_user")),
        LocalSingleUserAuthProvider,
    )


def test_saas_deployment_rejects_single_user_auth() -> None:
    with pytest.raises(ValidationError):
        SalomonSettings(deployment_mode="saas", auth_mode="local_single_user")


async def test_environment_credential_provider_reports_missing_and_present_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("SALOMON_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    missing = await EnvironmentCredentialProvider(
        SalomonSettings(_env_file=None)
    ).resolve_inference_access("ws", estimated_cost_usd=Decimal("0.5"))
    assert missing.allowed is False
    assert missing.api_key is None
    assert missing.reason is not None

    monkeypatch.setenv("SALOMON_ANTHROPIC_API_KEY", "sk-test")
    configured = await EnvironmentCredentialProvider(
        SalomonSettings(_env_file=None)
    ).resolve_inference_access("ws", estimated_cost_usd=Decimal("0.5"))
    assert configured.allowed is True
    assert configured.api_key == "sk-test"


async def test_service_without_extractor_or_credentials_raises_not_configured() -> None:
    service = FIIAuditService(
        settings=SalomonSettings(document_parser="pdfplumber"),
        repository=InMemoryFIIAuditRepository(),
        document_store=InMemoryDocumentStore(),
    )
    with pytest.raises(ExtractionNotConfiguredError):
        await service.audit_pdf(
            workspace_id="00000000-0000-0000-0000-000000000001",
            pdf_bytes=b"%PDF-1.4\n%%EOF",
            file_name="x.pdf",
        )


def _metric(name: str, value: str | None) -> GroundedMetric:
    return GroundedMetric(
        metric_name=name,
        value=Decimal(value) if value is not None else None,
        unit="BRL",
        currency="BRL",
        period="2026-10",
        status="not_found" if value is None else "ambiguous",
        citations=[],
    )


def test_performance_fee_is_deducted_from_non_recurring_net_result() -> None:
    report = FIIExtractedReport(
        ticker="HGLG11",
        fund_name="Fundo",
        segment="tijolo",
        reference_month="2026-10",
        shares_outstanding=_metric("shares_outstanding", "1000000"),
        recurring_revenues_brl=_metric("recurring_revenues_brl", "1000000.00"),
        recurring_expenses_brl=_metric("recurring_expenses_brl", "120000.00"),
        non_recurring_net_result_brl=_metric("non_recurring_net_result_brl", "170000.00"),
        performance_fee_brl=_metric("performance_fee_brl", "20000.00"),
        reserve_movement_brl=_metric("reserve_movement_brl", "0.00"),
        reported_total_net_result_brl=_metric("reported_total_net_result_brl", "1030000.00"),
        reported_total_net_result_per_share_brl=_metric(
            "reported_total_net_result_per_share_brl", "1.03"
        ),
        headline_distribution_total_brl=_metric("headline_distribution_total_brl", "1030000.00"),
        headline_distribution_per_share_brl=_metric("headline_distribution_per_share_brl", "1.03"),
        closing_share_price_brl=_metric("closing_share_price_brl", "150.00"),
        nav_per_share_brl=_metric("nav_per_share_brl", "160.00"),
        reported_monthly_headline_yield_pct=_metric("reported_monthly_headline_yield_pct", None),
        reported_annualized_headline_yield_pct=_metric(
            "reported_annualized_headline_yield_pct", None
        ),
        reported_monthly_recurring_yield_pct=_metric("reported_monthly_recurring_yield_pct", None),
        reported_annualized_recurring_yield_pct=_metric(
            "reported_annualized_recurring_yield_pct", None
        ),
        physical_vacancy_pct=_metric("physical_vacancy_pct", None),
        financial_vacancy_pct=_metric("financial_vacancy_pct", None),
    )

    assert _non_recurring_net_after_performance_fee(report) == Decimal("150000.00")
    verif = verify_report_with_rust(report, reference_share_price_brl=None)
    assert verif.dre_arithmetic_status == "reconciled"
    assert verif.computed_total_net_result_brl == Decimal("1030000.00")
