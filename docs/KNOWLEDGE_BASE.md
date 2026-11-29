# Knowledge Base and Reasoning (Rubric 2.2)

This document makes the *knowledge* embedded in the code explicit. It answers
the rubric requirement: "appropriate representation of knowledge, logical
reasoning, and ability to derive conclusions or decisions."

## 1. Knowledge Representation

The auditor represents two kinds of knowledge:

### 1.1 Domain facts (data)

Each transaction is a fact of the form:


This is stored as a pandas DataFrame (`state.data.transactions` in the
front-end, `AuditResult.report` in the engine). It is a **tabular frame**, not
a first-order logic KB, because the reasoning (below) is procedural, not
declarative — we reason over columns in bulk rather than one predicate at a
time. The tabular choice is documented in `README.md` under Architecture.

### 1.2 Domain rules (policy)

Rules are the encoded compliance knowledge. They live in `src/rules.py`:

| Rule ID | Rule (natural language) | Predicate | Justification |
|---|---|---|---|
| R1 | Weekend transactions require review | `dayofweek ∈ {5,6}` | Corporate policy discourages discretionary weekend spend; a weekend charge is a lead, not a finding. |
| R2 | Amounts above policy limit require review | `amount > 50,000` | Standard manager-approval threshold. Configurable. |
| R3 | Employees with unusually high transaction counts require review | `z(employee_count) > 3` | Detects potential splitting of a single purchase across many entries. |
| R4 | Repeated vendor + amount for same employee requires review | `count(employee, vendor, amount) ≥ 3` | Detects possible double-billing or subscription duplication. |
| R5 | Departmental monthly spend above budget requires review | `actual > budget` | Direct budget compliance. |

Each rule returns a boolean Series plus a natural-language reason, so every
decision is traceable back to the rule that fired.

## 2. Inference — how conclusions are derived

The auditor chains three kinds of reasoning:

### 2.1 Statistical inference (unsupervised ML)

K-Means, Isolation Forest, Local Outlier Factor and category-wise IQR
independently score each transaction. No labels are required. Each model
produces a boolean `*_anomaly` flag.

This is **abductive** reasoning: "if this transaction were typical, its
features would fall within this cluster. It does not. Therefore it is
atypical." It does not assert fraud — only atypicality.

### 2.2 Rule-based inference (deductive)

Rules R1–R5 are evaluated per row. If the antecedent holds, the rule fires
and the conclusion (flag + reason) follows logically. This is **deductive**
reasoning with an explicitly auditable rule base.

### 2.3 Weighted inference (aggregation)

The final risk score combines model votes, IQR severity, rule hits, and
amount percentile into a single 0–100 number (`src/risk.py`):


Then a threshold function maps to Low / Medium / High / Critical. This is
**defeasible** reasoning: higher-weight evidence (multiple independent models)
overrides lower-weight evidence. The thresholds and weights are configurable,
which is why the module documents them in comments and defaults.

## 3. How conclusions are surfaced

Every flagged transaction carries:

- `detected_by` — which models fired (audit trail)
- `rules_triggered` — count of fired rules
- `rule_reasons` — human-readable rule justifications
- `anomaly_explanation` — model-level explanation
- `risk_score` / `risk_level` — aggregated decision

Nothing is asserted without a reason. The reporting layer (`src/reporting.py`)
preserves all of the above in every CSV and in the Excel workbook, so a human
reviewer can reconstruct the inference for any row.

## 4. Limitations (be honest in the viva)

- Rules are hand-written, not learned from labelled incidents. This is
  appropriate for corporate policy — policy is written by humans.
- Weights were chosen by judgement (40/25/20/15), not optimised on labels.
  Documented in `src/risk.py`.
- Nothing here constitutes proof of fraud. Flags are leads for human review.
