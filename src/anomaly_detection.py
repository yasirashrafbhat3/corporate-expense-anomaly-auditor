
from dataclasses import dataclass

import numpy as np
import pandas as pd

from sklearn.cluster import KMeans, MiniBatchKMeans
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


def detect_anomalies(features, random_state=42, verbose=True, return_models=False):
    """
    Run three unsupervised machine learning algorithms.

    Returns predictions, anomaly scores and cluster information.
    Evaluation labels are not an input to this function.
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

    if verbose:
        print("ML anomaly detection completed.")
        print("Records analysed:", len(features))

        for column in [
            "kmeans_anomaly",
            "if_anomaly",
            "lof_anomaly",
        ]:
            print(f"{column}: {results[column].sum()} flagged")

    if return_models:
        return results, {
            "kmeans": kmeans,
            "iforest": isolation_forest,
            "lof": lof,
            "kmeans_threshold": float(threshold),
            "kmeans_variant": "KMeans",
            "lof_mode": "outlier",
        }

    return results


@dataclass
class DetectionConfig:
    """Operational scoring settings. These do not affect the evaluation script."""

    n_clusters: int = 3
    contamination: float = 0.02
    random_state: int = 42
    kmeans_full_max: int = 10_000
    lof_max_reference: int = 20_000
    n_neighbors: int = 20


def fit_detection_models(features, config, total_rows):
    """
    Fit K-Means, Isolation Forest, and novelty LOF on a reference matrix.

    MiniBatchKMeans is used when the stored population is larger than
    kmeans_full_max. It is a scalable implementation of K-Means, not a
    different detection method. LOF is fitted in novelty mode on at most
    lof_max_reference rows. That score is an approximation of full-dataset
    LOF and is not claimed to be identical to it.
    """
    if config.contamination <= 0 or config.contamination > 0.5:
        raise ValueError("Contamination must be between 0 and 0.5.")

    n_reference = len(features)
    if n_reference < 10:
        raise ValueError("At least 10 reference rows are required.")

    clusters = min(config.n_clusters, n_reference)
    notes = []

    if total_rows <= config.kmeans_full_max and n_reference <= config.kmeans_full_max:
        kmeans = KMeans(
            n_clusters=clusters,
            random_state=config.random_state,
            n_init=10,
        )
        variant = "KMeans"
        notes.append(
            "Exact scikit-learn KMeans was fitted on the reference matrix."
        )
    else:
        kmeans = MiniBatchKMeans(
            n_clusters=clusters,
            random_state=config.random_state,
            batch_size=min(2048, n_reference),
            n_init=10,
        )
        variant = "MiniBatchKMeans"
        notes.append(
            "MiniBatchKMeans is the scalable K-Means implementation used "
            f"for populations above {config.kmeans_full_max:,} transactions. "
            f"It was fitted on {n_reference:,} reference rows drawn from "
            f"{total_rows:,} stored transactions. Distance scores are then "
            "applied to every stored transaction."
        )

    kmeans.fit(features)
    train_distances = kmeans.transform(features).min(axis=1)
    threshold = float(train_distances.mean() + 2 * train_distances.std(ddof=0))
    if not np.isfinite(threshold):
        threshold = float(train_distances.max())

    isolation_forest = IsolationForest(
        contamination=config.contamination,
        random_state=config.random_state,
        n_jobs=1,
    )
    isolation_forest.fit(features)
    if n_reference < total_rows:
        notes.append(
            "Isolation Forest was fitted on the reference sample and then "
            "used to score every stored transaction."
        )
    else:
        notes.append(
            "Isolation Forest was fitted on the full reference population."
        )

    lof_rows = min(config.lof_max_reference, n_reference)
    lof_matrix = features.iloc[:lof_rows]
    neighbors = min(config.n_neighbors, lof_rows - 1)
    lof = LocalOutlierFactor(
        n_neighbors=neighbors,
        contamination=config.contamination,
        novelty=True,
    )
    lof.fit(lof_matrix)
    notes.append(
        "Local Outlier Factor uses novelty scoring against "
        f"{lof_rows:,} reference rows. This is not exact full-dataset LOF."
    )

    return {
        "kmeans": kmeans,
        "iforest": isolation_forest,
        "lof": lof,
        "kmeans_threshold": threshold,
        "kmeans_variant": variant,
        "lof_mode": "novelty",
        "lof_reference_size": lof_rows,
        "n_reference": n_reference,
        "n_clusters": clusters,
        "notes": " ".join(notes),
    }


def score_features(features, bundle):
    """Score an already scaled feature matrix with a fitted bundle."""
    results = pd.DataFrame(index=features.index)
    distances = bundle["kmeans"].transform(features).min(axis=1)
    results["kmeans_cluster"] = bundle["kmeans"].predict(features)
    results["kmeans_score"] = distances
    results["kmeans_threshold"] = bundle["kmeans_threshold"]
    results["kmeans_anomaly"] = distances > bundle["kmeans_threshold"]
    results["if_score"] = -bundle["iforest"].score_samples(features)
    results["if_anomaly"] = bundle["iforest"].predict(features) == -1
    results["lof_score"] = -bundle["lof"].score_samples(features)
    results["lof_anomaly"] = bundle["lof"].predict(features) == -1
    return results


def apply_iqr_bounds(expenses, bounds):
    """Apply precomputed category boundaries. Unseen categories are flagged."""
    results = pd.DataFrame(index=expenses.index)
    q1 = expenses["category"].map(bounds["q1"])
    q3 = expenses["category"].map(bounds["q3"])
    lower = expenses["category"].map(bounds["lower"])
    upper = expenses["category"].map(bounds["upper"])
    amount = expenses["amount"]

    results["iqr_q1"] = q1
    results["iqr_q3"] = q3
    results["iqr_lower"] = lower
    results["iqr_upper"] = upper
    results["iqr_score"] = (
        (amount - upper).clip(lower=0).fillna(0)
        + (lower - amount).clip(lower=0).fillna(0)
    )
    unseen = lower.isna() | upper.isna()
    results["iqr_anomaly"] = unseen | (amount < lower) | (amount > upper)
    results["iqr_anomaly"] = results["iqr_anomaly"].fillna(False)
    return results


def attach_review_fields(report):
    """Add investigation priority and human-readable detection reasons."""
    report = report.copy()
    detection_columns = [
        "kmeans_anomaly",
        "if_anomaly",
        "lof_anomaly",
        "iqr_anomaly",
    ]
    flags = report[detection_columns].astype(bool)
    report["models_flagged"] = flags.sum(axis=1).astype(int)

    detected = pd.Series("", index=report.index, dtype="object")
    for name, column in [
        ("K-Means", "kmeans_anomaly"),
        ("Isolation Forest", "if_anomaly"),
        ("LOF", "lof_anomaly"),
        ("Category-wise IQR", "iqr_anomaly"),
    ]:
        hit = flags[column]
        detected = detected.where(~hit, np.where(detected.eq(""), name, detected + ", " + name))
    report["detected_by"] = detected.where(detected.ne(""), "None")

    amount_txt = report["amount"].map(lambda value: f"{float(value):,.2f}")
    upper_txt = report["iqr_upper"].map(
        lambda value: "n/a" if pd.isna(value) else f"{float(value):,.2f}"
    )
    lower_txt = report["iqr_lower"].map(
        lambda value: "n/a" if pd.isna(value) else f"{float(value):,.2f}"
    )
    category = report["category"].astype("string")

    high_iqr = flags["iqr_anomaly"] & report["iqr_upper"].notna() & (
        report["amount"] > report["iqr_upper"]
    )
    low_iqr = flags["iqr_anomaly"] & report["iqr_lower"].notna() & (
        report["amount"] < report["iqr_lower"]
    )
    unseen_iqr = flags["iqr_anomaly"] & ~high_iqr & ~low_iqr

    explanation = pd.Series("", index=report.index, dtype="object")

    def append_reason(mask, text):
        nonlocal explanation
        explanation = explanation.where(
            ~mask,
            np.where(explanation.eq(""), text, explanation + " " + text),
        )

    append_reason(
        flags["kmeans_anomaly"],
        "Transaction is unusually distant from its assigned K-Means cluster centre.",
    )
    append_reason(
        flags["if_anomaly"],
        "Isolation Forest identified an unusual feature pattern.",
    )
    append_reason(
        flags["lof_anomaly"],
        "LOF identified this transaction as locally unusual compared with neighbouring transactions.",
    )
    append_reason(
        high_iqr,
        "Amount ₹" + amount_txt + " exceeds the " + category + " category upper boundary of ₹" + upper_txt + ".",
    )
    append_reason(
        low_iqr,
        "Amount ₹" + amount_txt + " is below the " + category + " category lower boundary of ₹" + lower_txt + ".",
    )
    append_reason(
        unseen_iqr,
        "Category has no stored IQR baseline and is flagged for review.",
    )
    report["anomaly_explanation"] = explanation.where(
        explanation.ne(""),
        "No anomaly detected by the configured methods.",
    )
    report["review_priority"] = np.select(
        [
            report["models_flagged"] >= 3,
            report["models_flagged"] == 2,
            report["models_flagged"] == 1,
        ],
        ["High", "Medium", "Low"],
        default="Not Flagged",
    )
    report["audit_status"] = np.where(
        report["models_flagged"] > 0,
        "Requires Investigation",
        "No Automated Alert",
    )
    return report


def build_explanations(report):
    """
    Generate human-readable explanations for flagged transactions.

    These explanations describe detection signals.
    They do not establish fraud.
    """
    return attach_review_fields(report)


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
