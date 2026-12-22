"""PostgreSQL 16 RLS-enforced implementation of RealEstateUnderwritingRepository."""

from __future__ import annotations

import uuid
from typing import cast

from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from salomon_api.storage.db import workspace_session
from salomon_api.storage.models import RealEstateUnderwritingRow
from salomon_core.benchmarks import BenchmarkProvenance, PropertySegment
from salomon_core.real_estate import (
    AmortizationSystem,
    RealEstateUnderwritingInput,
    RealEstateUnderwritingRecord,
    RealEstateUnderwritingResult,
    RealEstateUnderwritingSummary,
)


class PostgresRealEstateUnderwritingRepository:
    """Stores immutable Real Estate Underwritings under PostgreSQL FORCE ROW LEVEL SECURITY."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save_underwriting(
        self, record: RealEstateUnderwritingRecord
    ) -> RealEstateUnderwritingRecord:
        row = RealEstateUnderwritingRow(
            underwriting_id=uuid.UUID(record.underwriting_id),
            workspace_id=uuid.UUID(record.workspace_id),
            name=record.name,
            city=record.city,
            property_segment=record.property_segment,
            purchase_price_brl=record.inputs.purchase_price_brl,
            amortization_system=record.inputs.amortization_system,
            holding_period_years=record.inputs.holding_period_years,
            property_real_net_irr_pct=record.result.property_leg.real_net_irr_pct,
            tesouro_real_net_irr_pct=record.result.tesouro_leg.real_net_irr_pct,
            real_spread_vs_tesouro_pct=record.result.property_leg.real_spread_vs_tesouro_pct,
            inputs_payload=record.inputs.model_dump(mode="json"),
            benchmark_provenance_payload=[
                p.model_dump(mode="json") for p in record.benchmark_provenance
            ],
            result_payload=record.result.model_dump(mode="json"),
            warnings_payload=record.warnings,
            calculation_hash=record.calculation_hash,
            created_at=record.created_at,
        )
        async with workspace_session(self._session_factory, record.workspace_id) as session:
            session.add(row)
        return record

    async def get_underwriting(
        self, workspace_id: str, underwriting_id: str
    ) -> RealEstateUnderwritingRecord | None:
        try:
            uw_uuid = uuid.UUID(underwriting_id)
            ws_uuid = uuid.UUID(workspace_id)
        except ValueError:
            return None
        async with workspace_session(self._session_factory, workspace_id) as session:
            stmt = select(RealEstateUnderwritingRow).where(
                RealEstateUnderwritingRow.workspace_id == ws_uuid,
                RealEstateUnderwritingRow.underwriting_id == uw_uuid,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            return RealEstateUnderwritingRecord(
                underwriting_id=str(row.underwriting_id),
                workspace_id=str(row.workspace_id),
                name=row.name,
                city=row.city,
                property_segment=cast(PropertySegment | None, row.property_segment),
                inputs=RealEstateUnderwritingInput.model_validate(row.inputs_payload),
                benchmark_provenance=[
                    BenchmarkProvenance.model_validate(p) for p in row.benchmark_provenance_payload
                ],
                result=RealEstateUnderwritingResult.model_validate(row.result_payload),
                calculation_hash=row.calculation_hash,
                warnings=list(row.warnings_payload),
                created_at=row.created_at,
            )

    async def list_underwritings(
        self, workspace_id: str, *, limit: int = 50
    ) -> list[RealEstateUnderwritingSummary]:
        ws_uuid = uuid.UUID(workspace_id)
        async with workspace_session(self._session_factory, workspace_id) as session:
            stmt = (
                select(RealEstateUnderwritingRow)
                .where(RealEstateUnderwritingRow.workspace_id == ws_uuid)
                .order_by(desc(RealEstateUnderwritingRow.created_at))
                .limit(limit)
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [
                RealEstateUnderwritingSummary(
                    underwriting_id=str(r.underwriting_id),
                    name=r.name,
                    city=r.city,
                    property_segment=cast(PropertySegment | None, r.property_segment),
                    purchase_price_brl=r.purchase_price_brl,
                    amortization_system=cast(AmortizationSystem, r.amortization_system),
                    holding_period_years=r.holding_period_years,
                    property_real_net_irr_pct=r.property_real_net_irr_pct,
                    tesouro_real_net_irr_pct=r.tesouro_real_net_irr_pct,
                    real_spread_vs_tesouro_pct=r.real_spread_vs_tesouro_pct,
                    calculation_hash=r.calculation_hash,
                    created_at=r.created_at,
                )
                for r in rows
            ]

    async def delete_underwriting(self, workspace_id: str, underwriting_id: str) -> bool:
        try:
            uw_uuid = uuid.UUID(underwriting_id)
            ws_uuid = uuid.UUID(workspace_id)
        except ValueError:
            return False
        async with workspace_session(self._session_factory, workspace_id) as session:
            stmt = (
                delete(RealEstateUnderwritingRow)
                .where(
                    RealEstateUnderwritingRow.workspace_id == ws_uuid,
                    RealEstateUnderwritingRow.underwriting_id == uw_uuid,
                )
                .returning(RealEstateUnderwritingRow.underwriting_id)
            )
            deleted = (await session.execute(stmt)).scalar_one_or_none()
            return deleted is not None
