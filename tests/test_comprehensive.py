"""Comprehensive Phase 6 test suite: risk boundaries, dataset variations, edge cases, DB, and FastAPI."""
from __future__ import annotations
import io
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.risk import compute_risk, classify_risk_score
from src.engine import run_audit, engine_flags
from src.cleaning import clean_expenses, impute_missing
from src.database import persist_run, list_runs
from api import app


@pytest.mark.parametrize(
    "score,expected",
    [
        (0.0, "Low"),
        (24.0, "Low"),
        (24.99, "Low"),
        (25.0, "Medium"),
        (49.0, "Medium"),
        (49.99, "Medium"),
        (50.0, "High"),
        (74.0, "High"),
        (74.99, "High"),
        (75.0, "Critical"),
        (100.0, "Critical"),
        (-5.0, "Low"),
        (120.0, "Critical"),
    ],
)
def test_risk_score_exact_boundaries(score, expected):
    assert classify_risk_score(score) == expected


def test_compute_risk_controlled_transactions():
    """Verify normal, moderate, high, and critical transactions produce exact expected math and explanations."""
    df = pd.DataFrame([
        # Row 0: Normal transaction -> 0 across all 4 components -> 0.0 (Low)
        {
            "kmeans_anomaly": False, "if_anomaly": False, "lof_anomaly": False,
            "rule_hits": 0, "possible_duplicate": False, "fuzzy_duplicate": False,
            "iqr_anomaly": False, "iqr_score": 0.0, "iqr_q1": 1000.0, "iqr_q3": 3000.0,
            "detected_by": "None", "rule_reasons": "No rule violation",
        },
        # Row 1: Moderately unusual (1/3 ML votes = 33.33, 1 rule = 25, no dup = 0, no IQR = 0)
        # 0.40 * 33.333 + 0.25 * 25 = 13.33 + 6.25 = 19.58 -> Low, or with 2 rules (50): 13.33 + 12.50 = 25.83 -> Medium
        {
            "kmeans_anomaly": True, "if_anomaly": False, "lof_anomaly": False,
            "rule_hits": 2, "possible_duplicate": False, "fuzzy_duplicate": False,
            "iqr_anomaly": False, "iqr_score": 0.0, "iqr_q1": 1000.0, "iqr_q3": 3000.0,
            "detected_by": "K-Means", "rule_reasons": "Weekend transaction; Repeated vendor + amount combination",
        },
        # Row 2: Critical convergence (3/3 ML = 100, 3 rules = 75, exact dup = 100, extreme IQR = 100)
        # 0.40*100 + 0.25*75 + 0.20*100 + 0.15*100 = 40 + 18.75 + 20 + 15 = 93.75 -> Critical
        {
            "kmeans_anomaly": True, "if_anomaly": True, "lof_anomaly": True,
            "rule_hits": 3, "possible_duplicate": True, "fuzzy_duplicate": True,
            "iqr_anomaly": True, "iqr_score": 10000.0, "iqr_q1": 1000.0, "iqr_q3": 3000.0,
            "detected_by": "K-Means, Isolation Forest, LOF, Category-wise IQR",
            "rule_reasons": "Amount exceeds policy limit of 50,000; Weekend transaction; Department over budget for month",
        },
    ])
    out = compute_risk(df)
    assert out.loc[0, "risk_score"] == 0.0
    assert out.loc[0, "risk_level"] == "Low"
    assert "Within normal operating parameters" in out.loc[0, "risk_explanation"]

    assert out.loc[1, "risk_level"] == "Medium"
    assert 25.0 <= out.loc[1, "risk_score"] < 50.0
    assert "K-Means" in out.loc[1, "risk_explanation"]

    assert out.loc[2, "risk_score"] == 93.75
    assert out.loc[2, "risk_level"] == "Critical"
    assert "Exact duplicate match" in out.loc[2, "risk_explanation"]


def test_compute_risk_missing_evidence_reweights():
    """When duplicate & rule columns are absent, remaining weights (ML 0.40, IQR 0.15) re-normalize to 1.0."""
    df = pd.DataFrame([
        {"kmeans_anomaly": True, "if_anomaly": True, "lof_anomaly": True, "iqr_anomaly": True, "iqr_score": 5000.0, "iqr_q1": 100.0, "iqr_q3": 1100.0}
    ])
    out = compute_risk(df)
    assert out.loc[0, "risk_score"] == 100.0
    assert out.loc[0, "risk_level"] == "Critical"
    assert "Missing evidence re-weighted" in out.loc[0, "risk_explanation"]


