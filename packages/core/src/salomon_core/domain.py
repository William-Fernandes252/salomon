"""Core Pydantic domain models aligned with GLOSSARY.md."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

AssetClass = Literal[
    "US_EQUITY",
    "BR_EQUITY",
    "BR_FII",
    "DIRECT_BR_REAL_ESTATE",
    "BR_FIXED_INCOME",
    "US_FIXED_INCOME",
]

ThesisAssetClass = Literal[
    "US_EQUITY",
    "BR_EQUITY",
    "BR_FII",
    "DIRECT_BR_REAL_ESTATE",
]

ThesisSignal = Literal[
    "aligned_with_thesis",
    "monitor_mixed",
    "invalidation_flagged",
]

PercentagePoints = Annotated[Decimal, Field(ge=Decimal("0"), le=Decimal("100"))]
NormalizedCoord = Annotated[float, Field(ge=0.0, le=1.0)]
BBoxPrecision = Literal["exact_block", "page_fallback"]


class Portfolio(BaseModel):
    """Named collection of Holdings and Ledger Entries inside a Workspace."""

    portfolio_id: str
    workspace_id: str
    name: str = Field(min_length=1, max_length=120)
    base_currency: Literal["BRL", "USD"] = "BRL"


class CitationAnchor(BaseModel):
    """Verbatim passage linked to a page and normalized coordinate region in a source."""

    document_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    visibility: Literal["public", "workspace_private"]
    file_name: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    cited_text: str = Field(min_length=1)
    bbox_coords: tuple[NormalizedCoord, NormalizedCoord, NormalizedCoord, NormalizedCoord]
    bbox_precision: BBoxPrecision = "exact_block"


class GroundedMetric(BaseModel):
    """Source-extracted quantitative value with explicit verification status and citations."""

    metric_name: str = Field(min_length=1)
    value: Decimal | None = None
    unit: str = Field(min_length=1)
    currency: Literal["BRL", "USD"] | None = None
    period: str = Field(min_length=1)
    status: Literal["verified", "not_found", "ambiguous"]
    citations: list[CitationAnchor] = Field(default_factory=list)

    @model_validator(mode="after")
    def verify_grounding_consistency(self) -> GroundedMetric:
        if self.status == "verified" and (self.value is None or not self.citations):
            msg = "Status 'verified' requires a non-null value and at least one CitationAnchor."
            raise ValueError(msg)
        if self.status == "not_found" and self.value is not None:
            msg = "Status 'not_found' must have a null value."
            raise ValueError(msg)
        return self


class InvestmentThesis(BaseModel):
    """Workspace-scoped record of buy premises, fair-value range, and Invalidation Triggers."""

    thesis_id: str
    workspace_id: str
    asset_class: ThesisAssetClass
    asset_identifier: str = Field(min_length=1)
    buy_premises: list[str] = Field(min_length=1)
    fair_value_range: tuple[Decimal, Decimal]
    invalidation_triggers: list[str] = Field(min_length=1)
    status: Literal["active_tracking", "invalidated", "exited", "under_review"]

    @model_validator(mode="after")
    def verify_fair_value_bounds(self) -> InvestmentThesis:
        low, high = self.fair_value_range
        if low > high:
            msg = "fair_value_range lower bound must not exceed upper bound."
            raise ValueError(msg)
        return self


class ICMemoArtifact(BaseModel):
    """Point-in-time Investment Committee report with neutral thesis_signal."""

    memo_id: str
    workspace_id: str
    thesis_id: str
    thesis_signal: ThesisSignal
    bull_case: str = Field(min_length=1)
    bear_case_rebuttal: str = Field(min_length=1)
    opportunity_cost_table: dict[str, Decimal]
    verified_calculations_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    citations: list[CitationAnchor] = Field(default_factory=list)
