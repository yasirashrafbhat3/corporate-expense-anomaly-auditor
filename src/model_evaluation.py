
from pathlib import Path

import pandas as pd

from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
)

from ingestion import load_expenses
from cleaning import clean_expenses
from transformation import create_features


RANDOM_STATE = 42
N_SPLITS = 4
PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
LABELS_PATH = PROCESSED_DIR / "synthetic_test_labels.csv"

BUSINESS_COLUMNS = [
    "employee_id",
    "department",
    "category",
    "amount",
    "expense_date",
    "payment_method",
    "vendor",
]


def create_duplicate_groups(df):
    """
    Keep each duplicate transaction in the same group
    as its original transaction.
    """

    groups = df["expense_id"].copy()

    originals = df[
        ~df["expense_id"].str.startswith("EXP_DUP")
    ]

    duplicates = df[
        df["expense_id"].str.startswith("EXP_DUP")
    ]

    for _, duplicate in duplicates.iterrows():

        matches = originals[
            BUSINESS_COLUMNS
        ].eq(duplicate[BUSINESS_COLUMNS]).all(axis=1)

        original_ids = originals.loc[
            matches, "expense_id"
        ].tolist()

        if len(original_ids) != 1:
            raise ValueError(
                f"Expected one original for "
                f"{duplicate['expense_id']}, "
                f"found: {original_ids}"
            )

        groups.loc[
            groups.index[
                df["expense_id"] == duplicate["expense_id"]
            ]
        ] = original_ids[0]

    return groups


def predict_category_iqr(
    train_normal,
    test_data,
):
    """
    Fit category-wise IQR boundaries on normal training
    transactions and apply them to test transactions.

    Uses:
        Lower = Q1 - 1.5 * IQR
        Upper = Q3 + 1.5 * IQR
    """

    required_columns = {"category", "amount"}

    if not required_columns.issubset(train_normal.columns):
        raise ValueError("Training data is missing category or amount.")

    if not required_columns.issubset(test_data.columns):
        raise ValueError("Test data is missing category or amount.")

    if train_normal[list(required_columns)].isnull().any().any():
        raise ValueError("Training category or amount contains missing values.")

    if test_data[list(required_columns)].isnull().any().any():
        raise ValueError("Test category or amount contains missing values.")

    # Calculate category boundaries using normal training records only.
    category_stats = (
        train_normal.groupby("category")["amount"]
        .quantile([0.25, 0.75])
        .unstack()
    )

    category_stats.columns = ["q1", "q3"]

    category_stats["iqr"] = (
        category_stats["q3"] - category_stats["q1"]
    )

    category_stats["lower"] = (
        category_stats["q1"] - 1.5 * category_stats["iqr"]
    )

    category_stats["upper"] = (
        category_stats["q3"] + 1.5 * category_stats["iqr"]
    )

    # Map training boundaries to each test transaction.
    test_q1 = test_data["category"].map(category_stats["q1"])
    test_q3 = test_data["category"].map(category_stats["q3"])

    test_iqr = test_q3 - test_q1

    lower_bound = test_q1 - (1.5 * test_iqr)
    upper_bound = test_q3 + (1.5 * test_iqr)

    # Unseen categories cannot be evaluated using an
    # existing category profile, so flag them for review.
    unseen_category = lower_bound.isna() | upper_bound.isna()

    predictions = (
        (test_data["amount"] < lower_bound)
        | (test_data["amount"] > upper_bound)
        | unseen_category
    ).astype(int)

    return predictions


