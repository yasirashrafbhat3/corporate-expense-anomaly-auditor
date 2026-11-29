# 5-Minute Presentation Script

## Slide 1 — Introduction (30s)
"This is a Corporate Expense Anomaly Auditor. It detects suspicious expenses, duplicates, and policy violations using machine learning plus rule-based checks. It has four ways to use it — a Terminal CLI, a Streamlit dashboard, a FastAPI backend, and an HTML frontend — all powered by the same Python engine."

## Slide 2 — Problem (30s)
"Corporate expense reports contain thousands of transactions. Manual review misses patterns: unusually large amounts, duplicate submissions, weekend charges, employee spending spikes. This project automates first-pass review."

## Slide 3 — Data pipeline (60s)
"Data comes in as CSV or Excel. First it's cleaned: amounts parsed, dates validated, department names canonicalised, exact duplicates flagged, invalid rows set aside with rejection reasons. Then 19 features are engineered — log-transformed amounts to handle skew, date features for temporal patterns, one-hot encodings for department, category, and payment method. All scaled with StandardScaler."

## Slide 4 — Anomaly detection (90s)
"Four independent models run simultaneously:
- K-Means finds transactions far from their cluster — globally unusual.
- Isolation Forest finds points quick to isolate in random splits.
- Local Outlier Factor finds locally unusual points.
- Category IQR finds anything outside Q1 minus 1.5 times IQR — a statistical fence per category.
On the sample data, K-Means flagged 12, Isolation Forest 21, LOF 21, and IQR 12. The union is 35 suspicious transactions."

## Slide 5 — Rules and risk scoring (60s)
"On top of ML, five rule-based checks encode policy: weekend transactions, over-policy amounts, employee frequency z-score, repeated vendor-and-amount, budget overruns. Every flagged transaction gets a weighted risk score: 40 percent model votes, 25 percent IQR severity, 20 percent rule hits, 15 percent amount percentile. Maps to Low, Medium, High, Critical."

## Slide 6 — Reasoning (30s)
"Every flag is explainable. Each row shows which models detected it, which rules fired, and a plain-English reason. We don't just flag — we justify."

## Slide 7 — Live demo (60s)
"Let me run the CLI live. `python3 main.py --input data/raw/expenses.csv`. In three seconds we get the summary — 1,005 transactions, 35 flagged, ₹5.6 lakh potential exposure, 11 High-priority cases. Reports are written to data/processed/ — six CSVs and a nine-sheet Excel workbook with EDA sheets."

## Slide 8 — Deliverables (30s)
"The project has 14+ passing tests, a 9-sheet Excel workbook, a Streamlit dashboard, a FastAPI backend, an HTML frontend, an EDA module with 5 visualizations, feature-selection analysis using ANOVA and PCA, and full documentation. GitHub: yasirashrafbhat3/corporate-expense-anomaly-auditor."
