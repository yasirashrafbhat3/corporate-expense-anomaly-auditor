import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd

def test_load_file_csv():
    from src.engine import load_file
    df = load_file("data/raw/expenses.csv")
    assert len(df) > 0
    assert "amount" in df.columns

def test_missing_column_raises():
    from src.engine import _validate_expense_columns
    import pytest
    df = pd.DataFrame({"amount":[100]})
    with pytest.raises(ValueError, match="Missing required expense columns"):
        _validate_expense_columns(df)
