
import pandas as pd

from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor


def validate_expenses(expenses):
    """Validate the transaction data."""

    required_columns = {"category", "amount"}
    missing = required_columns - set(expenses.columns)

    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )

    if expenses.empty:
        raise ValueError("Expense dataset is empty.")

    if expenses[["category", "amount"]].isnull().any().any():
        raise ValueError("Category or amount contains missing values.")

    if not pd.api.types.is_numeric_dtype(expenses["amount"]):
        raise ValueError("Expense amounts must be numeric.")

    if (expenses["amount"] <= 0).any():
        raise ValueError("Expense amounts must be positive.")


def detect_category_iqr(expenses):
    """
    Detect statistical outliers within each expense category.

    Uses:
        Lower boundary = Q1 - 1.5 * IQR
        Upper boundary = Q3 + 1.5 * IQR

    Note: This version calculates boundaries from the supplied batch.
    Production deployment should use a historical reference baseline.
    """

    validate_expenses(expenses)

    if len(expenses) < 10:
        raise ValueError(
            "At least 10 records are required for IQR detection."
        )

    results = pd.DataFrame(index=expenses.index)

    groups = expenses.groupby("category")["amount"]

    q1 = groups.transform(lambda values: values.quantile(0.25))
    q3 = groups.transform(lambda values: values.quantile(0.75))

    iqr = q3 - q1

    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr

    results["iqr_q1"] = q1
    results["iqr_q3"] = q3
    results["iqr_lower"] = lower
    results["iqr_upper"] = upper

    # Amount exceeding the relevant IQR boundary
    results["iqr_score"] = (
        (expenses["amount"] - upper).clip(lower=0)
        + (lower - expenses["amount"]).clip(lower=0)
    )

    results["iqr_anomaly"] = (
        (expenses["amount"] < lower)
        | (expenses["amount"] > upper)
    )

    return results


def detect_anomalies(features, random_state=42):
    """
    Run three unsupervised machine learning algorithms.

    Returns predictions, anomaly scores and cluster information.
    """

    if len(features) < 10:
        raise ValueError("At least 10 records are required.")

    if features.isnull().any().any():
        raise ValueError("Feature matrix contains missing values.")

    if not features.select_dtypes(include="number").shape[1]:
        raise ValueError("Feature matrix must contain numeric columns.")

    if not (features.dtypes.apply(lambda dtype: pd.api.types.is_numeric_dtype(dtype))).all():
        raise ValueError("All feature columns must be numeric.")

    results = pd.DataFrame(index=features.index)

    # 1. K-Means
    kmeans = KMeans(
        n_clusters=3,
        random_state=random_state,
        n_init=10,
    )

    cluster_labels = kmeans.fit_predict(features)
    distances = kmeans.transform(features).min(axis=1)

    threshold = distances.mean() + 2 * distances.std()

    results["kmeans_cluster"] = cluster_labels
    results["kmeans_score"] = distances
    results["kmeans_threshold"] = threshold
    results["kmeans_anomaly"] = distances > threshold

    # 2. Isolation Forest
    isolation_forest = IsolationForest(
        contamination=0.02,
        random_state=random_state,
    )

    isolation_predictions = isolation_forest.fit_predict(features)

    results["if_score"] = -isolation_forest.score_samples(features)
    results["if_anomaly"] = isolation_predictions == -1

    # 3. Local Outlier Factor
    lof = LocalOutlierFactor(
        n_neighbors=min(20, len(features) - 1),
        contamination=0.02,
    )

    lof_predictions = lof.fit_predict(features)

    results["lof_score"] = -lof.negative_outlier_factor_
    results["lof_anomaly"] = lof_predictions == -1

    print("ML anomaly detection completed.")
    print("Records analysed:", len(features))

    for column in [
        "kmeans_anomaly",
        "if_anomaly",
        "lof_anomaly",
    ]:
        print(f"{column}: {results[column].sum()} flagged")

    return results


