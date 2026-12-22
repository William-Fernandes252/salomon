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
A publicly issued regulatory report or market disclosure ingested directly from an official public source and shared across all Workspaces, such as a 10-K, 10-Q, DFP, ITR, FII *Relatório Gerencial*, or *Fato Relevante*.
_Avoid_: Document (unqualified), PDF, member upload

**Private Document**:
Any file uploaded by a Member—including a Member-supplied copy of a market report, property prospectus, lease agreement, or brokerage statement—visible strictly within that Member's Workspace.
_Avoid_: Attachment, upload, public filing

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

### Real Estate Underwriting

**Real Estate Underwriting**:
A Workspace-scoped evaluation of a direct Brazilian real estate acquisition—modeling its purchase costs, financing, operating cash flows, and exit taxes—paired with an Opportunity-Cost Comparison against liquid benchmarks over the same holding horizon.
_Avoid_: Deal, simulation, property calculator

**Matched Cash-Flow Parity**:
A capital-comparison discipline in which every liquid benchmark receives the exact same upfront equity outlay and monthly out-of-pocket cash injections required by a direct Brazilian real estate acquisition over the holding horizon.
_Avoid_: Lump-sum comparison, standalone IRR comparison

**Real Spread**:
The excess inflation-adjusted, after-tax annualized return of an Asset over a maturity-matched sovereign inflation-linked benchmark (such as Tesouro IPCA+) over the same holding horizon.
_Avoid_: Alpha, nominal spread, excess yield

### FII Auditing

**FII Monthly Audit**:
A structured monthly evaluation of a Brazilian FII's cash income statement and disclosures that reconciles reported cash flows and compares recurring cash generation against the Headline Distribution.
_Avoid_: FII summary, monthly snapshot

**Headline Distribution**:
The total cash dividend per share declared by a FII for a reference month, regardless of whether funded by recurring operations, non-recurring gains, or accumulated reserves.
_Avoid_: Dividend, payout, recurring dividend

**Recurring Result**:
A FII's net monthly cash generation from regular ongoing operations—such as property lease rent, regular CRI interest and cash-realized monetary correction, underlying fund distributions, and cash-reserve liquidity income—after recurring fund expenses and excluding Non-Recurring Result and Reserve Movement.
_Avoid_: Operating profit, GAAP net income, FFO

**Non-Recurring Result**:
Extraordinary or episodic FII cash inflows and outflows outside regular ongoing operations, including asset or security disposal capital gains, lease termination or prepayment penalties, and one-off legal or tax items.
_Avoid_: Extraordinary dividend, other income

**Reserve Movement**:
Cash drawn from or retained into a FII's accumulated distributable profit reserves during a reference month to bridge total net cash result to the Headline Distribution.
_Avoid_: Retained earnings, cash balance

**Distribution Coverage**:
The ratio of Recurring Result per share to Headline Distribution per share for a reference month, indicating how much of the declared payout was organically funded by recurring operations.
_Avoid_: Payout ratio, dividend safety score

**Recurring Yield**:
The return generated strictly by a FII's Recurring Result per share relative to a reference share price, expressed on a monthly, simple annualized, or compound annualized basis.
_Avoid_: Dividend yield, headline yield

**Subsidized Distribution**:
A reference month in which the Headline Distribution exceeds the Recurring Result per share (Distribution Coverage below 1.0), so the payment was funded by Non-Recurring Result or Reserve Movement.
_Avoid_: Subsidized payout, padded dividend
