"""Fuzzy duplicate detection (complements the exact-match flag from cleaning)."""
from __future__ import annotations
import pandas as pd

DAY_WINDOW = 7

def detect_fuzzy_duplicates(df, day_window=DAY_WINDOW):
    out = df.copy().reset_index(drop=True)
    if out.empty or "amount" not in out.columns or "expense_date" not in out.columns:
        out["fuzzy_duplicate"] = False
        out["duplicate_group"] = pd.NA
        return out
    out["_date"] = pd.to_datetime(out["expense_date"], errors="coerce", format="mixed")
    out["_amount"] = pd.to_numeric(out["amount"], errors="coerce").round(2)
    key_cols = [c for c in ("employee_id", "vendor") if c in out.columns]
    if not key_cols:
        out["fuzzy_duplicate"] = False
        out["duplicate_group"] = pd.NA
        return out.drop(columns=["_date", "_amount"])
    out["_key"] = out[key_cols].astype(str).agg("|".join, axis=1)
    groups = []
    flags = [False] * len(out)
    for key, g in out.groupby("_key"):
        g = g.sort_values("_date")
        used = set()
        for i, row in g.iterrows():
            if i in used:
                continue
            match = g[(g["_amount"] == row["_amount"]) &
                      (g["_date"].sub(row["_date"]).abs().dt.days <= day_window) &
                      (g.index != i)]
            if len(match):
                group_id = f"DUP-{key[:8]}-{len(groups)+1}"
                members = [i] + list(match.index)
                for m in members:
                    flags[m] = True
                    used.add(m)
                groups.append((group_id, members))
    out["fuzzy_duplicate"] = flags
    gid = pd.Series(pd.NA, index=out.index, dtype="object")
    for group_id, members in groups:
        gid.loc[members] = group_id
    out["duplicate_group"] = gid
    return out.drop(columns=["_date", "_amount", "_key"])
