"""FastAPI bridge: exposes src.engine.run_audit() and SQLite history as JSON for web/ dashboard."""
from __future__ import annotations
import io
import sys
from pathlib import Path
import pandas as pd
from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from src.engine import run_audit  # noqa: E402
from src.database import persist_run, list_runs  # noqa: E402

DEFAULT_EXPENSES = PROJECT_ROOT / "data" / "raw" / "expenses.csv"
DEFAULT_BUDGETS = PROJECT_ROOT / "data" / "raw" / "budgets.csv"

app = FastAPI(title="Corporate Expense Anomaly Auditor API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _payload(result) -> dict:
    report = result.report.copy()
    report["expense_date"] = pd.to_datetime(report["expense_date"], errors="coerce")
    report = report.where(pd.notna(report), None)
    s = result.summary
    detectors = [
        {"name": "K-Means",          "flagged": s.get("kmeans_flagged", 0),  "pct": round(s.get("kmeans_flagged", 0) / max(s["total_transactions"], 1) * 100, 2)},
        {"name": "Isolation Forest", "flagged": s.get("iforest_flagged", 0), "pct": round(s.get("iforest_flagged", 0) / max(s["total_transactions"], 1) * 100, 2)},
        {"name": "LOF",              "flagged": s.get("lof_flagged", 0),     "pct": round(s.get("lof_flagged", 0) / max(s["total_transactions"], 1) * 100, 2)},
        {"name": "Category IQR",     "flagged": s.get("iqr_flagged", 0),     "pct": round(s.get("iqr_flagged", 0) / max(s["total_transactions"], 1) * 100, 2)},
    ]
    risk = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    if "risk_level" in report.columns:
        for k, v in report["risk_level"].value_counts().items():
            if k in risk:
                risk[k] = int(v)
    m = report.dropna(subset=["expense_date"]).copy()
    m["month"] = m["expense_date"].dt.strftime("%Y-%m")
    monthly = (
        m.groupby("month")["amount"]
        .sum()
        .reset_index()
        .rename(columns={"amount": "expenses"})
        .sort_values("month")
        .to_dict(orient="records")
    )
    for r in monthly:
        r["expenses"] = float(r["expenses"])

    def _agg(by, name):
        if by not in report.columns:
            return []
        df = report.groupby(by).agg(
            transactions=("amount", "count"),
            total_spend=("amount", "sum"),
            avg_expense=("amount", "mean"),
            flagged=("models_flagged", lambda x: int((x > 0).sum())) if "models_flagged" in report else ("amount", "count"),
        ).reset_index()
        return df.rename(columns={by: name}).round(2).to_dict(orient="records")

    emp = report.groupby("employee_id").agg(
        transactions=("amount", "count"),
        total_spend=("amount", "sum"),
        avg_expense=("amount", "mean"),
        max_risk=("risk_score", "max") if "risk_score" in report else ("amount", "max"),
    ).reset_index().nlargest(50, "total_spend")

    budget = []
    if result.budgets is not None and len(result.budgets) > 0:
        b = result.budgets.copy()
        b.columns = [str(c).strip() for c in b.columns]
        for c in ("year", "month", "budget"):
            if c in b.columns:
                b[c] = pd.to_numeric(b[c], errors="coerce")
        m2 = m.copy()
        if "department" in m2.columns and not m2.empty:
            m2["year"] = m2["expense_date"].dt.year
            m2["month"] = m2["expense_date"].dt.month
            actual = m2.dropna(subset=["year", "month"]).groupby(["department", "year", "month"])["amount"].sum().reset_index(name="actual")
            if {"department", "year", "month", "budget"}.issubset(b.columns) and not actual.empty:
                bm = b.merge(actual, on=["department", "year", "month"], how="left")
                bm["actual"] = bm["actual"].fillna(0)
                bm["variance"] = bm["actual"] - bm["budget"]
                bm["utilisation_pct"] = (bm["actual"] / bm["budget"].replace(0, pd.NA) * 100).fillna(0)
                bm["status"] = bm["variance"].map(lambda v: "Over Budget" if v > 0 else "Within Budget")
                budget = bm.round(2).to_dict(orient="records")
        if not budget and {"department", "budget"}.issubset(b.columns):
            budget = b.round(2).to_dict(orient="records")

    dups = []
    if "fuzzy_duplicate" in report.columns and "duplicate_group" in report.columns:
        for gid, g in report[report["fuzzy_duplicate"] == True].groupby("duplicate_group"):  # noqa: E712
            mem = g[["expense_id", "employee_id", "vendor", "amount", "expense_date"]].copy()
            mem["expense_date"] = mem["expense_date"].dt.strftime("%Y-%m-%d")
            dups.append({
                "group_id": str(gid),
                "size": int(len(g)),
                "total_amount": float(g["amount"].sum()),
                "members": mem.round(2).to_dict(orient="records"),
            })

    txcols = [
        "expense_id", "employee_id", "department", "category", "amount", "expense_date",
        "payment_method", "vendor", "risk_score", "risk_level",
        "ml_risk_score", "rule_risk_score", "duplicate_risk_score", "statistical_risk_score",
        "models_flagged", "detected_by", "rules_triggered", "rule_reasons",
        "anomaly_explanation", "risk_explanation",
    ]
    txcols = [c for c in txcols if c in report.columns]
    tx = report[txcols].copy()
    if "expense_date" in tx.columns:
        tx["expense_date"] = tx["expense_date"].dt.strftime("%Y-%m-%d")
    tx = tx.rename(columns={"anomaly_explanation": "explanation", "rule_reasons": "rules_reasons"})

    return {
        "demo": False,
        "summary": {
            "total_expenses": s.get("total_expenses", 0),
            "total_transactions": s.get("total_transactions", 0),
            "suspicious_transactions": s.get("flagged_transactions", 0),
            "duplicate_transactions": s.get("fuzzy_duplicate_transactions", 0),
            "high_risk_expenses": s.get("high_risk", 0),
            "potential_exposure": s.get("flagged_amount", 0),
            "deltas": {},
        },
        "detectors": detectors,
        "risk_distribution": risk,
        "monthly": monthly,
        "departments": _agg("department", "department"),
        "employees": emp.round(2).to_dict(orient="records"),
        "categories": _agg("category", "category"),
        "budget": budget,
        "duplicates": dups,
        "transactions": tx.to_dict(orient="records"),
        "quarantined_count": int(len(result.invalid)) if getattr(result, "invalid", None) is not None else 0,
        "quarantined_rows": result.invalid.head(25).fillna("").to_dict(orient="records") if getattr(result, "invalid", None) is not None and not result.invalid.empty else [],
    }


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/history")
def history(limit: int = 20):
    try:
        df = list_runs(limit=limit)
        return {"runs": df.to_dict(orient="records")}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/audit")
def audit():
    try:
        return _payload(run_audit(DEFAULT_EXPENSES, DEFAULT_BUDGETS if DEFAULT_BUDGETS.exists() else None, verbose=False))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/upload")
async def upload(file: UploadFile = File(...), budgets_file: UploadFile | None = File(None), amount_limit: float = Form(50000.0), flag_weekends: bool = Form(True)):
    raw = await file.read()
    name = (file.filename or "").lower()
    try:
        if name.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(raw))
        elif name.endswith((".xlsx", ".xls")):
            df = pd.read_excel(io.BytesIO(raw))
        else:
            raise ValueError("Unsupported file format. Please upload a .csv, .xlsx, or .xls file.")

        df.columns = [str(c).strip() for c in df.columns]
        alias_map = {
            "id": "expense_id",
            "transaction_id": "expense_id",
            "tx_id": "expense_id",
            "emp_id": "employee_id",
            "staff_id": "employee_id",
            "dept": "department",
            "expense_category": "category",
            "type": "category",
            "timestamp": "expense_date",
            "date": "expense_date",
            "transaction_date": "expense_date",
            "amount_usd": "amount",
            "amount_inr": "amount",
            "cost": "amount",
            "total": "amount",
            "payment": "payment_method",
            "mode": "payment_method",
            "merchant": "vendor",
            "supplier": "vendor",
        }
        df = df.rename(columns={c: alias_map[c.lower()] for c in df.columns if c.lower() in alias_map and alias_map[c.lower()] not in df.columns})
        if len(raw) > 15 * 1024 * 1024:
            raise ValueError("File exceeds 15 MB limit. Please upload a smaller batch.")
        if len(df) > 50000:
            raise ValueError(f"File has {len(df):,} rows; maximum supported batch size is 50,000 rows.")
        if "expense_id" not in df.columns and len(df) > 0:
            width = max(4, len(str(len(df))))
            df.insert(0, "expense_id", [f"EXP{i:0{width}d}" for i in range(1, len(df) + 1)])
        optional_defaults = {
            "payment_method": "Unspecified",
            "vendor": "General Vendor",
            "department": "General",
            "category": "Miscellaneous",
        }
        for col, default_val in optional_defaults.items():
            if col not in df.columns:
                df[col] = default_val
            else:
                df[col] = df[col].fillna(default_val)

        budgets_df = None
        if budgets_file is not None and budgets_file.filename:
            b_raw = await budgets_file.read()
            b_name = budgets_file.filename.lower()
            budgets_df = pd.read_csv(io.BytesIO(b_raw)) if b_name.endswith(".csv") else pd.read_excel(io.BytesIO(b_raw))

        res = run_audit(df, budgets_df, verbose=False, amount_limit=amount_limit, flag_weekends=flag_weekends)
        res.source_path = file.filename or "<upload>"
        persist_run(res)
        return _payload(res)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