def evaluate_models():

    # 1. Load and clean data
    expenses = load_expenses()
    cleaned, invalid = clean_expenses(expenses)

    # 2. Load benchmark labels
    labels = pd.read_csv(LABELS_PATH)

    positive_ids = set(
        labels.loc[
            labels["test_label"] == "planted_high_amount",
            "expense_id",
        ]
    )

    y = cleaned["expense_id"].isin(
        positive_ids
    ).astype(int)

    # 3. Create features without scaling
    _, features = create_features(cleaned)

    # 4. Create duplicate groups
    groups = create_duplicate_groups(cleaned)

    # 5. Prepare cross-validation
    cv = StratifiedGroupKFold(
        n_splits=N_SPLITS,
        shuffle=True,
        random_state=RANDOM_STATE,
    )

    predictions = {
        "K-Means": pd.Series(index=features.index, dtype="float64"),
        "Isolation Forest": pd.Series(index=features.index, dtype="float64"),
        "LOF": pd.Series(index=features.index, dtype="float64"),
        "Isolation Forest (Amount Only)": pd.Series(
            index=features.index,
            dtype="float64",
        ),
        "Category-wise IQR": pd.Series(
            index=features.index,
            dtype="float64",
        ),
    }

    print("\nGROUPED CROSS-VALIDATION")
    print("=" * 45)
    print("Total records:", len(cleaned))
    print("Planted high-value anomalies:", int(y.sum()))
    print("Invalid records:", len(invalid))
    print("Folds:", N_SPLITS)

    # 6. Train and test each fold
    for fold, (train_idx, test_idx) in enumerate(
        cv.split(features, y, groups),
        start=1,
    ):

        X_train = features.iloc[train_idx]
        X_test = features.iloc[test_idx]

        y_train = y.iloc[train_idx]
        y_test = y.iloc[test_idx]

        train_data = cleaned.iloc[train_idx]
        test_data = cleaned.iloc[test_idx]

        # Train only on normal transactions
        X_train_normal = X_train.loc[y_train == 0]
        train_normal_data = train_data.loc[y_train == 0]

        # Fit scaler on training data only
        scaler = StandardScaler()

        X_train_scaled = scaler.fit_transform(
            X_train_normal
        )

        X_test_scaled = scaler.transform(X_test)

        print(f"\nFold {fold}")
        print("Training records:", len(X_train_normal))
        print("Testing records:", len(X_test))
        print("Positive test cases:", int(y_test.sum()))

        # --------------------------------
        # K-MEANS
        # --------------------------------

        kmeans = KMeans(
            n_clusters=3,
            random_state=RANDOM_STATE,
            n_init=10,
        )

        kmeans.fit(X_train_scaled)

        train_distances = kmeans.transform(
            X_train_scaled
        ).min(axis=1)

        test_distances = kmeans.transform(
            X_test_scaled
        ).min(axis=1)

        threshold = (
            train_distances.mean()
            + 2 * train_distances.std()
        )

        predictions["K-Means"].loc[
            X_test.index
        ] = (test_distances > threshold).astype(int)

        # --------------------------------
        # ISOLATION FOREST
        # --------------------------------

        isolation_forest = IsolationForest(
            contamination=0.02,
            random_state=RANDOM_STATE,
        )

        isolation_forest.fit(X_train_scaled)

        if_scores = isolation_forest.decision_function(
            X_test_scaled
        )

        if_predictions = (
            isolation_forest.predict(X_test_scaled) == -1
        ).astype(int)

        predictions["Isolation Forest"].loc[
            X_test.index
        ] = if_predictions

        # Isolation Forest diagnostic
        diagnostic = pd.DataFrame({
            "actual": y_test,
            "score": if_scores,
            "predicted": if_predictions,
        })

        print("\nIsolation Forest diagnostic:")
        print(
            diagnostic.groupby("actual")["score"].agg(
                ["count", "mean", "min", "max"]
            )
        )

        # --------------------------------
        # ISOLATION FOREST: AMOUNT ONLY
        # --------------------------------

        amount_column = features[["log_amount"]]

        amount_train = amount_column.iloc[train_idx]
        amount_test = amount_column.iloc[test_idx]

        amount_scaler = StandardScaler()

        amount_train_scaled = amount_scaler.fit_transform(
            amount_train.loc[y_train == 0]
        )

        amount_test_scaled = amount_scaler.transform(
            amount_test
        )

        amount_if = IsolationForest(
            contamination=0.02,
            random_state=RANDOM_STATE,
        )

        amount_if.fit(amount_train_scaled)

        amount_predictions = (
            amount_if.predict(amount_test_scaled) == -1
        ).astype(int)

        predictions["Isolation Forest (Amount Only)"].loc[
            X_test.index
        ] = amount_predictions

        # --------------------------------
        # LOCAL OUTLIER FACTOR
        # --------------------------------

        lof = LocalOutlierFactor(
            n_neighbors=min(20, len(X_train_normal) - 1),
            contamination=0.02,
            novelty=True,
        )

        lof.fit(X_train_scaled)

        predictions["LOF"].loc[
            X_test.index
        ] = (lof.predict(X_test_scaled) == -1).astype(int)

        # --------------------------------
        # CATEGORY-WISE IQR
        # --------------------------------

        iqr_predictions = predict_category_iqr(
            train_normal_data,
            test_data,
        )

        predictions["Category-wise IQR"].loc[
            X_test.index
        ] = iqr_predictions

        print(
            "Category-wise IQR flagged:",
            int(iqr_predictions.sum()),
        )

    # 7. Validate predictions
    for name, prediction_series in predictions.items():

        if prediction_series.isna().any():
            raise ValueError(
                f"Incomplete predictions found for {name}"
            )

    # 8. Create transaction-level prediction report
    results = cleaned[
        [
            "expense_id",
            "employee_id",
            "department",
            "category",
            "amount",
            "expense_date",
            "vendor",
        ]
    ].copy()

    results["actual_anomaly"] = y

    for name, prediction_series in predictions.items():
        results[name] = prediction_series.astype(int)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    results.to_csv(PROCESSED_DIR / "model_predictions.csv", index=False)

    print("\nTransaction-level prediction report saved.")
    print("Records:", len(results))
    print("File: data/processed/model_predictions.csv")

    # 9. Evaluate pooled out-of-fold predictions
    print("\nFINAL MODEL EVALUATION")
    print("=" * 50)

    evaluation_rows = []

    for name, prediction_series in predictions.items():

        predicted = prediction_series.astype(int)

        tn, fp, fn, tp = confusion_matrix(
            y,
            predicted,
            labels=[0, 1],
        ).ravel()

        precision = precision_score(
            y,
            predicted,
            zero_division=0,
        )

        recall = recall_score(
            y,
            predicted,
            zero_division=0,
        )

        f1 = f1_score(
            y,
            predicted,
            zero_division=0,
        )

        evaluation_rows.append({
            "model": name,
            "true_positives": tp,
            "false_positives": fp,
            "true_negatives": tn,
            "false_negatives": fn,
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "f1_score": round(f1, 3),
            "total_flagged": int(predicted.sum()),
        })

        print(f"\n{name}")
        print("-" * 35)
        print("True Positives:", tp)
        print("False Positives:", fp)
        print("True Negatives:", tn)
        print("False Negatives:", fn)
        print("Precision:", round(precision, 3))
        print("Recall:", round(recall, 3))
        print("F1-score:", round(f1, 3))
        print("Total flagged:", int(predicted.sum()))

    # 10. Save model comparison
    evaluation_report = pd.DataFrame(evaluation_rows)

    evaluation_report.to_csv(
        PROCESSED_DIR / "model_evaluation_summary.csv",
        index=False,
    )

    print("\nMODEL COMPARISON")
    print(evaluation_report.to_string(index=False))

    print(
        "\nEvaluation summary saved to: "
        "data/processed/model_evaluation_summary.csv"
    )


if __name__ == "__main__":
    evaluate_models()
