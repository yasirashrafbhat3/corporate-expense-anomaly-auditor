"""Corporate Expense Anomaly Auditor — Streamlit dashboard.

Uses the same engine (src/engine.run_audit) as the CLI (main.py).
"""
from __future__ import annotations
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.engine import run_audit  # noqa: E402

st.set_page_config(page_title="Corporate Expense Anomaly Auditor", page_icon="🔎", layout="wide")
st.title("Corporate Expense Anomaly Auditor")
st.caption("AI-powered expense monitoring, anomaly detection and budget analytics")

@st.cache_data(show_spinner=False)
def _run(expenses_bytes, expenses_name, budgets_bytes, budgets_name):
    import io
    exp_df = pd.read_csv(io.BytesIO(expenses_bytes)) if expenses_name.endswith(".csv") else pd.read_excel(io.BytesIO(expenses_bytes))
    b_df = None
    if budgets_bytes is not None:
        b_df = pd.read_csv(io.BytesIO(budgets_bytes)) if budgets_name.endswith(".csv") else pd.read_excel(io.BytesIO(budgets_bytes))
    return run_audit(exp_df, b_df, verbose=False)

def _money(v): return f"₹{v:,.0f}"

# --- Sidebar ---------------------------------------------------------------
st.sidebar.header("Data source")
exp_file = st.sidebar.file_uploader("Expense file (CSV or Excel)", type=["csv","xlsx","xls"])
bud_file = st.sidebar.file_uploader("Budget file (optional, CSV or Excel)", type=["csv","xlsx","xls"])
run_btn = st.sidebar.button("Run expense audit", type="primary", use_container_width=True)

if "result" not in st.session_state:
    st.session_state.result = None

if run_btn or (st.session_state.result is None and exp_file is not None):
    try:
        with st.spinner("Running audit..."):
            exp_bytes = exp_file.getvalue() if exp_file else (PROJECT_ROOT/"data/raw/expenses.csv").read_bytes()
            exp_name = exp_file.name if exp_file else "expenses.csv"
            bud_bytes = bud_file.getvalue() if bud_file else None
            bud_name = bud_file.name if bud_file else ""
            st.session_state.result = _run(exp_bytes, exp_name, bud_bytes, bud_name)
    except Exception as e:
        st.error(f"Audit failed: {e}")
        st.stop()

result = st.session_state.result
if result is None:
    st.info("Upload an expense file in the sidebar, or click 'Run expense audit' to use the built-in sample.")
    st.stop()

report = result.report.copy()
report["expense_date"] = pd.to_datetime(report["expense_date"], errors="coerce")
report["month_label"] = report["expense_date"].dt.strftime("%Y-%m")
report["year"] = report["expense_date"].dt.year
report["month"] = report["expense_date"].dt.month

s = result.summary

# --- KPIs ------------------------------------------------------------------
st.subheader("Overview")
c = st.columns(6)
c[0].metric("Transactions", f"{s['total_transactions']:,}")
c[1].metric("Total expense", _money(s['total_expenses']))
c[2].metric("Flagged", f"{s['flagged_transactions']:,}")
c[3].metric("High/Critical risk", f"{s.get('high_risk',0):,}")
c[4].metric("Duplicates", f"{s.get('fuzzy_duplicate_transactions',0):,}")
c[5].metric("Invalid records", f"{s['invalid_records']:,}")

st.divider()

# --- Detection summary -----------------------------------------------------
st.subheader("Detection summary")
d = st.columns(4)
d[0].metric("K-Means", s["kmeans_flagged"])
d[1].metric("Isolation Forest", s["iforest_flagged"])
d[2].metric("LOF", s["lof_flagged"])
d[3].metric("Category IQR", s["iqr_flagged"])

if "risk_level" in report.columns:
    rc = report["risk_level"].value_counts().reindex(["Critical","High","Medium","Low"], fill_value=0).reset_index()
    rc.columns = ["Risk level","Transactions"]
    st.plotly_chart(px.bar(rc, x="Risk level", y="Transactions", color="Risk level", text="Transactions",
                           title="Risk level distribution"), use_container_width=True)
st.caption("Flags indicate unusual patterns requiring human investigation — not proof of fraud.")

st.divider()

# --- Investigation table ---------------------------------------------------
st.subheader("Transaction investigation")
f1, f2, f3 = st.columns(3)
depts = sorted(report["department"].dropna().unique()) if "department" in report else []
cats = sorted(report["category"].dropna().unique()) if "category" in report else []
levels = sorted(report["risk_level"].dropna().unique()) if "risk_level" in report else []
sel_d = f1.multiselect("Department", depts, default=depts)
sel_c = f2.multiselect("Category", cats, default=cats)
sel_l = f3.multiselect("Risk level", levels, default=levels)
mask = pd.Series(True, index=report.index)
if "department" in report: mask &= report["department"].isin(sel_d)
if "category" in report: mask &= report["category"].isin(sel_c)
if "risk_level" in report: mask &= report["risk_level"].isin(sel_l)
filtered = report[mask]
show_cols = [c for c in ["expense_id","employee_id","department","category","amount","expense_date",
                         "vendor","risk_score","risk_level","models_flagged","detected_by",
                         "rules_triggered","anomaly_explanation"] if c in filtered.columns]
st.dataframe(filtered[show_cols].sort_values("risk_score", ascending=False) if "risk_score" in filtered.columns else filtered[show_cols],
             use_container_width=True, hide_index=True)
st.download_button("Download filtered CSV", filtered.to_csv(index=False).encode(),
                   file_name="filtered_audit.csv", mime="text/csv")

st.divider()

