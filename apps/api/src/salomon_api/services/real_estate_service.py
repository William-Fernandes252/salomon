"""Application service orchestrating deterministic Rust real estate underwriting & persistence."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import salomon_engine_py as engine
from salomon_core.ports import FIIAuditRepository, RealEstateUnderwritingRepository
from salomon_core.real_estate import (
    FiiBenchmarkInput,
    RealEstateUnderwritingInput,
    RealEstateUnderwritingPreviewResponse,
    RealEstateUnderwritingRecord,
    RealEstateUnderwritingRequest,
    RealEstateUnderwritingResult,
    RealEstateUnderwritingSummary,
)


class UnderwritingNotFoundError(LookupError):
    """Raised when a Real Estate Underwriting snapshot does not exist in the Workspace."""


class RealEstateUnderwritingService:
    """Validates FII audit links, delegates math strictly to Rust, and persists immutable snapshots."""

    def __init__(
        self,
        *,
        repository: RealEstateUnderwritingRepository,
        fii_repository: FIIAuditRepository | None = None,
    ) -> None:
        self._repository = repository
        self._fii_repository = fii_repository

    async def _resolve_fii_benchmarks(
        self,
        workspace_id: str,
        inputs: RealEstateUnderwritingInput,
    ) -> tuple[RealEstateUnderwritingInput, list[str]]:
        warnings: list[str] = []
        resolved: list[FiiBenchmarkInput] = []

        for fii in inputs.fii_benchmarks:
            ticker = fii.ticker.strip().upper()
            if fii.yield_source == "unverified_headline_yield":
                warnings.append(
                    f"{ticker}: uses unverified_headline_yield from market quote (no Workspace FII Monthly Audit linked)."
                )

            if fii.source_audit_id and self._fii_repository is not None:
                audit = await self._fii_repository.get_audit(workspace_id, fii.source_audit_id)
                if audit is None:
                    warnings.append(
                        f"{ticker}: referenced FII Monthly Audit '{fii.source_audit_id}' was not found in this Workspace."
                    )
                    resolved.append(fii.model_copy(update={"ticker": ticker}))
                    continue

                verif = audit.verification
                if verif.yield_verification_status in {
                    "subsidized_distribution",
                    "dre_mismatch",
                    "reported_yield_discrepancy",
                    "negative_recurring_result",
                }:
                    warnings.append(
                        f"{audit.extracted_report.ticker}: linked FII Monthly Audit ({audit.extracted_report.reference_month}) "
                        f"has status '{verif.yield_verification_status}'."
                    )

                if verif.monthly_recurring_yield_pct is not None:
                    # Strictly use verified Recurring Yield — never Headline Distribution.
                    resolved.append(
                        fii.model_copy(
                            update={
                                "ticker": audit.extracted_report.ticker,
                                "monthly_recurring_yield_pct": verif.monthly_recurring_yield_pct,
                                "yield_source": "verified_audit_recurring",
                            }
                        )
                    )
                    continue

                warnings.append(
                    f"{audit.extracted_report.ticker}: linked audit lacks a verified Recurring Yield (missing share price); keeping entered value."
                )
                resolved.append(fii.model_copy(update={"ticker": audit.extracted_report.ticker}))
            else:
                resolved.append(fii.model_copy(update={"ticker": ticker}))

        return (inputs.model_copy(update={"fii_benchmarks": resolved}), warnings)

    @staticmethod
    def _run_rust_engine(inputs: RealEstateUnderwritingInput) -> RealEstateUnderwritingResult:
        input_json = inputs.model_dump_json()
        output_json = engine.underwrite_br_real_estate_json(input_json)
        return RealEstateUnderwritingResult.model_validate_json(output_json)

    async def preview(
        self,
        *,
        workspace_id: str,
        payload: RealEstateUnderwritingRequest,
    ) -> RealEstateUnderwritingPreviewResponse:
        resolved_inputs, warnings = await self._resolve_fii_benchmarks(workspace_id, payload.inputs)
        result = self._run_rust_engine(resolved_inputs)
        return RealEstateUnderwritingPreviewResponse(result=result, warnings=warnings)

    async def create_underwriting(
        self,
        *,
        workspace_id: str,
        payload: RealEstateUnderwritingRequest,
    ) -> RealEstateUnderwritingRecord:
        resolved_inputs, warnings = await self._resolve_fii_benchmarks(workspace_id, payload.inputs)
        result = self._run_rust_engine(resolved_inputs)
        record = RealEstateUnderwritingRecord(
            underwriting_id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            name=payload.name.strip(),
            city=payload.city.strip() if payload.city else None,
            property_segment=payload.property_segment,
            inputs=resolved_inputs,
            benchmark_provenance=payload.benchmark_provenance,
            result=result,
            calculation_hash=result.calculation_hash,
            warnings=warnings,
            created_at=datetime.now(UTC),
        )
        return await self._repository.save_underwriting(record)

    async def list_underwritings(
        self, *, workspace_id: str, limit: int = 50
    ) -> list[RealEstateUnderwritingSummary]:
        return await self._repository.list_underwritings(workspace_id, limit=limit)

    async def get_underwriting(
        self, *, workspace_id: str, underwriting_id: str
    ) -> RealEstateUnderwritingRecord:
        record = await self._repository.get_underwriting(workspace_id, underwriting_id)
        if record is None:
            msg = f"Real Estate Underwriting '{underwriting_id}' not found."
            raise UnderwritingNotFoundError(msg)
        return record

    async def delete_underwriting(self, *, workspace_id: str, underwriting_id: str) -> None:
        deleted = await self._repository.delete_underwriting(workspace_id, underwriting_id)
        if not deleted:
            msg = f"Real Estate Underwriting '{underwriting_id}' not found."
            raise UnderwritingNotFoundError(msg)
