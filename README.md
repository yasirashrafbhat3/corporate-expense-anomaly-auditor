# Corporate Expense Anomaly Auditor

An end-to-end corporate expense auditing system combining **Data Analytics** and **Unsupervised Machine Learning** to clean expense datasets, detect anomalies, evaluate policy violations, and compute a transparent, normalized `0–100` risk score with human-readable explanations.

All interfaces—**Terminal CLI (`main.py`)**, **Streamlit Dashboard (`app.py`)**, and **FastAPI + HTML/JS Web Dashboard (`api.py`, `web/`)**—consume the exact same core engine (`src/engine.py`).

## Key Capabilities

- **Multi-Format Ingestion & Validation:** Accepts arbitrary `.csv`, `.xlsx`, and `.xls` expense and budget files, normalizes currency/date formats, and separates invalid rows into `invalid_records.csv` with explicit `rejection_reason` values instead of silently dropping data.
- **Automated EDA & Feature Engineering:** Generates 5 diagnostic plots and summary CSVs (`src/eda.py`), engineers 19 features from date parts, `log1p(amount)`, and categorical encodings (`src/transformation.py`), and runs Variance Threshold, ANOVA F-test, and PCA diagnostics (`src/feature_selection.py`).
- **Four Complementary Anomaly Detectors (`src/anomaly_detection.py`):**
  1. **K-Means Clustering (ML):** Flags transactions whose Euclidean distance to their assigned cluster centroid exceeds mean + 2 * std (with `MiniBatchKMeans` scaling above 10,000 rows).
  2. **Isolation Forest (ML):** Isolates unusual multi-feature combinations via random tree partitioning (`contamination=0.02`).
  3. **Local Outlier Factor / LOF (ML):** Identifies local density deviations relative to `k=20` nearest neighbours (`contamination=0.02`).
  4. **Category-wise IQR (Statistical):** Flags values outside `[Q1 - 1.5 * IQR, Q3 + 1.5 * IQR]` computed per expense category so high-cost categories (e.g., Software) are judged against their own baseline rather than Food or Office Supplies.
- **Predefined Python Business Rules (`src/rules.py`):** Evaluates policy amount limits (`> 50,000`), weekend expenses, employee submission frequency spikes (`> 3 sigma`), repeated `vendor + amount` pairs, and monthly department budget overruns.
- **Exact & Fuzzy Duplicate Detection (`src/cleaning.py`, `src/duplicates.py`):** Detects identical multi-column records as well as same-employee, same-vendor, same-amount claims submitted within a 7-day window.
- **Transparent Weighted Risk Scoring (`src/risk.py`):**
  `Risk Score = 0.40 * M + 0.25 * B + 0.20 * D + 0.15 * S`
  - **M (40% — Machine Learning Evidence):** Consensus and normalized anomaly intensity across K-Means, Isolation Forest, and LOF (excludes IQR to prevent double-counting).
  - **B (25% — Business-Rule Evidence):** 25 points per triggered rule, capped at 100.
  - **D (20% — Duplicate Evidence):** 100 for exact duplicates, 75 for 7-day fuzzy duplicates, 0 otherwise.
  - **S (15% — Statistical Outlier Evidence):** Category-wise IQR excess severity scaled onto `[50, 100]` outside fences (0 inside).
  - **Risk Tiers:** `0–24.99` **Low** | `25–49.99` **Medium** | `50–74.99` **High** | `75–100` **Critical**. Missing evidence components are explicitly re-weighted rather than silently zeroed.
- **Persistence & Multi-Sheet Reporting:** Logs every run in SQLite (`data/audit_history.db`) and exports CSV reports plus an 8-to-9 sheet `audit_report.xlsx` workbook.

## Installation & Usage

    git clone https://github.com/yasirashrafbhat3/corporate-expense-anomaly-auditor.git
    cd corporate-expense-anomaly-auditor
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

- **Terminal CLI:** `python3 main.py --input data/raw/expenses.csv --budgets data/raw/budgets.csv`
- **Streamlit Dashboard:** `streamlit run app.py`
- **FastAPI Backend:** `uvicorn api:app --reload --port 8000`
- **Test Suite:** `pytest -v`

## Notes & Scope Boundaries

- **Investigation Leads, Not Fraud Proof:** Anomaly flags and risk scores prioritize transactions for human audit review; they do not establish legal fraud.
- **Predefined Python Rules:** Policy checks are implemented as configurable Python rules in `src/rules.py` rather than dynamic PDF/policy document parsing.
- **Enterprise Connectors (`src/api_connectors.py`):** Stub interfaces for SAP, Oracle Financials, Zoho Books, and QuickBooks remain inactive until explicit environment credentials are configured.
