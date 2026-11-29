import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from pathlib import Path
from src.eda import run_eda

def test_eda_produces_files():
    df = pd.read_csv("data/raw/expenses.csv")
    result = run_eda(df, verbose=False)
    assert "numeric_summary" in result
    assert not result["numeric_summary"].empty
    eda_dir = Path("data/processed/eda")
    assert (eda_dir / "numeric_summary.csv").exists()

def test_eda_handles_single_numeric():
    df = pd.DataFrame({"amount":[100,200,300,400,500,600,700,800,900,1000]})
    result = run_eda(df, verbose=False)
    assert "shape" in result
    assert result["shape"]["rows"] == 10
