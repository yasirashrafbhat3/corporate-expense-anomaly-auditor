import sys
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px

# --------------------------------------------------
# PROJECT CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_PATH = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_PATH))

from cleaning import clean_expenses
from transformation import transform_expenses
from anomaly_detection import (
    detect_anomalies,
    detect_category_iqr,
    build_explanations,
)
from analytics import calculate_category_profiles


DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "raw" / "expenses.csv"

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


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="Corporate Expense Auditor",
    page_icon="📊",
    layout="wide",
)

st.title("Corporate Expense Anomaly Auditor")
st.caption(
    "AI-powered expense monitoring, anomaly detection "
    "and corporate spending analytics."
)


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def validate_uploaded_data(df):
    missing = [
        column for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            "Missing required columns: " + ", ".join(missing)
        )

    if df.empty:
        raise ValueError("The uploaded dataset is empty.")

    return df.copy()


def run_audit(raw_data):
    """Run the complete expense auditing pipeline."""

    cleaned, invalid = clean_expenses(raw_data)

    if len(cleaned) < 10:
        raise ValueError(
            "At least 10 valid transactions are required "
            "for anomaly detection."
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


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------

st.sidebar.header("Data Source")

uploaded_file = st.sidebar.file_uploader(
    "Upload company expense CSV",
    type=["csv"],
    help="Upload a CSV containing the required expense columns.",
)

st.sidebar.caption(
    "Excel uploads and live company-system connections "
    "will be added in a later version."
)

st.sidebar.divider()

st.sidebar.info(
    "Detection methods:\n\n"
    "1. K-Means\n"
    "2. Isolation Forest\n"
    "3. Local Outlier Factor\n"
    "4. Category-wise IQR"
)


# --------------------------------------------------
# LOAD DATA
# --------------------------------------------------

raw_data = None

try:
    if uploaded_file is not None:
        raw_data = pd.read_csv(uploaded_file)
        st.sidebar.success("Uploaded CSV selected.")

    elif DEFAULT_DATA_PATH.exists():
        raw_data = pd.read_csv(DEFAULT_DATA_PATH)
        st.sidebar.success("Sample dataset loaded.")

    else:
        st.error("Default expense dataset was not found.")

except Exception as error:
    st.error(f"Unable to load dataset: {error}")


# --------------------------------------------------
# DATASET PREVIEW
# --------------------------------------------------

if raw_data is not None:

    st.subheader("Expense Dataset")

    st.write(
        f"Dataset contains **{len(raw_data):,} transactions** "
        f"and **{len(raw_data.columns)} columns**."
    )

    with st.expander("Preview uploaded or sample data"):
        st.dataframe(
            raw_data.head(20),
            use_container_width=True,
        )

    st.divider()

    # --------------------------------------------------
    # RUN AUDIT
    # --------------------------------------------------

    if st.button(
        "Run Expense Audit",
        type="primary",
        use_container_width=True,
    ):

        try:
            validated_data = validate_uploaded_data(raw_data)

            with st.spinner(
                "Running data cleaning and anomaly detection..."
            ):

                report, cleaned, invalid = run_audit(
                    validated_data
                )

                st.session_state["audit_report"] = report
                st.session_state["cleaned_data"] = cleaned
                st.session_state["invalid_data"] = invalid

                st.session_state["audit_source"] = (
                    uploaded_file.name
                    if uploaded_file is not None
                    else "Default sample dataset"
                )

            st.success("Expense audit completed successfully!")

        except Exception as error:
            st.error(f"Audit failed: {error}")


# --------------------------------------------------
# DISPLAY AUDIT RESULTS
# --------------------------------------------------

if "audit_report" in st.session_state:

    report = st.session_state["audit_report"]
    cleaned = st.session_state["cleaned_data"]
    invalid = st.session_state["invalid_data"]

    st.divider()

    st.subheader("Audit Overview")

    st.caption(
        f"Analysis source: {st.session_state['audit_source']}"
    )

    total_transactions = len(report)
    total_spend = report["amount"].sum()

    flagged = report[
        report["models_flagged"] > 0
    ]

    high_priority = report[
        report["review_priority"] == "High"
    ]

    possible_duplicates = (
        int(cleaned["possible_duplicate"].sum())
        if "possible_duplicate" in cleaned.columns
        else 0
    )

    # --------------------------------------------------
    # KPI CARDS
    # --------------------------------------------------

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Valid Transactions",
        f"{total_transactions:,}",
    )

    col2.metric(
        "Total Spending",
        money(total_spend),
    )

    col3.metric(
        "Flagged Transactions",
        f"{len(flagged):,}",
    )

    col4.metric(
        "High Priority",
        f"{len(high_priority):,}",
    )

    col5, col6, col7 = st.columns(3)

    col5.metric(
        "Invalid Records",
        f"{len(invalid):,}",
    )

    col6.metric(
        "Possible Duplicate Records",
        f"{possible_duplicates:,}",
    )

    col7.metric(
        "Departments",
        f"{report['department'].nunique():,}",
    )

    st.divider()

    # --------------------------------------------------
    # ANOMALY DETECTION SUMMARY
    # --------------------------------------------------

    st.subheader("Anomaly Detection Results")

    detection_columns = {
        "K-Means": "kmeans_anomaly",
        "Isolation Forest": "if_anomaly",
        "LOF": "lof_anomaly",
        "Category-wise IQR": "iqr_anomaly",
    }

    detection_summary = pd.DataFrame(
        [
            {
                "Algorithm": name,
                "Flagged Transactions": int(
                    report[column].sum()
                ),
            }
            for name, column in detection_columns.items()
        ]
    )

    chart = px.bar(
        detection_summary,
        x="Algorithm",
        y="Flagged Transactions",
        title="Transactions Flagged by Each Detection Method",
        text="Flagged Transactions",
    )

    st.plotly_chart(
        chart,
        use_container_width=True,
    )

    st.dataframe(
        detection_summary,
        use_container_width=True,
        hide_index=True,
    )

    # --------------------------------------------------
    # REVIEW PRIORITY
    # --------------------------------------------------

    st.subheader("Investigation Priority")

    priority_order = [
        "High",
        "Medium",
        "Low",
        "Not Flagged",
    ]

    priority_counts = (
        report["review_priority"]
        .value_counts()
        .reindex(priority_order, fill_value=0)
        .reset_index()
    )

    priority_counts.columns = [
        "Priority",
        "Transactions",
    ]

    priority_chart = px.pie(
        priority_counts,
        names="Priority",
        values="Transactions",
        title="Transaction Review Priority Distribution",
        hole=0.45,
    )

    st.plotly_chart(
        priority_chart,
        use_container_width=True,
    )

    st.divider()

    # --------------------------------------------------
    # FILTERED INVESTIGATION TABLE
    # --------------------------------------------------

    st.subheader("Transaction Investigation")

    filter_col1, filter_col2, filter_col3 = st.columns(3)

    departments = sorted(
        report["department"].dropna().unique().tolist()
    )

    categories = sorted(
        report["category"].dropna().unique().tolist()
    )

    priorities = [
        "High",
        "Medium",
        "Low",
        "Not Flagged",
    ]

    with filter_col1:
        selected_departments = st.multiselect(
            "Department",
            departments,
            default=departments,
        )

    with filter_col2:
        selected_categories = st.multiselect(
            "Category",
            categories,
            default=categories,
        )

    with filter_col3:
        selected_priorities = st.multiselect(
            "Review Priority",
            priorities,
            default=["High", "Medium", "Low"],
        )

    filtered = report[
        report["department"].isin(selected_departments)
        & report["category"].isin(selected_categories)
        & report["review_priority"].isin(selected_priorities)
    ].copy()

    filtered = filtered.sort_values(
        ["models_flagged", "amount"],
        ascending=[False, False],
    )

    display_columns = [
        "expense_id",
        "employee_id",
        "department",
        "category",
        "amount",
        "detected_by",
        "models_flagged",
        "review_priority",
        "audit_status",
        "anomaly_explanation",
    ]

    st.write(
        f"Showing **{len(filtered):,} transactions**."
    )

    st.dataframe(
        filtered[display_columns],
        use_container_width=True,
        hide_index=True,
    )

    # --------------------------------------------------
    # DEPARTMENT ANALYTICS
    # --------------------------------------------------

    st.divider()

    st.subheader("Department Spending Analytics")

    department_profiles = (
        cleaned.groupby("department")["amount"]
        .agg(
            transaction_count="count",
            total_spend="sum",
            average_amount="mean",
        )
        .reset_index()
        .sort_values("total_spend", ascending=False)
    )

    department_profiles["total_spend"] = (
        department_profiles["total_spend"].round(2)
    )

    department_profiles["average_amount"] = (
        department_profiles["average_amount"].round(2)
    )

    department_chart = px.bar(
        department_profiles,
        x="department",
        y="total_spend",
        title="Total Spending by Department",
        text_auto=".2s",
    )

    st.plotly_chart(
        department_chart,
        use_container_width=True,
    )

    st.dataframe(
        department_profiles,
        use_container_width=True,
        hide_index=True,
    )

    # --------------------------------------------------
    # CATEGORY ANALYTICS
    # --------------------------------------------------

    st.subheader("Category Spending Profiles")

    category_profiles = calculate_category_profiles(cleaned)

    category_chart = px.bar(
        category_profiles,
        x="category",
        y="average_amount",
        title="Average Expense by Category",
        text_auto=".2s",
    )

    st.plotly_chart(
        category_chart,
        use_container_width=True,
    )

    st.dataframe(
        category_profiles,
        use_container_width=True,
        hide_index=True,
    )

    # --------------------------------------------------
    # MONTHLY SPENDING
    # --------------------------------------------------

    st.subheader("Monthly Spending Trends")

    monthly_data = cleaned.copy()

    monthly_data["expense_date"] = pd.to_datetime(
        monthly_data["expense_date"],
        errors="coerce",
    )

    monthly_data["month"] = (
        monthly_data["expense_date"].dt.to_period("M").astype(str)
    )

    monthly_spending = (
        monthly_data.groupby("month")["amount"]
        .sum()
        .reset_index()
    )

    monthly_chart = px.line(
        monthly_spending,
        x="month",
        y="amount",
        markers=True,
        title="Monthly Corporate Spending",
    )

    st.plotly_chart(
        monthly_chart,
        use_container_width=True,
    )

    # --------------------------------------------------
    # INVALID RECORDS
    # --------------------------------------------------

    if not invalid.empty:

        with st.expander("View Invalid Transactions"):
            st.dataframe(
                invalid,
                use_container_width=True,
            )

    # --------------------------------------------------
    # DOWNLOAD REPORTS
    # --------------------------------------------------

    st.divider()

    st.subheader("Export Audit Reports")

    download_col1, download_col2 = st.columns(2)

    with download_col1:
        st.download_button(
            "Download Complete Audit Report",
            data=report.to_csv(index=False).encode("utf-8"),
            file_name="expense_audit_report.csv",
            mime="text/csv",
            use_container_width=True,
        )

    with download_col2:
        st.download_button(
            "Download Invalid Records",
            data=invalid.to_csv(index=False).encode("utf-8"),
            file_name="invalid_expenses.csv",
            mime="text/csv",
            use_container_width=True,
        )

    st.caption(
        "Important: Anomaly flags indicate unusual transactions "
        "that may require investigation. They do not prove fraud."
    )

else:

    st.info(
        "Load the sample dataset or upload a company CSV, "
        "then click **Run Expense Audit** to begin."
    )

    st.markdown(
        """
        ### What this dashboard does

        - Cleans and validates expense transactions.
        - Detects unusual patterns using three ML algorithms.
        - Applies category-wise statistical outlier detection.
        - Assigns investigation priorities.
        - Analyses department, category and monthly spending.
        - Exports the audit results.
        """
    )
