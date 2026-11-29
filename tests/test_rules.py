import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from src.rules import detect_rules as apply_rules

def test_weekend_rule():
    df = pd.DataFrame({"expense_id":["E1","E2"],"amount":[100,100],
                       "expense_date":["2024-01-06","2024-01-08"],  # Sat, Mon
                       "department":["A","A"],"category":["X","X"]})
    out = apply_rules(df, budgets=None)
    assert out.loc[0, "rules_triggered"] >= 1

def test_over_policy_rule():
    df = pd.DataFrame({"expense_id":["E1"],"amount":[100000],
                       "expense_date":["2024-01-08"],
                       "department":["A"],"category":["X"]})
    out = apply_rules(df, budgets=None)
    assert out.loc[0, "rule_over_policy"] == True
