from pathlib import Path
import sys

import pandas as pd
import plotly.express as px
import streamlit as st

# Make the existing src modules importable
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from cleaning import clean_expenses
from transformation import transform_expenses
from anomaly_detection import (
    detect_anomalies,
    detect_category_iqr,
    build_explanations,
)

st.set_page_config(
    page_title="Corporate Expense Anomaly Auditor",
    page_icon="🔎",
    layout="wide",
)

st.title("Corporate Expense Anomaly Auditor")
st.caption(
    "AI-powered expense monitoring, anomaly detection and budget analytics"
)

REQUIRED_COLUMNS = [
    "expense_id",
    "employee_id",
    "department",
    "category",
    "amount",
    "expense_date",
    "payment_method",
    "vendor",
]


@st.cache_data
def read_csv_file(file):
    return pd.read_csv(file)


def load_default_expenses():
    path = PROJECT_ROOT / "data" / "raw" / "expenses.csv"
    if not path.exists():
        raise FileNotFoundError("Default expenses.csv was not found.")
    return pd.read_csv(path)


def load_default_budgets():
    path = PROJECT_ROOT / "data" / "raw" / "budgets.csv"
    if not path.exists():
        return None
    return pd.read_csv(path)


def analyse_expenses(raw):
    missing = set(REQUIRED_COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(
            f"Missing required expense columns: {sorted(missing)}"
        )

    cleaned, invalid = clean_expenses(raw)

    if len(cleaned) < 10:
        raise ValueError(
            "At least 10 valid transactions are required for anomaly detection."
        )

    transformed, features, scaler = transform_expenses(cleaned)

    ml_results = detect_anomalies(features)
    iqr_results = detect_category_iqr(cleaned)

    report = pd.concat(
        [
            cleaned.reset_index(drop=True),
            ml_results.reset_index(drop=True),
            iqr_results.reset_index(drop=True),
        ],
        axis=1,
    )

    report = build_explanations(report)

    return report, cleaned, invalid


def money(value):
    return f"₹{value:,.2f}"


# Sidebar
st.sidebar.header("Data source")

uploaded_file = st.sidebar.file_uploader(
    "Upload expense CSV",
    type=["csv"],
    help="CSV must contain the eight required expense columns.",
)

if uploaded_file is not None:
    source_name = uploaded_file.name
else:
    source_name = "Built-in sample dataset"

st.sidebar.caption(f"Source: {source_name}")

run_analysis = st.sidebar.button(
    "Run expense audit",
    type="primary",
    use_container_width=True,
)

if "audit_report" not in st.session_state:
    st.session_state.audit_report = None
    st.session_state.cleaned_data = None
    st.session_state.invalid_data = None
    st.session_state.source_name = None

if run_analysis or st.session_state.audit_report is None:
    try:
        with st.spinner("Loading data and running anomaly detection..."):
            if uploaded_file is not None:
                raw_expenses = read_csv_file(uploaded_file)
            else:
                raw_expenses = load_default_expenses()

            report, cleaned, invalid = analyse_expenses(raw_expenses)

            st.session_state.audit_report = report
            st.session_state.cleaned_data = cleaned
            st.session_state.invalid_data = invalid
            st.session_state.source_name = source_name

    except Exception as error:
        st.error(f"Could not complete the audit: {error}")
        st.stop()

report = st.session_state.audit_report
cleaned = st.session_state.cleaned_data
invalid = st.session_state.invalid_data

if report is None or report.empty:
    st.warning("No expense records are available.")
    st.stop()

# Prepare analytics data
report["expense_date"] = pd.to_datetime(
    report["expense_date"], errors="coerce"
)
report["year"] = report["expense_date"].dt.year
report["month"] = report["expense_date"].dt.month
report["month_label"] = report["expense_date"].dt.strftime("%Y-%m")

flagged = report[report["models_flagged"] > 0].copy()
high_priority = report[report["review_priority"] == "High"]
medium_priority = report[report["review_priority"] == "Medium"]
low_priority = report[report["review_priority"] == "Low"]

st.caption(f"Dataset: {st.session_state.source_name}")

# KPI section
st.subheader("Audit overview")

c1, c2, c3, c4, c5 = st.columns(5)

c1.metric("Transactions", f"{len(report):,}")
c2.metric("Total spending", money(report["amount"].sum()))
c3.metric("Flagged transactions", f"{len(flagged):,}")
c4.metric("High priority", f"{len(high_priority):,}")
c5.metric("Invalid records", f"{len(invalid):,}")

st.divider()

# Detection summary
st.subheader("Anomaly detection results")

d1, d2, d3, d4 = st.columns(4)

d1.metric("K-Means", int(report["kmeans_anomaly"].sum()))
d2.metric("Isolation Forest", int(report["if_anomaly"].sum()))
d3.metric("LOF", int(report["lof_anomaly"].sum()))
d4.metric("Category-wise IQR", int(report["iqr_anomaly"].sum()))

priority_counts = (
    report["review_priority"]
    .value_counts()
    .reindex(
        ["High", "Medium", "Low", "Not Flagged"],
        fill_value=0,
    )
    .rename_axis("Priority")
    .reset_index(name="Transactions")
)

priority_chart = px.bar(
    priority_counts,
    x="Priority",
    y="Transactions",
    color="Priority",
    title="Investigation priority distribution",
    text="Transactions",
)
st.plotly_chart(priority_chart, use_container_width=True)

st.caption(
    "Flags indicate unusual patterns that need human investigation. "
    "They are not proof of fraud."
)

st.divider()

# Filters
st.subheader("Expense investigation")

f1, f2, f3 = st.columns(3)

departments = sorted(report["department"].dropna().unique())
categories = sorted(report["category"].dropna().unique())

selected_departments = f1.multiselect(
    "Department",
    departments,
    default=departments,
)

selected_categories = f2.multiselect(
    "Category",
    categories,
    default=categories,
)

selected_priorities = f3.multiselect(
    "Review priority",
    ["High", "Medium", "Low", "Not Flagged"],
    default=["High", "Medium", "Low"],
)

filtered = report[
    report["department"].isin(selected_departments)
    & report["category"].isin(selected_categories)
    & report["review_priority"].isin(selected_priorities)
]

display_columns = [
    "expense_id",
    "employee_id",
    "department",
    "category",
    "amount",
    "expense_date",
    "vendor",
    "detected_by",
    "models_flagged",
    "review_priority",
    "anomaly_explanation",
]

st.dataframe(
    filtered[display_columns].sort_values(
        ["models_flagged", "amount"],
        ascending=[False, False],
    ),
    use_container_width=True,
    hide_index=True,
)

st.download_button(
    "Download filtered audit report",
    data=filtered.to_csv(index=False).encode("utf-8"),
    file_name="expense_audit_report.csv",
    mime="text/csv",
)

st.divider()

# Department analytics
st.subheader("Department spending analysis")

department_summary = (
    report.groupby("department")
    .agg(
        transactions=("expense_id", "count"),
        total_spend=("amount", "sum"),
        average_expense=("amount", "mean"),
        flagged_transactions=("models_flagged", lambda x: (x > 0).sum()),
    )
    .reset_index()
)

left, right = st.columns(2)

with left:
    fig = px.bar(
        department_summary,
        x="department",
        y="total_spend",
        title="Total spending by department",
        labels={"total_spend": "Total spend (₹)"},
        text_auto=".2s",
    )
    st.plotly_chart(fig, use_container_width=True)

with right:
    fig = px.bar(
        department_summary,
        x="department",
        y="flagged_transactions",
        title="Flagged transactions by department",
        color="department",
    )
    st.plotly_chart(fig, use_container_width=True)

st.dataframe(
    department_summary.style.format({
        "total_spend": "₹{:,.2f}",
        "average_expense": "₹{:,.2f}",
    }),
    use_container_width=True,
    hide_index=True,
)

st.divider()

# Monthly analytics
st.subheader("Monthly spending trend")

monthly_summary = (
    report.dropna(subset=["expense_date"])
    .groupby("month_label")["amount"]
    .sum()
    .reset_index()
    .sort_values("month_label")
)

fig = px.line(
    monthly_summary,
    x="month_label",
    y="amount",
    markers=True,
    title="Monthly expense trend",
    labels={
        "month_label": "Month",
        "amount": "Total spending (₹)",
    },
)
st.plotly_chart(fig, use_container_width=True)

st.divider()

# Budget analytics
st.subheader("Budget versus actual spending")

try:
    budgets = load_default_budgets()

    if budgets is not None:
        budgets["year"] = pd.to_numeric(
            budgets["year"], errors="coerce"
        )
        budgets["month"] = pd.to_numeric(
            budgets["month"], errors="coerce"
        )
        budgets["budget"] = pd.to_numeric(
            budgets["budget"], errors="coerce"
        )

        actuals = (
            report.dropna(subset=["year", "month"])
            .groupby(["department", "year", "month"])["amount"]
            .sum()
            .reset_index(name="actual_spend")
        )

        budget_report = budgets.merge(
            actuals,
            on=["department", "year", "month"],
            how="left",
        )

        budget_report["actual_spend"] = (
            budget_report["actual_spend"].fillna(0)
        )
        budget_report["variance"] = (
            budget_report["actual_spend"] - budget_report["budget"]
        )
        budget_report["variance_percent"] = (
            budget_report["variance"]
            / budget_report["budget"].replace(0, pd.NA)
            * 100
        )
        budget_report["budget_status"] = budget_report["variance"].map(
            lambda value: "Over Budget" if value > 0 else "Within Budget"
        )

        over_budget = budget_report[
            budget_report["budget_status"] == "Over Budget"
        ]

        b1, b2, b3 = st.columns(3)
        b1.metric("Budget records", len(budget_report))
        b2.metric("Over-budget records", len(over_budget))
        b3.metric(
            "Total budget",
            money(budget_report["budget"].sum()),
        )

        fig = px.bar(
            budget_report,
            x="department",
            y=["budget", "actual_spend"],
            barmode="group",
            title="Budget versus actual by department and month",
            labels={"value": "Amount (₹)", "variable": "Type"},
        )
        st.plotly_chart(fig, use_container_width=True)

        st.dataframe(
            budget_report.style.format({
                "budget": "₹{:,.2f}",
                "actual_spend": "₹{:,.2f}",
                "variance": "₹{:,.2f}",
                "variance_percent": "{:.2f}%",
            }),
            use_container_width=True,
            hide_index=True,
        )

        st.download_button(
            "Download budget variance report",
            data=budget_report.to_csv(index=False).encode("utf-8"),
            file_name="budget_variance_report.csv",
            mime="text/csv",
        )
    else:
        st.info("No budget file found in data/raw/budgets.csv.")

except Exception as error:
    st.warning(f"Budget analysis could not be displayed: {error}")

st.divider()

# Invalid records
with st.expander("View invalid transactions"):
    if invalid.empty:
        st.success("No invalid transactions found.")
    else:
        st.dataframe(invalid, use_container_width=True, hide_index=True)
        st.download_button(
            "Download invalid transactions",
            data=invalid.to_csv(index=False).encode("utf-8"),
            file_name="invalid_expenses.csv",
            mime="text/csv",
        )

st.caption(
    "Corporate Expense Anomaly Auditor | "
    "K-Means + Isolation Forest + LOF + Category-wise IQR"
)
