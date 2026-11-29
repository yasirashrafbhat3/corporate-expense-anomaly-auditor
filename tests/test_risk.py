import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from src.risk import compute_risk

def test_risk_score_range():
    df = pd.DataFrame({"amount":[100,200,300],"models_flagged":[0,1,4],
                       "iqr_score":[0,0,1000],"rule_hits":[0,0,4]})
    out = compute_risk(df)
    assert "risk_score" in out.columns
    assert out["risk_score"].min() >= 0
    assert out["risk_score"].max() <= 100

def test_risk_level_labels():
    df = pd.DataFrame({"amount":[100,200,300],"models_flagged":[0,1,4],
                       "iqr_score":[0,0,1000],"rule_hits":[0,0,4]})
    out = compute_risk(df)
    assert set(out["risk_level"].unique()).issubset({"Low","Medium","High","Critical"})
