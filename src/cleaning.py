import pandas as pd


DUPLICATE_COLUMNS = [
    "employee_id",
    "department",
    "category",
    "amount",
    "expense_date",
    "payment_method",
    "vendor",
]


def clean_expenses(df):
    """Clean expense data and identify possible duplicate claims."""

    cleaned = df.copy()

    # Standardize text columns
    text_columns = [
        "expense_id",
        "employee_id",
        "department",
        "category",
        "payment_method",
        "vendor",
    ]

    for column in text_columns:
        cleaned[column] = cleaned[column].astype("string").str.strip()

    # Convert amount and date
    cleaned["amount"] = pd.to_numeric(
        cleaned["amount"], errors="coerce"
    )

    cleaned["expense_date"] = pd.to_datetime(
        cleaned["expense_date"], errors="coerce"
    )

    # Identify invalid records
    invalid_mask = (
        cleaned["amount"].isna()
        | (cleaned["amount"] <= 0)
        | cleaned["expense_date"].isna()
    )

    invalid_records = cleaned[invalid_mask].copy()

    # Keep valid records for further processing
    cleaned = cleaned[~invalid_mask].copy()

    # Identify possible duplicate claims
    cleaned["possible_duplicate"] = cleaned.duplicated(
        subset=DUPLICATE_COLUMNS,
        keep=False,
    )

    # Reset index
    cleaned = cleaned.reset_index(drop=True)

    print("Data cleaning completed.")
    print(f"Valid records: {len(cleaned)}")
    print(f"Invalid records: {len(invalid_records)}")
    print(
        "Possible duplicate records:",
        int(cleaned["possible_duplicate"].sum()),
    )

    return cleaned, invalid_records


if __name__ == "__main__":
    from ingestion import load_expenses

    expenses = load_expenses()

    cleaned_expenses, invalid_records = clean_expenses(expenses)

    cleaned_expenses.to_csv(
        "data/processed/cleaned_expenses.csv",
        index=False,
    )

    invalid_records.to_csv(
        "data/processed/invalid_expenses.csv",
        index=False,
    )

    print("\nCleaned dataset saved successfully.")
