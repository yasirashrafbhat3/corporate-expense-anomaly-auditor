"""Corporate Expense Anomaly Auditor — Streamlit dashboard.

Uses src.engine.run_audit() — same engine as the CLI.
Premium corporate styling via custom CSS injected through st.markdown.
"""
from pathlib import Path
import sys

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.engine import run_audit

st.set_page_config(
    page_title="Corporate Expense Anomaly Auditor",
    page_icon="◆",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---- Premium corporate CSS ----
st.markdown("""
<style>
    :root {
        --navy-950: #0B1220;
        --navy-900: #0F172A;
        --teal: #14B8A6;
        --cyan: #22D3EE;
        --slate-500: #64748B;
        --slate-200: #E2E8F0;
    }
    .main .block-container { padding-top: 2rem; max-width: 1400px; }
    h1 { color: var(--navy-900); font-weight: 800; letter-spacing: -0.02em; }
    h2 { color: var(--navy-900); font-weight: 700; border-bottom: 2px solid var(--teal); padding-bottom: 0.3rem; }
    h3 { color: var(--navy-900); font-weight: 600; }
    .stMetric {
        background: white;
        border: 1px solid var(--slate-200);
        border-radius: 12px;
        padding: 16px 20px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.06);
    }
    .stMetric label { color: var(--slate-500) !important; font-weight: 600 !important; text-transform: uppercase; font-size: 11px !important; letter-spacing: 0.06em; }
    .stMetric [data-testid="stMetricValue"] { color: var(--navy-900); font-weight: 700; }
    .brand-header {
        background: linear-gradient(135deg, var(--navy-950) 0%, #1E293B 100%);
        color: white;
        padding: 24px 32px;
        border-radius: 14px;
        margin-bottom: 24px;
        border-left: 4px solid var(--teal);
    }
    .brand-header h1 { color: white; margin: 0; font-size: 26px; }
    .brand-header p { color: var(--cyan); margin: 4px 0 0 0; font-size: 13px; letter-spacing: 0.04em; text-transform: uppercase; }
    section[data-testid="stSidebar"] {
        background-color: var(--navy-950);
    }
    section[data-testid="stSidebar"] * { color: white !important; }
    section[data-testid="stSidebar"] .stSelectbox label,
    section[data-testid="stSidebar"] .stFileUploader label { color: #94A3B8 !important; font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; }
    .risk-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 999px;
        font-weight: 600;
        font-size: 12px;
    }
    .risk-critical { background: #FEE2E2; color: #991B1B; }
    .risk-high { background: #FFEDD5; color: #9A3412; }
    .risk-medium { background: #FEF3C7; color: #92400E; }
    .risk-low { background: #DCFCE7; color: #166534; }
</style>
""", unsafe_allow_html=True)

# ---- Header ----
st.markdown("""
<div class="brand-header">
    <h1>Corporate Expense Anomaly Auditor</h1>
    <p>Intelligent Expense Monitoring · Transparent Financial Control</p>
</div>
""", unsafe_allow_html=True)

# ---- Sidebar ----
st.sidebar.markdown("### Data Source")
exp_file = st.sidebar.file_uploader("Upload expense file (CSV or Excel)", type=["csv","xlsx","xls"])
bud_file = st.sidebar.file_uploader("Upload budget file (optional)", type=["csv","xlsx","xls"])
run_btn = st.sidebar.button("Run Expense Audit", type="primary", use_container_width=True)

if "result" not in st.session_state:
    st.session_state.result = None

if run_btn or (st.session_state.result is None and exp_file is not None):
    try:
        with st.spinner("Running audit pipeline..."):
            if exp_file is not None:
                import io
                raw = pd.read_csv(io.BytesIO(exp_file.getvalue())) if exp_file.name.endswith(".csv") else pd.read_excel(io.BytesIO(exp_file.getvalue()))
            else:
                raw = pd.read_csv(PROJECT_ROOT / "data" / "raw" / "expenses.csv")
            budgets = None
            if bud_file is not None:
                import io
                budgets = pd.read_csv(io.BytesIO(bud_file.getvalue())) if bud_file.name.endswith(".csv") else pd.read_excel(io.BytesIO(bud_file.getvalue()))
            elif (PROJECT_ROOT / "data" / "raw" / "budgets.csv").exists():
                budgets = pd.read_csv(PROJECT_ROOT / "data" / "raw" / "budgets.csv")
            st.session_state.result = run_audit(raw, budgets, verbose=False)
    except Exception as e:
        st.error(f"Audit failed: {e}")
        st.stop()

result = st.session_state.result
if result is None:
    st.info("Upload an expense file in the sidebar, or click 'Run Expense Audit' to use the sample dataset.")
    st.stop()

report = result.report.copy()
report["expense_date"] = pd.to_datetime(report["expense_date"], errors="coerce")
s = result.summary

# ---- KPI row ----
st.markdown("## Executive Overview")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total Transactions", f"{s['total_transactions']:,}")
c2.metric("Total Expenses", f"₹{s['total_expenses']:,.0f}")
c3.metric("Suspicious", f"{s['flagged_transactions']:,}")
c4.metric("High/Critical Risk", f"{s.get('high_risk', 0):,}")
c5.metric("Potential Exposure", f"₹{s['flagged_amount']:,.0f}")

st.markdown("---")

# ---- Detection summary ----
st.markdown("## Detection Summary")
d1, d2, d3, d4 = st.columns(4)
d1.metric("K-Means", s["kmeans_flagged"])
d2.metric("Isolation Forest", s["iforest_flagged"])
d3.metric("LOF", s["lof_flagged"])
d4.metric("Category IQR", s["iqr_flagged"])

# ---- Risk distribution chart ----
col1, col2 = st.columns(2)
with col1:
    if "risk_level" in report.columns:
        rc = report["risk_level"].value_counts().reindex(["Critical","High","Medium","Low"], fill_value=0).reset_index()
        rc.columns = ["Risk Level", "Count"]
        colors = {"Critical":"#DC2626","High":"#F97316","Medium":"#F59E0B","Low":"#22C55E"}
        fig = px.bar(rc, x="Risk Level", y="Count", color="Risk Level",
                     color_discrete_map=colors, title="Risk Distribution")
        fig.update_layout(showlegend=False, height=340)
        st.plotly_chart(fig, use_container_width=True)

with col2:
    monthly = report.dropna(subset=["expense_date"]).copy()
    if not monthly.empty:
        monthly["month"] = monthly["expense_date"].dt.strftime("%Y-%m")
        m = monthly.groupby("month")["amount"].sum().reset_index()
        fig = px.line(m, x="month", y="amount", markers=True, title="Monthly Expense Trend")
        fig.update_layout(height=340, yaxis_title="Total (₹)")
        st.plotly_chart(fig, use_container_width=True)

st.markdown("---")

# ---- Investigation table ----
st.markdown("## Transaction Investigation")
f1, f2 = st.columns(2)
depts = sorted(report["department"].dropna().unique()) if "department" in report else []
sel_d = f1.multiselect("Department", depts, default=depts)
risks = sorted(report["risk_level"].dropna().unique()) if "risk_level" in report else []
sel_r = f2.multiselect("Risk Level", risks, default=risks)
mask = pd.Series(True, index=report.index)
if "department" in report and sel_d: mask &= report["department"].isin(sel_d)
if "risk_level" in report and sel_r: mask &= report["risk_level"].isin(sel_r)
filtered = report[mask]

show_cols = [c for c in ["expense_id","employee_id","department","category","amount","expense_date",
                         "vendor","risk_score","risk_level","models_flagged","detected_by","anomaly_explanation"]
             if c in filtered.columns]
st.dataframe(filtered[show_cols].sort_values("risk_score", ascending=False) if "risk_score" in filtered else filtered[show_cols],
             use_container_width=True, hide_index=True, height=400)

st.download_button("Download Filtered CSV", filtered.to_csv(index=False).encode(),
                   file_name="filtered_audit.csv", mime="text/csv")

st.markdown("---")

# ---- High-risk table ----
st.markdown("## High-Risk Transactions")
if "risk_level" in report:
    high = report[report["risk_level"].isin(["Critical","High"])].copy()
    if not high.empty:
        high_cols = [c for c in ["expense_id","employee_id","department","category","amount",
                                 "risk_score","risk_level","detected_by","anomaly_explanation"] if c in high.columns]
        st.dataframe(high[high_cols].sort_values("risk_score", ascending=False).head(20),
                     use_container_width=True, hide_index=True)
    else:
        st.info("No high-risk transactions found.")

st.markdown("---")

# ---- Duplicates ----
st.markdown("## Duplicate Payment Alerts")
if "fuzzy_duplicate" in report:
    dup = report[report["fuzzy_duplicate"] == True]
    if not dup.empty:
        st.dataframe(dup[[c for c in ["expense_id","employee_id","vendor","amount","expense_date","duplicate_group"] if c in dup.columns]],
                     use_container_width=True, hide_index=True)
    else:
        st.info("No fuzzy duplicates detected.")

st.markdown("---")

# ---- Full downloads ----
st.markdown("## Reports & Export")
dl1, dl2 = st.columns(2)
dl1.download_button("Download Full Report (CSV)", report.to_csv(index=False).encode(),
                    file_name="audit_report.csv", mime="text/csv")
import io
xls_buf = io.BytesIO()
with pd.ExcelWriter(xls_buf, engine="openpyxl") as w:
    pd.DataFrame([s]).to_excel(w, sheet_name="Summary", index=False)
    report.to_excel(w, sheet_name="All Transactions", index=False)
    if "risk_level" in report:
        report[report["risk_level"].isin(["Critical","High"])].to_excel(w, sheet_name="High Risk", index=False)
dl2.download_button("Download Full Report (Excel)", xls_buf.getvalue(),
                    file_name="audit_report.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

st.caption("Corporate Expense Anomaly Auditor · Powered by K-Means, Isolation Forest, LOF, Category IQR, and policy rules")
