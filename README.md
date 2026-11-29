# Corporate Expense Anomaly Auditor

An end-to-end expense auditing tool: upload corporate expense data, detect
anomalies, duplicates, rule violations and produce a weighted risk score with
explanations. Ships with a **Terminal CLI** and a **Streamlit dashboard**, both
driven by the same engine (`src/engine.py`).

## Features

- CSV **and** Excel ingestion (no size limit)
- Data-quality handling: invalid rows separated, not silently dropped
- Exact + fuzzy duplicate detection
- Unsupervised anomaly detection: K-Means (MiniBatch fallback above 10,000 rows), Isolation Forest, Local Outlier Factor, Category-wise IQR
- Rule-based detectors: weekend, over-policy, employee frequency spike, repeated vendor+amount, budget overrun
- Weighted risk score (0-100) and risk level (Low / Medium / High / Critical)
  - 40% model votes, 25% IQR severity, 20% rule hits, 15% amount percentile
- Human-readable explanations per flagged transaction
- CSV and multi-sheet Excel reports
- SQLite audit history (`data/audit_history.db`)

## Install

    git clone https://github.com/yasirashrafbhat3/corporate-expense-anomaly-auditor.git
    cd corporate-expense-anomaly-auditor
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

## Run the Terminal application

    python3 main.py --input data/raw/expenses.csv
    python3 main.py --input data/raw/expenses.csv --budgets data/raw/budgets.csv
    python3 main.py --input my_expenses.xlsx --out data/processed
    python3 main.py --input big.csv --json-summary > summary.json

Options: `--input` / `-i` (required), `--budgets` / `-b`, `--out` / `-o`, `--json-summary`, `--quiet` / `-q`.

## Run the Streamlit dashboard

    streamlit run app.py

Open http://localhost:8501, upload a CSV or Excel expense file (optionally a budget file), and click **Run expense audit**.

## Output reports (`data/processed/`)

| File | Contents |
|---|---|
| audit_report.csv | Full report, every column |
| all_transactions.csv | Same as above |
| suspicious_transactions.csv | Rows flagged by at least one model |
| high_risk_transactions.csv | risk_level in {Critical, High} |
| duplicate_transactions.csv | Fuzzy duplicates |
| invalid_records.csv | Rows rejected during cleaning |
| summary.csv | One-row KPI summary |
| audit_report.xlsx | Multi-sheet Excel workbook |

## Connecting authorised company data

API connectors live in `src/api_connectors.py`. Each is a stub that becomes live once the required environment variables are set:

| Source | Environment variables |
|---|---|
| SAP | SAP_BASE_URL, SAP_CLIENT_ID, SAP_CLIENT_SECRET |
| Oracle Financials | ORACLE_BASE_URL, ORACLE_USER, ORACLE_PASSWORD |
| Zoho Books | ZOHO_CLIENT_ID, ZOHO_CLIENT_SECRET, ZOHO_REFRESH_TOKEN |
| QuickBooks | QBO_CLIENT_ID, QBO_CLIENT_SECRET, QBO_REALM_ID |

    cp .env.example .env
    python3 -c "from src.api_connectors import available_connectors; print(available_connectors())"

`fetch_from("sap")` etc. raises a clear RuntimeError until credentials are present. No connector makes an external call without them, and `.env` is gitignored.

## Tests

    pytest -q

## Troubleshooting

| Symptom | Fix |
|---|---|
| ModuleNotFoundError: openpyxl | pip install openpyxl |
| Missing required expense columns: [...] | Ensure the 8 required columns are present |
| Only N valid transactions found | At least 10 valid rows are needed |
| Streamlit page blank / stale | Ctrl-C, re-run `streamlit run app.py`, hard-refresh |
| data/processed/ missing | It is created automatically on first run |

## Architecture

    data/raw/*.csv, *.xlsx
          |
    src/engine.run_audit()
          |- src/cleaning.clean_expenses
          |- src/transformation.transform_expenses
          |- src/anomaly_detection.detect_*
          |- src/duplicates.detect_fuzzy_duplicates
          |- src/rules.detect_rules
          |- src/risk.compute_risk
          |- src/anomaly_detection.build_explanations
          |
          |- main.py  (CLI)
          |- app.py   (Streamlit)

    Reports -> src/reporting.write_reports -> data/processed/
    History -> src/database.persist_run    -> data/audit_history.db

## Notes

- Flags are investigation leads, not fraud determinations.
- The sample data is synthetic. Do not interpret flag counts as accuracy.
- Risk weights and rule thresholds are in `src/risk.py` / `src/rules.py`.