def _make_sample_df(n=12, custom_domain=False):
    rows = []
    for i in range(n):
        rows.append({
            "expense_id": f"TX-{i+1:03d}",
            "employee_id": f"E{(i % 4) + 1:02d}",
            "department": ("R&D" if i % 2 == 0 else "Operations") if custom_domain else ("IT" if i % 2 == 0 else "Sales"),
            "category": ("Cloud" if i % 2 == 0 else "Logistics") if custom_domain else ("Software" if i % 2 == 0 else "Travel"),
            "amount": 2500.0 + (i * 150.0) if i < n - 1 else 95000.0,
            "expense_date": f"2026-06-{(i % 28) + 1:02d}",
            "payment_method": "Corporate Card" if i % 2 == 0 else "Bank Transfer",
            "vendor": f"Vendor_{(i % 3) + 1}",
        })
    return pd.DataFrame(rows)


def test_small_and_custom_excel_datasets(tmp_path):
    """System works dynamically on a 12-row dataset and a custom-domain .xlsx Excel upload."""
    engine_flags.run_eda = False
    try:
        small_df = _make_sample_df(n=12, custom_domain=False)
        res_small = run_audit(small_df, verbose=False)
        assert res_small.summary["total_transactions"] == 12
        assert "risk_explanation" in res_small.report.columns

        custom_df = _make_sample_df(n=15, custom_domain=True)
        xlsx_path = tmp_path / "custom_expenses.xlsx"
        custom_df.to_excel(xlsx_path, index=False)

        budgets_df = pd.DataFrame([
            {"department": "R&D", "year": 2026, "month": 6, "budget": 10000.0},
            {"department": "Operations", "year": 2026, "month": 6, "budget": 500000.0},
        ])
        res_xlsx = run_audit(xlsx_path, budgets=budgets_df, verbose=False)
        assert res_xlsx.summary["total_transactions"] == 15
        assert (res_xlsx.report["rule_reasons"].str.contains("Department over budget")).any()
    finally:
        engine_flags.run_eda = True


def test_dirty_inputs_and_missing_values():
    """Currency symbols, negative amounts, bad dates, and median imputation behave safely."""
    raw = pd.DataFrame([
        {"expense_id": "1", "employee_id": "E1", "department": "it", "category": "software", "amount": "₹12,500.50", "expense_date": "2026-05-01", "payment_method": "Card", "vendor": "AWS"},
        {"expense_id": "2", "employee_id": "E2", "department": "HR", "category": "Food", "amount": "-200", "expense_date": "2026-05-02", "payment_method": "Cash", "vendor": "Cafe"},
        {"expense_id": "3", "employee_id": "E3", "department": "Sales", "category": "Travel", "amount": "invalid", "expense_date": "not-a-date", "payment_method": "Card", "vendor": "Air"},
    ])
    cleaned, invalid = clean_expenses(raw, verbose=False)
    assert len(cleaned) == 1
    assert cleaned.loc[0, "department"] == "IT"
    assert cleaned.loc[0, "category"] == "Software"
    assert cleaned.loc[0, "amount"] == 12500.50
    assert len(invalid) == 2

    df_num = pd.DataFrame({"amount": [100.0, None, 300.0]})
    imputed_df, info = impute_missing(df_num, verbose=False)
    assert imputed_df["amount"].isna().sum() == 0
    assert imputed_df.loc[1, "amount"] == 200.0
    assert info["amount"]["count"] == 1


def test_sqlite_persistence(tmp_path):
    engine_flags.run_eda = False
    try:
        res = run_audit(_make_sample_df(12), verbose=False)
        db_file = tmp_path / "test_audit.db"
        run_id = persist_run(res, db_path=db_file)
        assert run_id == 1
        runs = list_runs(db_path=db_file)
        assert len(runs) == 1
        assert runs.loc[0, "total_rows"] == 12
    finally:
        engine_flags.run_eda = True


def test_fastapi_endpoints():
    engine_flags.run_eda = False
    try:
        client = TestClient(app)
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json() == {"ok": True}

        df = _make_sample_df(12)
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        r_up = client.post("/api/upload", files={"file": ("sample.csv", csv_bytes, "text/csv")})
        assert r_up.status_code == 200
        payload = r_up.json()
        assert payload["demo"] is False
        assert payload["summary"]["total_transactions"] == 12
        assert "risk_explanation" in payload["transactions"][0]

        # Excel upload via FastAPI
        buf = io.BytesIO()
        df.to_excel(buf, index=False)
        r_xl = client.post(
            "/api/upload",
            files={"file": ("sample.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_xl.status_code == 200
        assert r_xl.json()["summary"]["total_transactions"] == 12

        # Missing required columns returns 400
        bad_csv = b"col_a,col_b\n1,2\n"
        r_bad = client.post("/api/upload", files={"file": ("bad.csv", bad_csv, "text/csv")})
        assert r_bad.status_code == 400
    finally:
        engine_flags.run_eda = True
