# Presentation Script

## Slide 1 — Introduction (30s)
"This is the Corporate Expense Anomaly Auditor. It detects suspicious expenses, duplicate claims, and policy violations using unsupervised machine learning plus predefined rule-based checks. It provides four interfaces — a Terminal CLI, a Streamlit dashboard, a FastAPI backend, and a live Render-hosted HTML/JS web dashboard — all powered by one shared Python engine."

## Slide 2 — Problem (30s)
"Corporate expense reports often contain thousands of transactions. Manual review misses subtle patterns: unusually large amounts relative to a specific category, duplicate submissions, weekend charges, or employee submission spikes. This system automates first-pass audit prioritization."

## Slide 3 — Data Pipeline & EDA (60s)
"Users can upload any CSV or Excel file. First, the cleaning module parses currency symbols and dates, canonicalises department and category names, flags exact duplicates, and separates invalid rows into a dedicated rejection report with explicit reasons rather than silently dropping data. Next, the EDA module generates 5 diagnostic plots and summary tables, and the transformation pipeline engineers 19 features — log-transformed amount, date parts, and one-hot encodings — scaled with StandardScaler."

## Slide 4 — Anomaly Detection (90s)
"Four complementary detectors run on every valid transaction:
- K-Means finds transactions far from their cluster centroid — globally unusual spend.
- Isolation Forest isolates rare multi-feature combinations using random tree splits.
- Local Outlier Factor (LOF) detects local density deviations relative to 20 nearest neighbours.
- Category-wise IQR sets statistical fences per category so Software or Travel isn't judged against Food.
On our 1,005-transaction dataset, K-Means flagged 12, Isolation Forest 21, LOF 21, and Category IQR 12 — a combined union of 35 suspicious transactions."

## Slide 5 — Rules and Weighted Risk Scoring (60s)
"Alongside ML, five Python business rules check policy limits above 50,000, weekend expenses, employee frequency spikes above 3 sigma, repeated vendor-and-amount pairs, and monthly department budget overruns. Every transaction receives a normalized 0 to 100 risk score: 40 percent ML consensus and intensity, 25 percent business rules, 20 percent duplicates, and 15 percent category-wise IQR severity — mapped cleanly into Low, Medium, High, and Critical tiers."

## Slide 6 — Explainability (30s)
"Every score is transparent. Clicking any transaction shows the exact mathematical contribution of each component alongside which detectors and policy rules fired. We don't just flag transactions — we justify every single score."

## Slide 7 — Live Demo (60s)
"Let's run the pipeline live and inspect the dashboard. Across 1,005 transactions totaling 38.51 lakh, the engine identifies 35 detector-flagged anomalies, 10 exact duplicates, and 5 High-risk transactions led by EXP1000 at 57.98 out of 100. All results export to CSVs, an 8-sheet Excel workbook, and SQLite history — and we can also upload a brand-new Excel file right now to see it adapt dynamically."

## Slide 8 — Deliverables & Verification (30s)
"The repository includes 40 passing automated pytest tests covering exact risk boundaries and edge cases, an 8-to-9 sheet Excel audit report, 5 EDA plots, ANOVA and PCA feature-selection diagnostics, and live Render deployment. Repository: yasirashrafbhat3/corporate-expense-anomaly-auditor."
