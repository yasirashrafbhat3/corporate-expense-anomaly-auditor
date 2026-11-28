
import pandas as pd
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_FILE = PROJECT_ROOT / "data" / "processed" / "model_predictions.csv"
OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"

MODEL_COLUMNS = [
    "K-Means",
    "Isolation Forest",
    "LOF",
    "Isolation Forest (Amount Only)",
    "Category-wise IQR",
]


def load_predictions():
    """Load and validate transaction-level model predictions."""

    if not Path(INPUT_FILE).exists():
        raise FileNotFoundError(
            f"Prediction file not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    required_columns = [
        "expense_id",
        "department",
        "category",
        "amount",
        "actual_anomaly",
        *MODEL_COLUMNS,
    ]

    missing = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    # Validate prediction columns
    for column in ["actual_anomaly", *MODEL_COLUMNS]:
        df[column] = pd.to_numeric(
            df[column],
            errors="raise",
        )

        if not df[column].isin([0, 1]).all():
            raise ValueError(
                f"Column '{column}' must contain only 0 and 1."
            )

    return df


def analyze_model(df, model):
    """Classify predictions as TP, FP, TN or FN."""

    actual = df["actual_anomaly"]
    predicted = df[model]

    results = df.copy()
    results["result"] = "True Negative"

    results.loc[
        (actual == 1) & (predicted == 1),
        "result",
    ] = "True Positive"

    results.loc[
        (actual == 0) & (predicted == 1),
        "result",
    ] = "False Positive"

    results.loc[
        (actual == 1) & (predicted == 0),
        "result",
    ] = "False Negative"

    return results


def safe_filename(model):
    """Create a filesystem-friendly model name."""

    return (
        model.replace(" ", "_")
        .replace("(", "")
        .replace(")", "")
        .replace("-", "")
    )


def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df = load_predictions()

    print("\nPREDICTION ANALYSIS")
    print("=" * 55)
    print("Total transactions:", len(df))
    print("Models analysed:", len(MODEL_COLUMNS))

    summary_rows = []

    for model in MODEL_COLUMNS:

        results = analyze_model(df, model)
        counts = results["result"].value_counts()

        tp = int(counts.get("True Positive", 0))
        fp = int(counts.get("False Positive", 0))
        tn = int(counts.get("True Negative", 0))
        fn = int(counts.get("False Negative", 0))

        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / (tp + fn) if tp + fn else 0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall else 0
        )

        summary_rows.append({
            "model": model,
            "true_positives": tp,
            "false_positives": fp,
            "true_negatives": tn,
            "false_negatives": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
        })

        print(f"\n{model}")
        print("-" * 45)
        print("True positives:", tp)
        print("False positives:", fp)
        print("True negatives:", tn)
        print("False negatives:", fn)
        print("Precision:", round(precision, 4))
        print("Recall:", round(recall, 4))
        print("F1-score:", round(f1, 4))

        # Save false-positive transactions
        false_positives = results[
            results["result"] == "False Positive"
        ]

        false_positives.to_csv(
            OUTPUT_DIR / f"{safe_filename(model)}_false_positives.csv",
            index=False,
        )

        # Save false-negative transactions
        false_negatives = results[
            results["result"] == "False Negative"
        ]

        false_negatives.to_csv(
            OUTPUT_DIR / f"{safe_filename(model)}_false_negatives.csv",
            index=False,
        )

        if not false_positives.empty:

            print("\nFalse-positive amount analysis:")
            print(
                false_positives["amount"].describe().round(2)
            )

            print("\nFalse positives by department:")
            print(
                false_positives["department"].value_counts()
            )

            print("\nFalse positives by category:")
            print(
                false_positives["category"].value_counts()
            )

    # Save combined model summary
    summary = pd.DataFrame(summary_rows)

    summary.to_csv(
        OUTPUT_DIR / "model_error_summary.csv",
        index=False,
    )

    # Count how many of the five models flagged each transaction
    df["models_flagged"] = df[MODEL_COLUMNS].sum(axis=1)

    df.to_csv(
        OUTPUT_DIR / "prediction_agreement.csv",
        index=False,
    )

    print("\nMODEL ERROR SUMMARY")
    print("=" * 65)
    print(summary.to_string(index=False))

    print("\nMODEL AGREEMENT")
    print("-" * 45)

    agreement = (
        df["models_flagged"]
        .value_counts()
        .reindex(range(len(MODEL_COLUMNS) + 1), fill_value=0)
        .sort_index()
    )

    for number, count in agreement.items():
        print(
            f"{number} models flagged: {count} transactions"
        )

    print("\nAnalysis completed.")
    print("Reports saved in:", OUTPUT_DIR)


if __name__ == "__main__":
    main()
