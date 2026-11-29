import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from src.cleaning import clean_expenses, impute_missing

def test_clean_rejects_bad_amount():
    df = pd.DataFrame({"expense_id":["E1","E2"],"employee_id":["A","B"],
                       "department":["Sales","Sales"],"category":["Travel","Travel"],
                       "amount":["not_a_number","100"],"expense_date":["2024-01-01","2024-01-02"],
                       "payment_method":["Card","Card"],"vendor":["X","Y"]})
    cleaned, invalid = clean_expenses(df, verbose=False)
    assert len(cleaned) == 1
    assert len(invalid) == 1
    assert "rejection_reason" in invalid.columns

def test_clean_flags_duplicates():
    df = pd.DataFrame({"expense_id":["E1","E1"],"employee_id":["A","A"],
                       "department":["Sales","Sales"],"category":["Travel","Travel"],
                       "amount":[100,100],"expense_date":["2024-01-01","2024-01-01"],
                       "payment_method":["Card","Card"],"vendor":["X","X"]})
    cleaned, _ = clean_expenses(df, verbose=False)
    assert cleaned["possible_duplicate"].sum() == 2

def test_impute_missing_median():
    df = pd.DataFrame({"amount":[100.0, None, 300.0]})
    out, report = impute_missing(df, verbose=False)
    assert out["amount"].tolist() == [100.0, 200.0, 300.0]
