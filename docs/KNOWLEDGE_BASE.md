# Knowledge Base and Reasoning (Rubric 2.2)

This document makes the *knowledge* embedded in the code explicit, addressing representation of knowledge, logical reasoning, and derivation of auditable decisions.

## 1. Knowledge Representation

The auditor represents two kinds of knowledge:

### 1.1 Domain facts (tabular frame)
Each validated transaction is stored as a structured record in a pandas DataFrame (`AuditResult.report` in `src/engine.py` and serialized JSON in `api.py`). A tabular frame supports vectorized statistical and rule evaluation across arbitrary batch sizes.

### 1.2 Domain rules (predefined Python compliance policy)
Compliance rules are explicitly encoded in `src/rules.py`:

| Rule ID | Rule (natural language) | Predicate in `src/rules.py` | Justification |
|---|---|---|---|
| R1 | Weekend transactions require review | `dayofweek ∈ {5, 6}` | Discretionary weekend spend warrants audit review as an investigation lead. |
| R2 | Amounts above policy limit require review | `amount > 50,000` | Standard approval threshold (configurable via `amount_limit`). |
| R3 | Employees with unusually high transaction counts require review | `z(employee_count) > 3.0` | Detects potential split-billing across multiple smaller claims. |
| R4 | Repeated vendor + amount combinations require review | `count(vendor, amount) ≥ 2` | Flags potential duplicate billing or recurring unapproved charges. |
| R5 | Departmental monthly spend above budget requires review | `monthly_dept_actual > budget` | Enforces departmental budget compliance when budget data is provided. |

Each rule produces a boolean mask and appends a human-readable explanation string to `rule_reasons`.

## 2. Inference — How Conclusions Are Derived

### 2.1 Statistical & Unsupervised Inference (`src/anomaly_detection.py`)
K-Means, Isolation Forest, Local Outlier Factor, and Category-wise IQR independently evaluate each transaction without requiring labelled fraud examples, identifying global outliers, structural anomalies, local density drops, and category-relative extremes.

### 2.2 Deductive Rule Inference (`src/rules.py` & `src/duplicates.py`)
Rules R1–R5 and exact/7-day fuzzy duplicate checks evaluate deterministic conditions per row. Whenever antecedents hold, the corresponding violation or duplicate flag fires with an explicit reason.

### 2.3 Normalized Weighted Aggregation (`src/risk.py`)
All independent evidence streams combine into a normalized `0–100` risk score:
$$\text{Risk Score} = 0.40\,M + 0.25\,B + 0.20\,D + 0.15\,S$$
- **$M$ (40%):** ML consensus & normalized intensity across K-Means, Isolation Forest, and LOF (excludes IQR to prevent double-counting).
- **$B$ (25%):** Business-rule violations (`25` points per triggered rule, capped at `100`).
- **$D$ (20%):** Duplicate evidence (`100` for exact duplicates, `75` for 7-day fuzzy duplicates, `0` otherwise).
- **$S$ (15%):** Category-wise IQR excess severity (`50–100` outside category fences, `0` inside).

Thresholds map scores deterministically to **Low** (`0–24.99`), **Medium** (`25–49.99`), **High** (`50–74.99`), and **Critical** (`75–100`). If any evidence column is absent, remaining weights re-normalize proportionally and the explanation notes which evidence was re-weighted.

## 3. Audit Trail & Transparency
Every row carries `detected_by`, `rules_triggered`, `rule_reasons`, `anomaly_explanation`, `risk_score`, `risk_level`, and `risk_explanation` across CSV, Excel (`audit_report.xlsx`), SQLite (`data/audit_history.db`), Streamlit, and the FastAPI/HTML web dashboard.

## 4. Scope Boundaries
- Rules are predefined Python checks rather than NLP extraction from unstructured PDF policy documents.
- Risk weights (`40/25/20/15`) are domain-calibrated rather than learned from labelled fraud outcomes.
- Flags and risk scores represent **audit investigation leads**, not proof of fraud.
