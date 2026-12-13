# Corporate Expense Anomaly Auditor — Project Report

## 1. Title
Corporate Expense Anomaly Auditor — Intelligent Expense Monitoring with Machine Learning

## 2. Abstract
This project builds an end-to-end system for detecting anomalous and policy-violating expenses in corporate financial data. Three unsupervised machine learning detectors (K-Means, Isolation Forest, Local Outlier Factor) and one statistical outlier detector (Category-wise IQR) are combined with five predefined Python policy rules and exact/fuzzy duplicate checks. A transparent, normalized `0–100` risk score aggregates all signals into Low, Medium, High, and Critical tiers with per-transaction mathematical explanations. The system exposes four interfaces — CLI (`main.py`), Streamlit dashboard (`app.py`), FastAPI backend (`api.py`), and HTML/JS web dashboard (`web/`) — all driven by one shared Python engine (`src/engine.py`). On the 1,005-transaction sample dataset, 35 transactions are flagged (3.48%), matching the distribution expected of corporate expense audits.

## 3. Introduction
Corporate expense reports can contain thousands of transactions. Manual review misses patterns: unusually large amounts within a category, duplicate submissions, weekend charges that violate policy, or employee spending spikes. This project automates first-pass review using unsupervised machine learning plus rule-based compliance checks.

## 4. Problem Statement
Given a CSV or Excel export of corporate expenses (and optional departmental budgets), identify transactions that warrant human investigation, explain why each was flagged, and produce audit-ready reports.

## 5. Objectives
1. Clean and validate expense data with traceable rejection reasons
2. Apply unsupervised anomaly detection using three ML models plus category-wise IQR
3. Apply explicit Python policy rules and exact/fuzzy duplicate detection
4. Produce a defensible, normalized `0–100` risk score with human-readable breakdowns
5. Deliver downloadable CSV reports, an 8–9 sheet Excel workbook, and SQLite run history
6. Provide one shared engine across CLI, Streamlit, FastAPI, and HTML/JS web interfaces

## 6. Existing vs Proposed System
**Existing:** manual review, spreadsheet pivots, no multi-model anomaly detection, no audit trail.
**Proposed:** automated detection, explainable flags, weighted risk scoring, SQLite audit trail, four interfaces from one engine, deployed live on Render.

## 7. System Architecture
## 8. Data Flow
Upload → cleaning (valid/invalid split) → feature engineering (19 features) → four anomaly detectors → fuzzy duplicate detector → five policy rules → weighted risk score → per-row explanation → EDA + feature selection → CSV/Excel/SQLite reports → interface display.

## 9. Technologies
Python 3.13, pandas, numpy, scikit-learn, matplotlib, plotly, Streamlit, FastAPI, uvicorn, SQLite (stdlib), openpyxl, pytest.

## 10. Dataset
1,005 synthetic corporate expense records. Columns: `expense_id`, `employee_id`, `department`, `category`, `amount`, `expense_date`, `payment_method`, `vendor`. Covers 5 departments (IT, Sales, HR, Marketing, Finance), 6 categories (Software, Travel, Office Supplies, Training, Accommodation, Food), and 12 months of dates. Companion file: `budgets.csv` with 60 per-department monthly budget rows. Synthetic because real corporate expense data is confidential.

## 11. Data Cleaning and Preprocessing
- Canonicalise department/category names (e.g. `"sales"` → `"Sales"`)
- Parse amounts safely (`₹$€£` stripped; negative/unparseable strings rejected with explicit reason)
- Parse dates safely (reject invalid dates with reason)
- Split valid vs invalid rows — invalid rows preserved in `invalid_records.csv` with `rejection_reason`
- Flag exact duplicates (same employee, date, vendor, and amount)
- Optional median imputation (`impute_missing()`) for missing numeric fields

## 12. Exploratory Data Analysis
- Descriptive statistics (mean, median, std, skew, kurtosis) per numeric column
- Category-level IQR outlier profile
- Missing-value report
- Correlation matrix
- 5 visualisations: amount histogram, log-transformed histogram, boxplot by category, correlation heatmap, missing-value bar chart

## 13. Feature Engineering and Selection
**19 features:** `log1p(amount)`, `expense_month`, `expense_day`, `expense_weekday`, one-hot encodings of `department`, `category`, and `payment_method`, all scaled via `StandardScaler`.
**Selection (`src/feature_selection.py`):** Variance Threshold (`> 0.01`), ANOVA F-test (ranking features by category separation), and PCA (identifying how many orthogonal components explain 90% of variance as a diagnostic check).

