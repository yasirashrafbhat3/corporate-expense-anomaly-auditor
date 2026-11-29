import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from src.rules import detect_rules

def test_rules_pipeline_runs():
    df = pd.DataFrame({"expense_id":["E1","E2"],"amount":[100,100000],
                       "expense_date":["2024-01-06","2024-01-08"],
                       "department":["A","A"],"category":["X","X"]})
    out = detect_rules(df, budgets=None)
    assert "rule_hits" in out.columns
    assert "rule_reasons" in out.columns
    assert len(out) == 2

def test_rule_hits_numeric():
    df = pd.DataFrame({"expense_id":["E1"],"amount":[100000],
                       "expense_date":["2024-01-06"],
                       "department":["A"],"category":["X"]})
    out = detect_rules(df, budgets=None)
    assert out["rule_hits"].iloc[0] >= 1
