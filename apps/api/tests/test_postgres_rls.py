"""Real PostgreSQL 16 Alembic migration and FORCE ROW LEVEL SECURITY isolation tests."""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError

from salomon_api.services.fii_audit_service import verify_report_with_rust
from salomon_api.storage.db import create_session_factory, provision_workspace, workspace_session
from salomon_api.storage.models import (
    AgentRunAuditRow,
    CitationAnchorRow,
    PrivateDocumentRow,
)
from salomon_api.storage.postgres_fii_repo import PostgresFIIAuditRepository
from salomon_core.domain import CitationAnchor, GroundedMetric
from salomon_core.fii import (
    ExtractionUsageTelemetry,
    FIIExtractedReport,
    FIIMonthlyAuditRecord,
)


def _require_test_database_url() -> str:
    db_url = os.environ.get("SALOMON_TEST_DATABASE_URL", "").strip()
    must_run = os.environ.get("SALOMON_RUN_POSTGRES_TESTS", "").strip() == "1"
    if not db_url:
        if must_run:
            pytest.fail(
                "SALOMON_RUN_POSTGRES_TESTS=1 requires SALOMON_TEST_DATABASE_URL to be set."
            )
        pytest.skip("SALOMON_TEST_DATABASE_URL not set; skipping PostgreSQL RLS test locally.")
    return db_url


