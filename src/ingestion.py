from pathlib import Path
import pandas as pd


# Find the main project directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent

EXPENSES_PATH = PROJECT_ROOT / "data" / "raw" / "expenses.csv"
BUDGETS_PATH = PROJECT_ROOT / "data" / "raw" / "budgets.csv"


def load_expenses():
    """Load expense transactions from the raw CSV file."""

    if not EXPENSES_PATH.exists():
        raise FileNotFoundError(f"Expenses file not found: {EXPENSES_PATH}")

    df = pd.read_csv(EXPENSES_PATH)

    required_columns = [
        "expense_id",
        "employee_id",
        "department",
        "category",
        "amount",
        "expense_date",
        "payment_method",
        "vendor",
    ]

    missing = set(required_columns) - set(df.columns)

    if missing:
        raise ValueError(f"Missing expense columns: {sorted(missing)}")

    print(f"Expenses loaded successfully: {len(df)} records")

    return df


def load_budgets():
    """Load department budget records from the raw CSV file."""

    if not BUDGETS_PATH.exists():
        raise FileNotFoundError(f"Budgets file not found: {BUDGETS_PATH}")

    df = pd.read_csv(BUDGETS_PATH)

    required_columns = ["department", "year", "month", "budget"]

    missing = set(required_columns) - set(df.columns)

    if missing:
        raise ValueError(f"Missing budget columns: {sorted(missing)}")

    print(f"Budgets loaded successfully: {len(df)} records")

    return df


if __name__ == "__main__":
    expenses = load_expenses()
    budgets = load_budgets()

    print("\nExpense dataset preview:")
    print(expenses.head())

    print("\nBudget dataset preview:")
    print(budgets.head())
