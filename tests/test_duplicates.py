import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from src.duplicates import detect_fuzzy_duplicates

def test_fuzzy_duplicate_groups():
    df = pd.DataFrame({"expense_id":["E1","E2","E3"],"employee_id":["A","A","A"],
                       "vendor":["Acme Travels","Acme Travels","Different"],
                       "amount":[100,100,500],"expense_date":["2024-01-01","2024-01-02","2024-01-03"]})
    out = detect_fuzzy_duplicates(df)
    assert "fuzzy_duplicate" in out.columns
    assert out["fuzzy_duplicate"].sum() >= 2
