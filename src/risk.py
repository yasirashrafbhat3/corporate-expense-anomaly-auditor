"""Weighted risk scoring for audited transactions."""
from __future__ import annotations
import numpy as np
import pandas as pd

WEIGHTS = {"models": 0.40, "iqr": 0.25, "rules": 0.20, "amount": 0.15}
LEVELS = [(75, "Critical"), (50, "High"), (25, "Medium"), (0, "Low")]

def _normalize(series, upper=None):
    s = pd.to_numeric(series, errors="coerce").fillna(0.0).clip(lower=0)
    cap = float(upper) if upper and upper > 0 else float(s.max() or 1.0)
    return (s / cap).clip(0, 1)

def compute_risk(report):
    out = report.copy()
    n_models = out.get("models_flagged", pd.Series(0, index=out.index))
    model_score = (pd.to_numeric(n_models, errors="coerce").fillna(0).clip(0, 4) / 4.0)
    iqr_score = _normalize(out.get("iqr_score", pd.Series(0, index=out.index)))
    rule_score = (pd.to_numeric(out.get("rule_hits", pd.Series(0, index=out.index)), errors="coerce").fillna(0).clip(0, 4) / 4.0)
    amount_score = _normalize(out.get("amount", pd.Series(0, index=out.index)))
    weighted = (WEIGHTS["models"] * model_score + WEIGHTS["iqr"] * iqr_score +
                WEIGHTS["rules"] * rule_score + WEIGHTS["amount"] * amount_score) * 100.0
    out["risk_score"] = weighted.round(2)
    out["risk_level"] = pd.cut(out["risk_score"], bins=[-0.01, 25, 50, 75, 100.01],
                               labels=["Low", "Medium", "High", "Critical"]).astype(str)
    return out
