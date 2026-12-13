# Viva Guide — Likely Questions and Answers

**Q1: Why use three ML algorithms plus Category-wise IQR instead of one model?**
Each captures a different anomaly geometry: **K-Means** detects global distance from spending clusters; **Isolation Forest** isolates rare multi-feature combinations via random tree splits; **LOF** detects local density deviations relative to 20 nearest neighbours; and **Category-wise IQR** sets statistical quartiles per category so expensive categories like Software are judged against their own baseline rather than Food.

**Q2: What does the risk score mean and how is it calculated?**
It is a normalized `0–100` weighted score: `0.40 * ML + 0.25 * Business Rules + 0.20 * Duplicates + 0.15 * Category IQR`. Scores map deterministically to **Low** (`0–24.99`), **Medium** (`25–49.99`), **High** (`50–74.99`), and **Critical** (`75–100`). Because raw amount is not weighted directly, a single legitimate large purchase stays Low unless corroborated by multiple independent signals.

**Q3: Why is `Critical` zero on the sample dataset while `High` has 5 transactions?**
Because reaching `75+ (Critical)` requires multi-signal convergence across independent evidence dimensions (e.g., ML + IQR + policy rules + duplicate match). On our synthetic dataset, the planted outliers have extreme amounts + rules (`High`, max `57.98`), whereas the exact duplicates have normal amounts (`Medium`, `40.33`). This prevents single-dimension false positives from triggering Critical alerts.

**Q4: How do you prevent data leakage?**
All detectors are unsupervised — no target labels exist during training. `StandardScaler` and category quartiles are fit dynamically on the uploaded batch being audited.

**Q5: What is your feature engineering and feature selection approach?**
`src/transformation.py` engineers 19 features: `log1p(amount)` to compress right-skew, `expense_month`, `expense_day`, and `expense_weekday` for temporal patterns, plus one-hot encodings of `department`, `category`, and `payment_method`, scaled with `StandardScaler`. `src/feature_selection.py` runs Variance Threshold, ANOVA F-test, and PCA (90% cumulative variance) as diagnostic analysis while keeping the 19 interpretable features for anomaly detection.

**Q6: Why impute missing values when you also reject invalid rows?**
Invalid rows (unparseable amounts, negative amounts, invalid dates) cannot be audited reliably, so they are quarantined into `invalid_records.csv` with an explicit `rejection_reason`. For optional numeric fields in otherwise valid rows, `impute_missing()` provides opt-in median imputation without losing valid transactions.

**Q7: How are all four interfaces integrated?**
Every interface — CLI (`main.py`), Streamlit (`app.py`), FastAPI (`api.py`), and the HTML/JS dashboard (`web/`) — calls the exact same `run_audit()` function in `src/engine.py`. Updating detection or risk logic updates every interface simultaneously.

**Q8: Is the system deployed live?**
Yes. Both the FastAPI backend (`expense-auditor-api.onrender.com`) and the HTML/JS web dashboard (`expense-auditor-dashboard.onrender.com`) are deployed live on Render and wired to GitHub (`main`).

**Q9: Difference between an anomaly and fraud?**
An anomaly is a statistically or policy-wise unusual observation; fraud is intentional deception. Most anomalies are legitimate edge cases (such as an annual enterprise software renewal). This system prioritizes investigation leads for human auditors and never asserts fraud.

**Q10: How is the system tested?**
`pytest -v` runs **40 automated tests** covering exact risk boundaries (`0, 24, 24.99, 25, 49, 49.99, 50, 74, 74.99, 75, 100`), missing-evidence re-weighting, controlled Low/Medium/Critical transactions, custom CSV and `.xlsx` Excel uploads, malformed inputs, SQLite persistence, and FastAPI endpoints.