# --- Duplicates ------------------------------------------------------------
st.subheader("Duplicate transactions")
if "fuzzy_duplicate" in report.columns:
    dup = report[report["fuzzy_duplicate"]==True]  # noqa: E712
    if len(dup)==0:
        st.success("No fuzzy duplicates detected.")
    else:
        st.dataframe(dup[[c for c in ["expense_id","employee_id","vendor","amount","expense_date","duplicate_group"] if c in dup.columns]],
                     use_container_width=True, hide_index=True)
        st.download_button("Download duplicates", dup.to_csv(index=False).encode(),
                           file_name="duplicates.csv", mime="text/csv")
else:
    st.info("Duplicate detection not available.")

st.divider()

# --- Department / Employee / Category --------------------------------------
st.subheader("Department analysis")
if "department" in report.columns:
    dept_summary = report.groupby("department").agg(
        transactions=("amount","count"), total_spend=("amount","sum"),
        avg_expense=("amount","mean"),
        flagged=("models_flagged", lambda x:(x>0).sum()) if "models_flagged" in report else ("amount","count"),
    ).reset_index()
    a,b = st.columns(2)
    a.plotly_chart(px.bar(dept_summary, x="department", y="total_spend", title="Total spend by department", text_auto=".2s"), use_container_width=True)
    b.plotly_chart(px.bar(dept_summary, x="department", y="flagged", color="department", title="Flagged by department"), use_container_width=True)

st.subheader("Employee analysis")
if "employee_id" in report.columns:
    emp = report.groupby("employee_id").agg(
        transactions=("amount","count"), total_spend=("amount","sum"),
        avg_expense=("amount","mean"),
        max_risk=("risk_score","max") if "risk_score" in report else ("amount","max"),
    ).reset_index().nlargest(20,"total_spend")
    st.dataframe(emp, use_container_width=True, hide_index=True)

st.subheader("Category analysis")
if "category" in report.columns:
    cat = report.groupby("category").agg(
        transactions=("amount","count"), total_spend=("amount","sum"),
        avg_expense=("amount","mean"),
        flagged=("models_flagged", lambda x:(x>0).sum()) if "models_flagged" in report else ("amount","count"),
    ).reset_index().sort_values("total_spend", ascending=False)
    st.plotly_chart(px.bar(cat, x="category", y="total_spend", color="flagged", title="Spend and flagged count by category"), use_container_width=True)
    st.dataframe(cat, use_container_width=True, hide_index=True)

st.divider()

# --- Monthly trend ---------------------------------------------------------
st.subheader("Monthly trend")
m = report.dropna(subset=["month_label"]).groupby("month_label")["amount"].sum().reset_index()
st.plotly_chart(px.line(m, x="month_label", y="amount", markers=True, title="Total spend by month"), use_container_width=True)

st.divider()

# --- Budget vs actual ------------------------------------------------------
st.subheader("Budget vs actual")
if result.budgets is not None and len(result.budgets)>0:
    b = result.budgets.copy()
    for col in ("year","month","budget"):
        if col in b: b[col] = pd.to_numeric(b[col], errors="coerce")
    actual = report.dropna(subset=["year","month"]).groupby(["department","year","month"])["amount"].sum().reset_index(name="actual")
    bm = b.merge(actual, on=["department","year","month"], how="left").fillna({"actual":0})
    bm["variance"] = bm["actual"] - bm["budget"]
    bm["status"] = bm["variance"].map(lambda v: "Over Budget" if v>0 else "Within Budget")
    st.plotly_chart(px.bar(bm, x="department", y=["budget","actual"], barmode="group", title="Budget vs actual by department"), use_container_width=True)
    st.dataframe(bm, use_container_width=True, hide_index=True)
    st.download_button("Download budget variance CSV", bm.to_csv(index=False).encode(),
                       file_name="budget_variance.csv", mime="text/csv")
else:
    st.info("Upload a budget file in the sidebar to see budget analysis.")

st.divider()

# --- Model performance + invalid -------------------------------------------
with st.expander("Model performance"):
    perf = pd.DataFrame({
        "Model": ["K-Means","Isolation Forest","LOF","Category IQR"],
        "Flagged": [s["kmeans_flagged"], s["iforest_flagged"], s["lof_flagged"], s["iqr_flagged"]],
    })
    perf["% of transactions"] = (perf["Flagged"]/s["total_transactions"]*100).round(2)
    st.dataframe(perf, use_container_width=True, hide_index=True)
    st.caption("No ground-truth labels are present. These are flag rates, not accuracy/precision.")

with st.expander("Invalid records"):
    if result.invalid is None or len(result.invalid)==0:
        st.success("No invalid records.")
    else:
        st.dataframe(result.invalid, use_container_width=True, hide_index=True)
        st.download_button("Download invalid records", result.invalid.to_csv(index=False).encode(),
                           file_name="invalid.csv", mime="text/csv")

# --- Full downloads --------------------------------------------------------
st.subheader("Download full reports")
e1, e2 = st.columns(2)
e1.download_button("Full report (CSV)", report.to_csv(index=False).encode(), file_name="audit_report.csv", mime="text/csv")
import io
xls_buf = io.BytesIO()
with pd.ExcelWriter(xls_buf, engine="openpyxl") as w:
    pd.DataFrame([s]).to_excel(w, sheet_name="Summary", index=False)
    report.to_excel(w, sheet_name="All", index=False)
    if "risk_level" in report:
        report[report["risk_level"].isin(["Critical","High"])].to_excel(w, sheet_name="High Risk", index=False)
e2.download_button("Full report (Excel)", xls_buf.getvalue(),
                   file_name="audit_report.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

st.caption("Corporate Expense Anomaly Auditor | K-Means + Isolation Forest + LOF + IQR + rules + risk score")
