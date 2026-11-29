# Corporate Expense Anomaly Auditor — Project Report

## 1. Title
Corporate Expense Anomaly Auditor — Intelligent Expense Monitoring with Machine Learning

## 2. Abstract
This project builds an end-to-end system for detecting anomalous and policy-violating expenses in corporate financial data. Four unsupervised machine learning detectors (K-Means, Isolation Forest, Local Outlier Factor, Category-wise IQR) are combined with five policy rules to flag suspicious transactions. A weighted risk score aggregates all signals into Low/Medium/High/Critical tiers. The system exposes four interfaces — CLI, Streamlit dashboard, FastAPI backend, and HTML dashboard — all driven by one shared Python engine. On the 1,005-transaction sample dataset, 35 transactions are flagged (3.5%), matching the distribution expected of corporate expense audits.

## 3. Introduction
Corporate expense reports can contain thousands of transactions. Manual review misses patterns: unusually large amounts within a category, duplicate submissions, weekend charges that violate policy, or employee spending spikes. This project automates first-pass review using machine learning plus rule-based compliance checks.

## 4. Problem Statement
Given a CSV or Excel export of corporate expenses, identify transactions that warrant human investigation, explain why each was flagged, and produce audit-ready reports.

## 5. Objectives
1. Clean and validate expense data with traceable rejection reasons
2. Apply unsupervised anomaly detection using four independent methods
3. Apply explicit policy rules that encode compliance knowledge
4. Produce a defensible risk score that aggregates all signals
5. Deliver downloadable CSV and Excel audit reports
6. Provide one shared engine across CLI, Streamlit, FastAPI, and HTML interfaces

## 6. Existing vs Proposed System
**Existing:** manual review, spreadsheet pivots, no anomaly detection, no audit trail.
**Proposed:** automated detection, explainable flags, risk scoring, SQLite audit trail, four interfaces from one engine.

## 7. System Architecture

## 8. Data Flow
Upload → cleaning (valid/invalid split) → feature engineering (19 features) → four anomaly detectors → duplicate detector → five policy rules → weighted risk score → per-row explanation → EDA + feature selection → CSV/Excel/SQLite reports → interface display.

## 9. Technologies
Python 3.13, pandas, numpy, scikit-learn, matplotlib, plotly, Streamlit, FastAPI, uvicorn, SQLite (stdlib), openpyxl.

## 10. Dataset
1,005 synthetic corporate expense records. Columns: expense_id, employee_id, department, category, amount, expense_date, payment_method, vendor. 7 departments, 8 categories, 12 months of dates. Companion file: budgets.csv with per-department monthly budgets. Synthetic because real corporate expense data is confidential.

## 11. Data Cleaning and Preprocessing
- Canonicalise department/category names (e.g. "sales" → "Sales")
- Parse amounts safely (reject unparseable strings with reason)
- Parse dates safely (reject invalid with reason)
- Split valid vs invalid rows — invalid rows preserved with rejection_reason
- Flag exact duplicates (same ID/employee/amount/date)
- Optional median imputation for missing numeric fields

## 12. Exploratory Data Analysis
- Descriptive statistics (mean, median, std, skew, kurtosis) per numeric column
- Category-level IQR outlier profile
- Missing-value report
- Correlation matrix
- 5 visualisations: amount histogram, log-transformed histogram, boxplot by category, correlation heatmap, missing-value bar chart

## 13. Feature Engineering and Selection
**19 features:** log1p(amount), expense_month, expense_day, expense_weekday, one-hot encodings of department/category/payment_method, plus scaled numeric features.
**Selection:** variance threshold (drop near-constant), ANOVA F-test (rank by category separation), PCA (identify how many components explain 90% variance).

## 14. AI Algorithms
- **K-Means** — partitions transactions into k clusters; distance > μ+2σ from assigned centroid = anomaly. Detects globally unusual transactions.
- **Isolation Forest** — random splits; anomalies isolate in fewer splits → shorter path length. Detects high-dimensional outliers.
- **Local Outlier Factor** — compares each point to k nearest neighbours. Detects local density anomalies.
- **Category-wise IQR** — Q1, Q3 per category; anything outside Q1−1.5·IQR or Q3+1.5·IQR flagged.

Each model was selected for a different anomaly profile: global (K-Means, IForest), local (LOF), statistical (IQR). Combined, they reduce false positives.

## 15. Anomaly Detection Methodology
All four detectors run in parallel. A transaction flagged by 3+ of 4 is a strong candidate. A transaction flagged by only one is a weaker signal reflected in lower risk score.

## 16. Knowledge Representation and Reasoning
Rules are encoded policy: weekend charges, over-policy amounts, employee frequency z-score, repeated vendor+amount, budget overrun. Each returns a boolean flag plus a natural-language reason. See docs/KNOWLEDGE_BASE.md for the formal representation.

## 17. Risk Scoring
Weighted aggregate:
Maps to Low (<25), Medium (25–50), High (50–75), Critical (75+).

## 18. System Implementation
- `src/engine.py` — single `run_audit()` orchestrator
- CLI: `python3 main.py --input data/raw/expenses.csv`
- Streamlit: `streamlit run app.py`
- FastAPI: `uvicorn api:app --port 8000`
- HTML: `python3 -m http.server 5500 --directory web`

## 19. Dashboard Screenshots
EDA plots in `data/processed/eda/*.png`. Streamlit screenshots to be added at review.

## 20. Testing and Results
Tests in `tests/`. Run with `python3 -m pytest -q`. Current results: 14+ passing.

Sample dataset results:
- 1,005 transactions processed
- 35 flagged (12 K-Means, 21 IForest, 21 LOF, 12 IQR)
- 10 possible duplicates
- 11 High / 5 Medium / 19 Low priority
- ₹5,68,707 potential exposure

## 21. Limitations
- Synthetic data — not validated against labelled fraud
- Rules hand-written, not learned
- Risk weights chosen by judgement
- No live company API integration (connectors are stubs requiring credentials)
- No authentication on dashboards
- Streamlit Cloud filesystem is ephemeral — SQLite history resets on redeploy

## 22. Future Scope
- Live integration with SAP Concur, Oracle Financials, Zoho Books, QuickBooks via OAuth
- Labelled validation set for precision/recall
- Automated email/Slack alerts on Critical flags
- Per-company policy configuration
- Authentication and multi-tenant deployment

## 23. Conclusion
The system delivers a complete audit pipeline from raw expense upload to explainable, weighted risk-flagged reports with 14+ tests passing. It is deployable locally and to Streamlit Cloud, with a clear path to company API integration.

## 24. References
- scikit-learn documentation: Isolation Forest, Local Outlier Factor, K-Means
- Chandola, Banerjee, Kumar — "Anomaly Detection: A Survey" (ACM CSUR 2009)
- Streamlit, FastAPI, pandas official documentation
