"""Workspace-scoped in-memory RealEstateUnderwritingRepository for local dev & tests."""

from __future__ import annotations

from salomon_core.real_estate import RealEstateUnderwritingRecord, RealEstateUnderwritingSummary


class InMemoryRealEstateUnderwritingRepository:
    """In-memory implementation mirroring PostgreSQL RLS isolation by workspace_id."""

    def __init__(self) -> None:
        self._records: dict[tuple[str, str], RealEstateUnderwritingRecord] = {}

    async def save_underwriting(
        self, record: RealEstateUnderwritingRecord
    ) -> RealEstateUnderwritingRecord:
        self._records[(record.workspace_id, record.underwriting_id)] = record
        return record

    async def get_underwriting(
        self, workspace_id: str, underwriting_id: str
    ) -> RealEstateUnderwritingRecord | None:
        return self._records.get((workspace_id, underwriting_id))

    async def list_underwritings(
        self, workspace_id: str, *, limit: int = 50
    ) -> list[RealEstateUnderwritingSummary]:
        items = [r for (ws_id, _), r in self._records.items() if ws_id == workspace_id]
        items.sort(key=lambda r: r.created_at, reverse=True)
        return [
            RealEstateUnderwritingSummary(
                underwriting_id=r.underwriting_id,
                name=r.name,
                city=r.city,
                property_segment=r.property_segment,
                purchase_price_brl=r.inputs.purchase_price_brl,
                amortization_system=r.inputs.amortization_system,
                holding_period_years=r.inputs.holding_period_years,
                property_real_net_irr_pct=r.result.property_leg.real_net_irr_pct,
                tesouro_real_net_irr_pct=r.result.tesouro_leg.real_net_irr_pct,
                real_spread_vs_tesouro_pct=r.result.property_leg.real_spread_vs_tesouro_pct,
                calculation_hash=r.calculation_hash,
                created_at=r.created_at,
            )
            for r in items[:limit]
        ]

    async def delete_underwriting(self, workspace_id: str, underwriting_id: str) -> bool:
        return self._records.pop((workspace_id, underwriting_id), None) is not None
