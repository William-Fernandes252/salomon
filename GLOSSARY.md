# Salomon

A multi-asset investment research and underwriting workbench spanning US and Brazilian equities, Brazilian real estate investment funds (FIIs), direct Brazilian physical real estate, and fixed income. Salomon operates strictly as a user-parameterized research and calculation tool, never as a personalized investment advisor or trade execution venue.

## Language

### Tenancy & Portfolio Structure

**Workspace**:
An isolated tenant space that owns Portfolios, Investment Theses, IC Memos, Private Documents, and usage budgets.
_Avoid_: Tenant, organization, account

**Member**:
An authenticated person belonging to a Workspace.
_Avoid_: User, client, account

**Portfolio**:
A named collection of Holdings and Ledger Entries within a Workspace, eligible for consolidated rollup alongside other Portfolios in the same Workspace.
_Avoid_: Account, wallet, bucket

**Asset**:
A tracked financial instrument or direct Brazilian property belonging to one of six classes: US equity, Brazilian equity, Brazilian FII, direct Brazilian real estate, Brazilian fixed income, or US fixed income.
_Avoid_: Security, ticker, stock, property (when referring generically across classes)

**Holding**:
The current quantity, cost basis, and valuation of an Asset inside a Portfolio, derived from its Ledger Entries.
_Avoid_: Position, balance, lot

**Ledger Entry**:
An immutable, append-only financial event affecting a Portfolio, such as a buy, sell, dividend, JCP distribution, coupon, tax, fee, split, debt amortization, or capital expenditure.
_Avoid_: Transaction, trade, movement

### Sources & Grounding

**Public Filing**:
A publicly issued regulatory report or market disclosure shared across all Workspaces, such as a 10-K, 10-Q, DFP, ITR, FII *Relatório Gerencial*, or *Fato Relevante*.
_Avoid_: Document (unqualified), PDF

**Private Document**:
A file uploaded by a Member and visible strictly within a single Workspace, such as a property prospectus, lease agreement, or brokerage statement.
_Avoid_: Attachment, upload, filing

**Citation Anchor**:
A verbatim passage tied to a specific page and normalized coordinate region within a Public Filing or Private Document.
_Avoid_: Reference, footnote, source link

**Grounded Metric**:
A quantitative value extracted from sources carrying an explicit period, unit, verification status (`verified`, `not_found`, or `ambiguous`), and—whenever `verified`—at least one Citation Anchor.
_Avoid_: Fact, KPI, data point

### Research & Decision Artifacts

**Investment Thesis**:
A Workspace's structured record of buy premises, fair-value range, and quantitative Invalidation Triggers for an equity, FII, or direct Brazilian real estate Asset (excluding fixed income).
_Avoid_: Idea, pitch, note

**Invalidation Trigger**:
A falsifiable condition defined on an Investment Thesis whose breach flags the thesis for review.
_Avoid_: Alert, stop-loss, warning rule

**IC Memo**:
A point-in-time Investment Committee report combining verified findings, an affirmative bull case, an adversarial bear-case rebuttal, an Opportunity-Cost Comparison, and a neutral thesis signal (`aligned_with_thesis`, `monitor_mixed`, or `invalidation_flagged`).
_Avoid_: Recommendation, report, rating

**Opportunity-Cost Comparison**:
A standardized comparison placing an Asset's projected after-tax, inflation- and FX-adjusted net return beside alternative assets and liquid benchmarks (such as Tesouro IPCA+ or US Treasuries) over the same horizon.
_Avoid_: Benchmark table, backtest
