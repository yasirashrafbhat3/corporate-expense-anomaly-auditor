import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from pathlib import Path
from src.reporting import write_reports

def test_write_reports_creates_csvs():
    class R:
        report = pd.DataFrame({"expense_id":["E1"],"amount":[100],"risk_level":["Low"],
                              "models_flagged":[0],"fuzzy_duplicate":[False]})
        invalid = pd.DataFrame()
        summary = {"total_transactions": 1}
    out = Path("/tmp/test_reports")
    write_reports(R(), out)
    assert (out / "all_transactions.csv").exists()