def _run_migrations(db_url: str) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    alembic_cfg = Config(str(repo_root / "apps/api/alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(repo_root / "apps/api/migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")


def _sample_report(document_sha256: str) -> FIIExtractedReport:
    anchor = CitationAnchor(
        document_sha256=document_sha256,
        visibility="workspace_private",
        file_name="rls-test.pdf",
        page_number=2,
        cited_text="Receita de Locacao: R$ 1.250.000,00",
        bbox_coords=(0.1, 0.2, 0.7, 0.25),
        bbox_precision="exact_block",
    )

    def m(name: str, val: str | None, unit: str = "BRL") -> GroundedMetric:
        return GroundedMetric(
            metric_name=name,
            value=Decimal(val) if val is not None else None,
            unit=unit,
            currency="BRL" if unit == "BRL" else None,
            period="2026-10",
            status="not_found" if val is None else "verified",
            citations=[] if val is None else [anchor],
        )

    return FIIExtractedReport(
        ticker="HGLG11",
        fund_name="CSHG Logistica FII",
        segment="tijolo",
        reference_month="2026-10",
        shares_outstanding=m("shares_outstanding", "1000000", "shares"),
        recurring_revenues_brl=m("recurring_revenues_brl", "1250000.00"),
        recurring_expenses_brl=m("recurring_expenses_brl", "150000.00"),
        non_recurring_net_result_brl=m("non_recurring_net_result_brl", "0.00"),
        performance_fee_brl=m("performance_fee_brl", "0.00"),
        reserve_movement_brl=m("reserve_movement_brl", "-50000.00"),
        reported_total_net_result_brl=m("reported_total_net_result_brl", "1100000.00"),
        reported_total_net_result_per_share_brl=m(
            "reported_total_net_result_per_share_brl", "1.10"
        ),
        headline_distribution_total_brl=m("headline_distribution_total_brl", "1050000.00"),
        headline_distribution_per_share_brl=m("headline_distribution_per_share_brl", "1.05"),
        closing_share_price_brl=m("closing_share_price_brl", "150.00"),
        nav_per_share_brl=m("nav_per_share_brl", "160.00"),
        reported_monthly_headline_yield_pct=m("reported_monthly_headline_yield_pct", None, "pct"),
        reported_annualized_headline_yield_pct=m(
            "reported_annualized_headline_yield_pct", None, "pct"
        ),
        reported_monthly_recurring_yield_pct=m("reported_monthly_recurring_yield_pct", None, "pct"),
        reported_annualized_recurring_yield_pct=m(
            "reported_annualized_recurring_yield_pct", None, "pct"
        ),
        physical_vacancy_pct=m("physical_vacancy_pct", "4.00", "pct"),
        financial_vacancy_pct=m("financial_vacancy_pct", "3.80", "pct"),
    )


def test_postgres_force_rls_isolates_workspaces() -> None:
    db_url = _require_test_database_url()
    _run_migrations(db_url)

    async def _exercise_rls() -> None:
        engine, session_factory = create_session_factory(db_url)
        try:
            repo = PostgresFIIAuditRepository(session_factory)
            ws_a = str(uuid.uuid4())
            ws_b = str(uuid.uuid4())
            sha256 = uuid.uuid4().hex + uuid.uuid4().hex
            report = _sample_report(sha256)
            await provision_workspace(session_factory, ws_a, name="Workspace A")
            await provision_workspace(session_factory, ws_b, name="Workspace B")

            stored = await repo.save_private_document_and_extraction(
                workspace_id=ws_a,
                document_sha256=sha256,
                file_name="rls-test.pdf",
                s3_key=f"workspaces/{ws_a}/docs/{sha256}.pdf",
                size_bytes=1024,
                page_count=5,
                parser_name="pdfplumber",
                report=report,
            )
            await repo.record_agent_run_audit(
                workspace_id=ws_a,
                workflow_name="fii_relatorio_gerencial_audit",
                usage=ExtractionUsageTelemetry(
                    model_id="claude-sonnet-5-5",
                    input_tokens=100,
                    output_tokens=50,
                    estimated_cost_usd=Decimal("0.000700"),
                ),
            )

            verification = verify_report_with_rust(report, reference_share_price_brl=None)
            audit_id = str(uuid.uuid4())
            await repo.save_audit(
                FIIMonthlyAuditRecord(
                    audit_id=audit_id,
                    workspace_id=ws_a,
                    extraction_id=stored.extraction_id,
                    document_sha256=sha256,
                    file_name="rls-test.pdf",
                    page_count=5,
                    parser_name="pdfplumber",
                    extraction_cache_hit=False,
                    extracted_report=report,
                    verification=verification,
                    created_at=datetime.now(UTC),
                )
            )

            # Workspace A sees all its own records.
            assert await repo.get_cached_extraction(ws_a, sha256) is not None
            assert await repo.get_private_document(ws_a, sha256) is not None
            assert await repo.get_audit(ws_a, audit_id) is not None
            assert len(await repo.list_audits(ws_a)) == 1

            # Workspace B sees ZERO records across all RLS-protected tables.
            assert await repo.get_cached_extraction(ws_b, sha256) is None
            assert await repo.get_private_document(ws_b, sha256) is None
            assert await repo.get_audit(ws_b, audit_id) is None
            assert await repo.list_audits(ws_b) == []

            # Even raw queries without WHERE workspace_id filters return 0 rows under salomon_app RLS.
            async with workspace_session(session_factory, ws_b) as session_b:
                anchors_b = (
                    (
                        await session_b.execute(
                            select(CitationAnchorRow).where(
                                CitationAnchorRow.document_sha256 == sha256
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                runs_b = (await session_b.execute(select(AgentRunAuditRow))).scalars().all()
                assert anchors_b == []
                assert runs_b == []
        finally:
            await engine.dispose()

    asyncio.run(_exercise_rls())


def test_postgres_rls_blocks_cross_tenant_writes_and_public_anchor_planting() -> None:
    db_url = _require_test_database_url()
    _run_migrations(db_url)

    async def _exercise_writes() -> None:
        engine, session_factory = create_session_factory(db_url)
        try:
            ws_a = str(uuid.uuid4())
            ws_b = str(uuid.uuid4())
            sha256 = uuid.uuid4().hex + uuid.uuid4().hex
            await provision_workspace(session_factory, ws_a, name="Workspace A")
            await provision_workspace(session_factory, ws_b, name="Workspace B")
            repo = PostgresFIIAuditRepository(session_factory)
            await repo.save_private_document_and_extraction(
                workspace_id=ws_a,
                document_sha256=sha256,
                file_name="a.pdf",
                s3_key=f"workspaces/{ws_a}/docs/{sha256}.pdf",
                size_bytes=10,
                page_count=1,
                parser_name="pdfplumber",
                report=_sample_report(sha256),
            )

            def _anchor_row(workspace_id: str | None, visibility: str) -> CitationAnchorRow:
                return CitationAnchorRow(
                    anchor_id=uuid.uuid4(),
                    workspace_id=uuid.UUID(workspace_id) if workspace_id else None,
                    document_sha256=sha256,
                    visibility=visibility,
                    file_name="a.pdf",
                    page_number=1,
                    cited_text="quote",
                    bbox_coords=[0.0, 0.0, 1.0, 1.0],
                    bbox_precision="page_fallback",
                    created_at=datetime.now(UTC),
                )

            # Workspace B cannot insert rows owned by Workspace A.
            with pytest.raises(DBAPIError):
                async with workspace_session(session_factory, ws_b) as session_b:
                    session_b.add(
                        PrivateDocumentRow(
                            workspace_id=uuid.UUID(ws_a),
                            document_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                            file_name="planted.pdf",
                            s3_key="planted",
                            size_bytes=1,
                            page_count=1,
                            parser_name="pdfplumber",
                            created_at=datetime.now(UTC),
                        )
                    )
                    await session_b.flush()

            # Members cannot plant `public` anchors that other Workspaces would read.
            with pytest.raises(DBAPIError):
                async with workspace_session(session_factory, ws_b) as session_b:
                    session_b.add(_anchor_row(None, "public"))
                    await session_b.flush()
            with pytest.raises(DBAPIError):
                async with workspace_session(session_factory, ws_b) as session_b:
                    session_b.add(_anchor_row(ws_b, "public"))
                    await session_b.flush()

            # Cross-tenant UPDATE and DELETE affect zero rows.
            async with workspace_session(session_factory, ws_b) as session_b:
                updated_rows = (
                    (
                        await session_b.execute(
                            update(PrivateDocumentRow)
                            .where(PrivateDocumentRow.document_sha256 == sha256)
                            .values(file_name="hijacked.pdf")
                            .returning(PrivateDocumentRow.document_sha256)
                        )
                    )
                    .scalars()
                    .all()
                )
                deleted_rows = (
                    (
                        await session_b.execute(
                            delete(PrivateDocumentRow)
                            .where(PrivateDocumentRow.document_sha256 == sha256)
                            .returning(PrivateDocumentRow.document_sha256)
                        )
                    )
                    .scalars()
                    .all()
                )
                assert updated_rows == []
                assert deleted_rows == []
            meta = await repo.get_private_document(ws_a, sha256)
            assert meta is not None
            assert meta.file_name == "a.pdf"

            # Public anchors are ingested by the schema-owner connection and read by every Workspace.
            public_row = _anchor_row(None, "public")
            async with session_factory() as owner_session:
                async with owner_session.begin():
                    owner_session.add(public_row)
            for workspace_id in (ws_a, ws_b):
                async with workspace_session(session_factory, workspace_id) as session:
                    visible = (
                        (
                            await session.execute(
                                select(CitationAnchorRow).where(
                                    CitationAnchorRow.anchor_id == public_row.anchor_id
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    assert len(visible) == 1

            # A Workspace's private anchors stay invisible to other Workspaces.
            private_row = _anchor_row(ws_a, "workspace_private")
            async with workspace_session(session_factory, ws_a) as session_a:
                session_a.add(private_row)
            async with workspace_session(session_factory, ws_b) as session_b:
                hidden = (
                    (
                        await session_b.execute(
                            select(CitationAnchorRow).where(
                                CitationAnchorRow.anchor_id == private_row.anchor_id
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                assert hidden == []
        finally:
            await engine.dispose()

    asyncio.run(_exercise_writes())
