"""End-to-end smoke tests. Run with: pytest -q"""
from pathlib import Path
import pandas as pd
import pytest
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.engine import run_audit, load_file
from src.api_connectors import available_connectors, fetch_from

SAMPLE = PROJECT_ROOT / "data" / "raw" / "expenses.csv"

def test_sample_file_exists():
    assert SAMPLE.exists()

def test_load_file_csv():
    df = load_file(SAMPLE)
    assert len(df) > 0
    for col in ("expense_id","employee_id","department","category",
                "amount","expense_date","payment_method","vendor"):
        assert col in df.columns

def test_run_audit_end_to_end():
    result = run_audit(SAMPLE, verbose=False)
    assert result.report is not None and len(result.report) > 0
    for col in ("models_flagged","review_priority","risk_score","risk_level",
                "rule_hits","fuzzy_duplicate"):
        assert col in result.report.columns
    assert result.summary["total_transactions"] == len(result.report)
    assert 0 <= result.report["risk_score"].max() <= 100

def test_missing_column_error():
    bad = pd.DataFrame({"expense_id":["X"],"amount":[100]})
    with pytest.raises(ValueError, match="Missing required expense columns"):
        run_audit(bad, verbose=False)

def test_connectors_are_stubs():
    for name, ok in available_connectors().items():
        assert ok is False, f"{name} should be unconfigured in CI"

def test_connector_requires_credentials():
    with pytest.raises(RuntimeError, match="not configured"):
        fetch_from("sap")