## 14. AI Algorithms
- **K-Means (ML)** — partitions transactions into clusters; Euclidean distance > $\mu + 2\sigma$ from assigned centroid = anomaly. Detects globally unusual transactions.
- **Isolation Forest (ML)** — random tree splits (`contamination=0.02`); anomalies isolate in fewer splits → shorter path length.
- **Local Outlier Factor / LOF (ML)** — compares each point's local density to $k=20$ nearest neighbours (`contamination=0.02`). Detects local density anomalies.
- **Category-wise IQR (Statistical)** — computes $Q_1, Q_3$ per category; flags values outside $[Q_1 - 1.5\cdot\text{IQR},\; Q_3 + 1.5\cdot\text{IQR}]$ so high-cost categories are judged against their own baseline.

## 15. Anomaly Detection Methodology
All four detectors run on every valid transaction. Multi-detector consensus combined with independent rule and duplicate evidence increases the final risk score while suppressing false alarms from any single signal.

## 16. Knowledge Representation and Reasoning
Predefined Python rules in `src/rules.py` encode policy: weekend charges, over-policy amounts (`> 50,000`), employee frequency $> 3\sigma$, repeated `vendor + amount` pairs, and monthly department budget overruns. Each returns a boolean flag plus a natural-language reason. See `docs/KNOWLEDGE_BASE.md` for the formal representation.

## 17. Risk Scoring
Normalized weighted aggregate in `src/risk.py`:
$$\text{Risk Score} = 0.40\,M + 0.25\,B + 0.20\,D + 0.15\,S$$
where $M$ is ML consensus & intensity (K-Means, IF, LOF), $B$ is business-rule hits (25 pts/hit, max 100), $D$ is duplicate evidence (100 exact, 75 fuzzy, 0 none), and $S$ is category-wise IQR excess severity (`50–100` outside fences). Maps to **Low** (`0–24.99`), **Medium** (`25–49.99`), **High** (`50–74.99`), and **Critical** (`75–100`), with automatic re-weighting if any evidence source is absent.

## 18. System Implementation
- `src/engine.py` — single `run_audit()` orchestrator
- CLI: `python3 main.py --input data/raw/expenses.csv --budgets data/raw/budgets.csv`
- Streamlit: `streamlit run app.py`
- FastAPI: `uvicorn api:app --port 8000` (deployed live on Render)
- HTML/JS Dashboard: `web/` (deployed live on Render)

## 19. Dashboard Screenshots
EDA plots in `data/processed/eda/*.png` and live interactive views on Streamlit and Render web dashboard.

## 20. Testing and Results
Automated test suite in `tests/` (`pytest -v`): **40/40 passing**, covering exact risk boundaries (`0, 24, 24.99, 25, 49, 49.99, 50, 74, 74.99, 75, 100`), controlled scenarios, missing-evidence re-weighting, custom CSV/Excel uploads, dirty/missing inputs, SQLite persistence, and FastAPI endpoints.

Sample dataset (`1,005` transactions) results:
- `1,005` valid transactions processed (`0` invalid)
- `35` flagged by detectors (`12` K-Means, `21` Isolation Forest, `21` LOF, `12` Category-wise IQR)
- `10` exact duplicates
- Risk tiers: `0` Critical, `5` High, `18` Medium, `982` Low (Review priority: `11` High, `5` Medium, `19` Low)
- `₹5,68,707.31` flagged exposure out of `₹38,51,314.91` total spend

## 21. Limitations
- Synthetic dataset — not benchmarked against labelled real-world fraud incidents
- Predefined Python rules rather than dynamic NLP parsing of unstructured PDF policy documents
- Risk weights (`40/25/20/15`) chosen by domain judgement rather than supervised training
- Enterprise ERP connectors (`src/api_connectors.py`) are credential-gated stubs
- No user authentication on dashboards; Render free-tier container filesystem is ephemeral across redeploys

## 22. Future Scope
- Live OAuth integration with SAP Concur, Oracle Financials, Zoho Books, and QuickBooks
- Labelled audit feedback loop to calibrate precision/recall and risk weights
- Automated email/Slack alerts on High and Critical flags
- Role-based authentication and persistent cloud PostgreSQL storage

## 23. Conclusion
The system delivers a complete, tested audit pipeline from raw CSV/Excel upload to explainable, weighted risk-flagged reports with 40 passing automated tests and live cloud deployment on Render.

## 24. References
- scikit-learn documentation: Isolation Forest, Local Outlier Factor, K-Means
- Chandola, Banerjee, Kumar — "Anomaly Detection: A Survey" (ACM CSUR 2009)
- Streamlit, FastAPI, pandas official documentation
