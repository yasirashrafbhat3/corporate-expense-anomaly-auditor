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


@app.post("/api/chat")
async def chat_with_aria(payload: dict):
    question = str(payload.get("question") or "").strip()
    summary = payload.get("summary") or {}
    transactions = payload.get("transactions") or []
    history = payload.get("history") or []
    if not question:
        raise HTTPException(status_code=400, detail="Question is required.")

    df = pd.DataFrame(transactions) if transactions else pd.DataFrame()
    q_lower = question.lower()

    filter_action = None
    if any(w in q_lower for w in ("show ", "filter ", "list ", "find ")):
        action = {}
        for lvl in ("Critical", "High", "Medium", "Low"):
            if lvl.lower() in q_lower:
                action["risk"] = lvl
        if not df.empty and "department" in df.columns:
            for dept in df["department"].dropna().unique():
                if str(dept).lower() in q_lower:
                    action["department"] = str(dept)
        if action:
            filter_action = action

    context_lines = [
        f"Total transactions: {summary.get('total_transactions', len(df))}",
        f"Total spend: INR {summary.get('total_expenses', 0):,.2f}",
        f"Flagged suspicious: {summary.get('suspicious_transactions', 0)}",
        f"Duplicate rows: {summary.get('duplicate_transactions', 0)}",
        f"Potential exposure: INR {summary.get('potential_exposure', 0):,.2f}",
    ]
    if not df.empty:
        if "risk_score" in df.columns:
            top5 = df.sort_values("risk_score", ascending=False).head(5)
            context_lines.append("Top 5 highest-risk transactions: " + "; ".join(
                f"{r.get('expense_id')} ({r.get('employee_id')}, {r.get('department')}, {r.get('category')}, INR {float(r.get('amount',0)):,.2f}, score {float(r.get('risk_score',0)):.1f}, {r.get('risk_level')}): {r.get('explanation')}"
                for _, r in top5.iterrows()
            ))
        if "department" in df.columns and "amount" in df.columns:
            dept_grp = df.groupby("department")["amount"].agg(["count", "sum"]).sort_values("sum", ascending=False).head(5)
            context_lines.append("Top departments by spend: " + ", ".join(
                f"{idx}: {int(row['count'])} claims (INR {row['sum']:,.0f})" for idx, row in dept_grp.iterrows()
            ))
        if "category" in df.columns and "amount" in df.columns:
            cat_grp = df.groupby("category")["amount"].agg(["count", "sum"]).sort_values("sum", ascending=False).head(5)
            context_lines.append("Top categories by spend: " + ", ".join(
                f"{idx}: {int(row['count'])} claims (INR {row['sum']:,.0f})" for idx, row in cat_grp.iterrows()
            ))

    import os
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if api_key:
        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            hist_text = "\n".join(f"{m.get('role','user')}: {m.get('text','')}" for m in history[-6:])
            prompt = (
                "You are Yasir, a sharp, human-like Corporate Expense & Audit Advisor helping an employee or finance reviewer. "
                "Answer concisely in plain HTML (<br>, <strong>, bullet points •) using ONLY the audit data below. Never invent numbers.\n\n"
                f"AUDIT DATA:\n" + "\n".join(context_lines) + f"\n\nRECENT CHAT:\n{hist_text}\n\nUSER QUESTION: {question}"
            )
            resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            if resp and resp.text:
                return {"reply": resp.text.strip(), "filter_action": filter_action, "source": "gemini"}
        except Exception:
            pass

    if any(g == q_lower.rstrip("!?., ") or q_lower.startswith(g + " ") for g in ("hi", "hello", "hey", "yo", "sup", "hola", "namaste")):
        status_note = f"Right now I have <strong>{len(df):,} transactions</strong> loaded and ready." if not df.empty else "Upload a CSV/Excel expense file or click <strong>Demo Record (1,005)</strong> whenever you're ready."
        return {
            "reply": f"Hey! 👋 I'm <strong>Yasir</strong>, your Corporate Expense &amp; Policy Advisor. {status_note} Ask me anything about flagged claims, departments, weekend spend, duplicates, or specific IDs like <code>EXP0001</code>.",
            "filter_action": None,
            "source": "local",
        }

    if any(p in q_lower for p in ("what is new", "what's new", "who are you", "what can you do", "help", "features", "capabilities")):
        return {
            "reply": (
                "Here is what I can do for you right now:<br>"
                "• <strong>Live Ledger Analysis:</strong> Break down spend and risk by department, category, employee, or weekend dates.<br>"
                "• <strong>Deep Claim Lookup:</strong> Paste any Expense ID (e.g., <code>EXP0012</code>) or Employee ID (<code>EMP104</code>) for full anomaly &amp; ML detector explanations.<br>"
                "• <strong>One-Click Dashboard Filtering:</strong> Say <em>'Show High risk in Finance'</em> and I'll filter the Audit table for you automatically.<br>"
                "• <strong>Policy &amp; Export Guidance:</strong> Explain corporate rules, row quarantine notices, or accounting-ready CSV exports."
            ),
            "filter_action": None,
            "source": "local",
        }

    if df.empty:
        return {"reply": "Please upload a CSV/Excel expense sheet or click <strong>Demo Record (1,005)</strong> first so I can analyze your transactions.", "filter_action": None, "source": "local"}

    import re
    id_m = re.search(r"\bEXP\d+\b", question, re.I)
    if id_m and "expense_id" in df.columns:
        tid = id_m.group(0).upper()
        sub = df[df["expense_id"].astype(str).str.upper() == tid]
        if sub.empty:
            return {"reply": f"I checked all {len(df):,} rows, but <strong>{tid}</strong> is not in this file.", "filter_action": None, "source": "local"}
        r = sub.iloc[0]
        reply = (
            f"Here is the full audit breakdown for <strong>{tid}</strong>:<br>"
            f"• <strong>Employee &amp; Dept:</strong> {r.get('employee_id')} ({r.get('department')})<br>"
            f"• <strong>Expense:</strong> ₹{float(r.get('amount',0)):,.2f} — {r.get('category')} at {r.get('vendor')} ({r.get('expense_date')})<br>"
            f"• <strong>Risk Score:</strong> <strong>{float(r.get('risk_score',0)):.1f} / 100</strong> ({r.get('risk_level')})<br>"
            f"• <strong>Detectors &amp; Rules:</strong> {r.get('detected_by')} · {r.get('rules_reasons')}<br>"
            f"• <strong>Audit Note:</strong> {r.get('explanation')}"
        )
        return {"reply": reply, "filter_action": None, "source": "local"}

    emp_m = re.search(r"\bEMP\d+\b", question, re.I)
    if emp_m and "employee_id" in df.columns:
        eid = emp_m.group(0).upper()
        sub = df[df["employee_id"].astype(str).str.upper() == eid]
        if sub.empty:
            return {"reply": f"No expenses found for <strong>{eid}</strong>.", "filter_action": None, "source": "local"}
        top_r = sub.sort_values("risk_score", ascending=False).iloc[0]
        flagged_cnt = int((sub["risk_level"].isin(["High", "Critical"])).sum()) if "risk_level" in sub.columns else 0
        reply = (
            f"<strong>{eid}</strong> has <strong>{len(sub)}</strong> claims totaling <strong>₹{sub['amount'].sum():,.2f}</strong> "
            f"(avg ₹{sub['amount'].mean():,.2f}).<br>"
            f"• <strong>High/Critical Flags:</strong> {flagged_cnt}<br>"
            f"• <strong>Highest-Risk Claim:</strong> {top_r.get('expense_id')} (₹{float(top_r.get('amount',0)):,.2f}, score {float(top_r.get('risk_score',0)):.1f} — {top_r.get('risk_level')})"
        )
        return {"reply": reply, "filter_action": None, "source": "local"}

    if "weekend" in q_lower and "expense_date" in df.columns:
        dt = pd.to_datetime(df["expense_date"], errors="coerce")
        wk = df[dt.dt.dayofweek.isin([5, 6])]
        reply = f"I found <strong>{len(wk):,} weekend transactions</strong> totaling <strong>₹{wk['amount'].sum():,.2f}</strong> across the dataset."
        if not wk.empty and "department" in wk.columns:
            top_d = wk.groupby("department")["amount"].sum().idxmax()
            reply += f" <strong>{top_d}</strong> accounts for the highest weekend spend."
        return {"reply": reply, "filter_action": filter_action, "source": "local"}

    if "department" in q_lower or "dept" in q_lower:
        grp = df.groupby("department").agg(claims=("amount", "count"), spend=("amount", "sum"), avg_risk=("risk_score", "mean")).sort_values("spend", ascending=False)
        lines = [f"• <strong>{d}:</strong> {int(r.claims):,} claims · ₹{r.spend:,.0f} (avg risk {r.avg_risk:.1f})" for d, r in grp.head(5).iterrows()]
        return {"reply": "<strong>Department Spend &amp; Risk Breakdown:</strong><br>" + "<br>".join(lines), "filter_action": filter_action, "source": "local"}

    if "category" in q_lower or "categories" in q_lower or "meals" in q_lower or "travel" in q_lower:
        grp = df.groupby("category").agg(claims=("amount", "count"), spend=("amount", "sum")).sort_values("spend", ascending=False)
        lines = [f"• <strong>{c}:</strong> {int(r.claims):,} claims · ₹{r.spend:,.0f}" for c, r in grp.head(5).iterrows()]
        return {"reply": "<strong>Top Expense Categories:</strong><br>" + "<br>".join(lines), "filter_action": filter_action, "source": "local"}

    if any(w in q_lower for w in ("high", "critical", "risk", "flag", "anomal", "suspicious")):
        hc = df[df["risk_level"].isin(["High", "Critical"])].sort_values("risk_score", ascending=False)
        if hc.empty:
            return {"reply": "Great news—there are <strong>0 High or Critical</strong> risk transactions in this dataset.", "filter_action": filter_action, "source": "local"}
        lines = [
            f"• <strong>{r.expense_id}</strong> ({r.employee_id}, {r.department}, {r.category}): ₹{float(r.amount):,.2f} — Score <strong>{float(r.risk_score):.1f}</strong> ({r.risk_level})"
            for _, r in hc.head(4).iterrows()
        ]
        return {"reply": f"Found <strong>{len(hc):,} High/Critical</strong> claims. Here are the top ones:<br>" + "<br>".join(lines), "filter_action": filter_action or {"risk": "High"}, "source": "local"}

    if "employee" in q_lower or "who" in q_lower:
        grp = df.groupby("employee_id").agg(claims=("amount", "count"), spend=("amount", "sum"), max_risk=("risk_score", "max")).sort_values("max_risk", ascending=False)
        lines = [f"• <strong>{e}:</strong> max score <strong>{r.max_risk:.1f}</strong> ({int(r.claims)} claims, ₹{r.spend:,.0f})" for e, r in grp.head(4).iterrows()]
        return {"reply": "<strong>Employees Ranked by Peak Risk Score:</strong><br>" + "<br>".join(lines), "filter_action": filter_action, "source": "local"}

    if "dup" in q_lower:
        dups = df[df.get("fuzzy_duplicate", False) == True] if "fuzzy_duplicate" in df.columns else pd.DataFrame()
        return {"reply": f"There are <strong>{len(dups):,} duplicate-flagged transactions</strong> totaling <strong>₹{dups['amount'].sum() if not dups.empty else 0:,.2f}</strong>.", "filter_action": filter_action, "source": "local"}

    if "policy" in q_lower or "limit" in q_lower or "rule" in q_lower:
        return {"reply": "<strong>Active Corporate Policy Guardrails:</strong><br>• Single Claim Limit (customizable before upload, default ₹50,000)<br>• Weekend Spend Flag (Saturday/Sunday transactions)<br>• Employee Frequency Spike (&gt;3σ above peer average)<br>• Repeated Vendor + Exact Amount Check<br>• Department Monthly Budget Overrun Check", "filter_action": None, "source": "local"}

    hc_cnt = int(df["risk_level"].isin(["High", "Critical"]).sum()) if "risk_level" in df.columns else 0
    total_spend = float(df["amount"].sum()) if "amount" in df.columns else 0.0
    exposure = float(summary.get("potential_exposure", 0) or 0)
    return {
        "reply": (
            f"<strong>Audit Snapshot ({len(df):,} transactions):</strong><br>"
            f"• <strong>Total Spend:</strong> ₹{total_spend:,.2f}<br>"
            f"• <strong>High / Critical Claims:</strong> {hc_cnt:,}<br>"
            f"• <strong>Potential Exposure:</strong> ₹{exposure:,.2f}<br>"
            "Ask me things like <em>'Show High risk in Sales'</em>, <em>'Check weekend spend'</em>, <em>'Department breakdown'</em>, or any ID like <code>EXP0001</code>."
        ),
        "filter_action": filter_action,
        "source": "local",
    }