def build_explanations(report):
    """
    Generate human-readable explanations for flagged transactions.

    These explanations describe detection signals.
    They do not establish fraud.
    """

    report = report.copy()

    detection_columns = [
        "kmeans_anomaly",
        "if_anomaly",
        "lof_anomaly",
        "iqr_anomaly",
    ]

    report["models_flagged"] = (
        report[detection_columns]
        .astype(int)
        .sum(axis=1)
    )

    report["detected_by"] = report.apply(
        lambda row: ", ".join(
            name
            for name, column in [
                ("K-Means", "kmeans_anomaly"),
                ("Isolation Forest", "if_anomaly"),
                ("LOF", "lof_anomaly"),
                ("Category-wise IQR", "iqr_anomaly"),
            ]
            if row[column]
        ) or "None",
        axis=1,
    )

    explanations = []

    for _, row in report.iterrows():

        reasons = []

        if row["kmeans_anomaly"]:
            reasons.append(
                "Transaction is unusually distant from its assigned "
                "K-Means cluster centre."
            )

        if row["if_anomaly"]:
            reasons.append(
                "Isolation Forest identified an unusual feature pattern."
            )

        if row["lof_anomaly"]:
            reasons.append(
                "LOF identified this transaction as locally unusual "
                "compared with neighbouring transactions."
            )

        if row["iqr_anomaly"]:

            amount = row["amount"]
            lower = row["iqr_lower"]
            upper = row["iqr_upper"]

            if amount > upper:
                reasons.append(
                    f"Amount ₹{amount:,.2f} exceeds the "
                    f"{row['category']} category upper boundary "
                    f"of ₹{upper:,.2f}."
                )

            elif amount < lower:
                reasons.append(
                    f"Amount ₹{amount:,.2f} is below the "
                    f"{row['category']} category lower boundary "
                    f"of ₹{lower:,.2f}."
                )

        explanations.append(
            " ".join(reasons) if reasons
            else "No anomaly detected by the configured methods."
        )

    report["anomaly_explanation"] = explanations

    report["review_priority"] = report["models_flagged"].map(
        lambda count:
            "High" if count >= 3
            else "Medium" if count == 2
            else "Low" if count == 1
            else "Not Flagged"
    )

    report["audit_status"] = report["models_flagged"].map(
        lambda count:
            "Requires Investigation" if count > 0
            else "No Automated Alert"
    )

    return report


if __name__ == "__main__":

    from ingestion import load_expenses
    from cleaning import clean_expenses
    from transformation import transform_expenses

    # Step 1: Load expenses
    expenses = load_expenses()

    # Step 2: Clean expenses
    cleaned, invalid = clean_expenses(expenses)

    # Step 3: Create ML features
    transformed, features, scaler = transform_expenses(cleaned)

    # Step 4: Run three ML algorithms
    ml_results = detect_anomalies(features)

    # Step 5: Run category-wise IQR
    iqr_results = detect_category_iqr(cleaned)

    # Step 6: Combine transaction data and detection results
    report = pd.concat(
        [
            cleaned.reset_index(drop=True),
            ml_results.reset_index(drop=True),
            iqr_results.reset_index(drop=True),
        ],
        axis=1,
    )

    # Step 7: Generate explanations and review priorities
    report = build_explanations(report)

    # Step 8: Save complete anomaly report
    output_path = "data/processed/anomaly_results.csv"

    report.to_csv(output_path, index=False)

    # Step 9: Display summary
    print("\nDETECTION SUMMARY")
    print("=" * 55)

    detection_columns = [
        "kmeans_anomaly",
        "if_anomaly",
        "lof_anomaly",
        "iqr_anomaly",
    ]

    for column in detection_columns:
        print(f"{column}: {report[column].sum()} flagged")

    print("\nREVIEW PRIORITY SUMMARY")
    print(
        report["review_priority"]
        .value_counts()
        .to_string()
    )

    print("\nTOP FLAGGED TRANSACTIONS")

    flagged = report[
        report["models_flagged"] > 0
    ].sort_values(
        ["models_flagged", "amount"],
        ascending=[False, False],
    )

    display_columns = [
        "expense_id",
        "department",
        "category",
        "amount",
        "detected_by",
        "models_flagged",
        "review_priority",
        "anomaly_explanation",
    ]

    print(
        flagged[display_columns]
        .head(15)
        .to_string(index=False)
    )

    print(f"\nComplete anomaly report saved to: {output_path}")
