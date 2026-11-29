"""Rule-based detectors for common expense-policy violations."""
from __future__ import annotations
import numpy as np
import pandas as pd

DEFAULT_AMOUNT_LIMIT = 50000.0
WEEKEND_DAYS = {5, 6}

def _safe_date(series):
    return pd.to_datetime(series, errors="coerce", format="mixed")

def detect_rules(df, amount_limit=DEFAULT_AMOUNT_LIMIT, budgets=None, freq_z=3.0):
    out = df.copy()
    reasons = pd.Series("", index=out.index, dtype="object")
    hits = pd.Series(0, index=out.index, dtype="int64")

    def add(mask, text):
        nonlocal reasons, hits
        mask = mask.fillna(False).astype(bool)
        reasons = reasons.where(~mask, np.where(reasons.eq(""), text, reasons + "; " + text))
        hits = hits + mask.astype(int)

    amt = pd.to_numeric(out.get("amount", pd.Series(0, index=out.index)), errors="coerce")
    add(amt > amount_limit, f"Amount exceeds policy limit of {amount_limit:,.0f}")

    dates = _safe_date(out.get("expense_date", pd.Series(pd.NaT, index=out.index)))
    add(dates.dt.dayofweek.isin(WEEKEND_DAYS), "Weekend transaction")

    if "employee_id" in out.columns:
        counts = out.groupby("employee_id")["employee_id"].transform("count").astype(float)
        mu, sd = counts.mean(), counts.std(ddof=0)
        if sd > 0:
            z = (counts - mu) / sd
            add(z > freq_z, f"Employee transaction frequency > {freq_z:.0f} sigma")

    if "vendor" in out.columns:
        key = out["vendor"].astype(str).str.strip().str.lower() + "|" + amt.round(2).astype(str)
        dup = key.duplicated(keep=False)
        add(dup, "Repeated vendor + amount combination")

    if budgets is not None and "department" in out.columns:
        b = budgets.copy()
        for c in ("year", "month", "budget"):
            if c in b.columns:
                b[c] = pd.to_numeric(b[c], errors="coerce")
        d = dates.dt.year.rename("year").to_frame().join(dates.dt.month.rename("month"))
        merged = out.assign(year=d["year"].values, month=d["month"].values).merge(
            b[[c for c in ("department", "year", "month", "budget") if c in b.columns]],
            on=[c for c in ("department", "year", "month") if c in b.columns and c in ("department","year","month")],
            how="left", suffixes=("", "_b"))
        actual = merged.groupby(["department", "year", "month"])["amount"].transform("sum")
        add(merged["budget"].notna() & (actual > merged["budget"]), "Department over budget for month")

    out["rule_hits"] = hits
    out["rule_reasons"] = reasons.where(reasons.ne(""), "No rule violation")
    return out
