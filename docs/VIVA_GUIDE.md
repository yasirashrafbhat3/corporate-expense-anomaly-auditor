# Viva Guide — Likely Questions and Answers

**Q1: Why four anomaly detection algorithms?**
Each has different assumptions. K-Means needs clusters. Isolation Forest works on any distribution. LOF needs local density. IQR is purely statistical. Using four independent methods reduces false positives — if 3 of 4 flag the same transaction, confidence is high.

**Q2: What does the risk score mean?**
Weighted aggregate of four signals: model votes (40%), IQR severity (25%), rule hits (20%), amount percentile (15%). Maps to Low/Medium/High/Critical. Higher = more independent evidence.

**Q3: How do you prevent data leakage?**
All detectors are unsupervised — no labels used during training, so nothing to leak. StandardScaler is fit on the batch being analysed, which is appropriate for unsupervised detection.

**Q4: What is your feature engineering?**
19 features: log1p(amount) handles right-skew; month/day/weekday capture temporal patterns; one-hot encodes categorical columns. All scaled to zero mean and unit variance so no feature dominates distance calculations.

**Q5: Why impute when you also drop invalid rows?**
Two different problems. Invalid rows (unparseable amount, missing date) must be rejected because they can't be audited. Missing numeric values in otherwise-valid rows can be imputed with the median because dropping loses information unnecessarily. The impute function is opt-in.

**Q6: What is your feature selection result?**
Variance threshold drops near-constant features. ANOVA F-test ranks by category separation — top signals are log_amount and some department one-hots. PCA shows 6 components explain 90% of variance, confirming the feature set has redundancy but isn't over-redundant.

**Q7: How is this integrated?**
Single entry point `run_audit()` in `src/engine.py`. CLI, Streamlit, FastAPI, HTML all call it. Change detection logic there and all interfaces update.

**Q8: What would you do with more time?**
Add a labelled dataset to measure precision/recall instead of flag counts. Deploy HTML frontend with FastAPI on Render. Add authentication for multi-tenant use.

**Q9: Is this production-ready?**
The core engine is, locally. Before production: authentication, database persistence (SQLite on Streamlit Cloud resets on redeploy), per-company policy config, labelled validation.

**Q10: Difference between anomaly and fraud?**
Anomaly is statistically unusual. Fraud is intentional deception. Most anomalies are legitimate (a large legitimate conference expense). This project flags anomalies for human review; it never asserts fraud.

**Q11: How many lines of code?**
About 5,000+ lines across `src/`, `tests/`, `web/`, and documentation.

**Q12: What happens if I upload a file with missing columns?**
`_validate_expense_columns()` raises a `ValueError` listing exactly which columns are missing. The API returns 400 with the message.

**Q13: How does the frontend communicate with the backend?**
HTML dashboard `script.js` calls `fetch('http://localhost:8000/api/audit')`. FastAPI `api.py` calls `run_audit()` and serialises the result to JSON. Same engine as CLI and Streamlit.

**Q14: What is the difference between your CLI and Streamlit interfaces?**
None — both call `run_audit()`. CLI is for automation/scripts; Streamlit is for interactive exploration.

**Q15: Why 1,005 records?**
Synthetic demo size — 1,005 rows is enough to prove the pipeline works across 7 departments, 8 categories, 12 months. Real corporate data is confidential. Code accepts any file size.

**Q16: How do you handle files with no anomalies?**
`run_audit` returns an empty flagged set; reports still generate; summary shows 0 flagged; risk scores still computed (all Low). No crash.

**Q17: What is the SQLite database for?**
Audit history. Every `run_audit()` call persists a row in `runs` with timestamp, source, row counts, summary. Enables reproducibility and audit trail.

**Q18: How does the budget overrun rule work?**
For each (department, year, month), sum actual expenses. Compare to budget. If actual > budget × (1 + threshold%), flag all transactions in that group.

**Q19: Can I add a new detection rule?**
Yes. Add a function in `src/rules.py` that returns `(bool_series, reason_series)`. Call it inside `apply_rules()`. No other file needs to change.

**Q20: What's the biggest limitation?**
No labelled ground truth. Precision and recall cannot be measured — only flag counts. This is documented honestly in the report.
