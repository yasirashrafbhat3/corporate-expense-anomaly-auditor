
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent

CLEANED_DATA_PATH = PROJECT_ROOT / "data" / "processed" / "cleaned_expenses.csv"
CATEGORY_OUTPUT_PATH = PROJECT_ROOT / "data" / "processed" / "category_spending_profile.csv"


def load_expenses():
    """Load cleaned expense records."""
    if not CLEANED_DATA_PATH.exists():
        raise FileNotFoundError(
            f"Cleaned expense file not found: {CLEANED_DATA_PATH}"
        )

    df = pd.read_csv(CLEANED_DATA_PATH)

    required_columns = {"category", "amount"}

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {sorted(missing_columns)}"
        )

    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df = df.dropna(subset=["category", "amount"])

    return df


def calculate_category_profiles(df):
    """Calculate descriptive spending statistics for each category."""

    profiles = (
        df.groupby("category")["amount"]
        .agg(
            transaction_count="count",
            total_spend="sum",
            average_amount="mean",
            median_amount="median",
            standard_deviation="std",
            minimum_amount="min",
            maximum_amount="max",
            first_quartile=lambda values: values.quantile(0.25),
            third_quartile=lambda values: values.quantile(0.75),
        )
        .reset_index()
    )

    return profiles.round(2)


def calculate_category_position(df, profiles):
    """Compare each transaction with its category's spending profile."""

    result = df.copy()

    category_medians = profiles.set_index("category")["median_amount"]
    category_q1 = profiles.set_index("category")["first_quartile"]
    category_q3 = profiles.set_index("category")["third_quartile"]

    result["category_median"] = result["category"].map(category_medians)
    result["category_q1"] = result["category"].map(category_q1)
    result["category_q3"] = result["category"].map(category_q3)

    result["amount_vs_category_median"] = (
        result["amount"] - result["category_median"]
    ).round(2)

    result["within_category_iqr"] = (
        (result["amount"] >= result["category_q1"])
        & (result["amount"] <= result["category_q3"])
    )

    return result


def main():
    print("Loading cleaned expense data...")

    expenses = load_expenses()

    print(f"Records loaded: {len(expenses)}")

    print("\nCalculating category-wise spending profiles...")

    profiles = calculate_category_profiles(expenses)

    CATEGORY_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    profiles.to_csv(CATEGORY_OUTPUT_PATH, index=False)

    print("\nCATEGORY SPENDING PROFILES")
    print(profiles.to_string(index=False))

    print("\nComparing transactions with their category profiles...")

    comparisons = calculate_category_position(expenses, profiles)

    if "expense_id" in comparisons.columns:
        selected_columns = [
            "expense_id",
            "category",
            "amount",
            "category_median",
            "amount_vs_category_median",
            "within_category_iqr",
        ]

        print("\nSAMPLE TRANSACTION COMPARISONS")
        print(
            comparisons[selected_columns]
            .head(10)
            .to_string(index=False)
        )

    print(f"\nCategory profiles saved to: {CATEGORY_OUTPUT_PATH}")


if __name__ == "__main__":
    main()
