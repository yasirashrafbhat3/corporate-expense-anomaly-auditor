import numpy as np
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

DEPARTMENT_ALIASES = {
    "finance": "Finance",
    "hr": "HR",
    "human resources": "HR",
    "it": "IT",
    "information technology": "IT",
    "marketing": "Marketing",
    "sales": "Sales",
}

CATEGORY_ALIASES = {
    "travel": "Travel",
    "food": "Food",
    "office supplies": "Office Supplies",
    "officesupplies": "Office Supplies",
    "software": "Software",
    "accommodation": "Accommodation",
    "training": "Training",
}


def parse_amount(series):
    """Parse numeric amounts and common currency formats."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")

    text = series.astype("string").str.strip()
    text = text.str.replace("\u00a0", "", regex=False)
    text = text.str.replace(r"[₹$€£,\s]", "", regex=True)
    text = text.str.replace(r"^\((.*)\)$", r"-\1", regex=True)
    return pd.to_numeric(text, errors="coerce")


def parse_dates(series):
    """Normalize expense dates. Unparseable values become missing."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return pd.to_datetime(series, errors="coerce")
    try:
        return pd.to_datetime(series, errors="coerce", format="mixed")
    except (TypeError, ValueError):
        return pd.to_datetime(series, errors="coerce")


def _canonical_name(value, aliases):
    if value is None or value is pd.NA:
        return pd.NA
    try:
        if pd.isna(value):
            return pd.NA
    except TypeError:
        pass
    text = " ".join(str(value).strip().split())
    if text == "" or text.lower() in {"nan", "none", "<na>", "nat"}:
        return pd.NA
    return aliases.get(text.lower(), text)


def canonical_department(value):
    return _canonical_name(value, DEPARTMENT_ALIASES)


def canonical_category(value):
    return _canonical_name(value, CATEGORY_ALIASES)


def _blank_mask(series):
    text = series.astype("string").str.strip()
    return series.isna() | text.isna() | text.eq("") | text.str.lower().isin(["nan", "<na>", "none"])




def impute_missing(df, verbose=True):
    """Impute missing numeric values with medians before validation.

    This is a *policy decision*: the caller opts in. When `impute=False`
    the caller gets the original drop-invalid-rows behaviour. When True,
    median imputation is applied to `amount` and any other numeric column,
    and missing categorical values are left for rejection downstream.

    Documented as a limitation: median imputation is simple but loses
    per-row variance. Justified because corporate expense datasets often
    have systematically missing fields (e.g. amount for rejected claims).
    """
    out = df.copy()
    numeric_cols = out.select_dtypes(include=["number"]).columns.tolist()
    imputed = {}
    for c in numeric_cols:
        if out[c].isna().any():
            med = out[c].median()
            n = int(out[c].isna().sum())
            out[c] = out[c].fillna(med)
            imputed[c] = {"count": n, "median": float(med) if med == med else None}
    if verbose and imputed:
        print("Imputation applied:")
        for c, info in imputed.items():
            print(f"  {c}: {info['count']} values filled with median {info['median']}")
    return out, imputed


def clean_expenses(df, verbose=True):
    """Clean expense data and separate records that cannot be audited.

    Valid and invalid transactions are both returned. Invalid rows include
    a rejection_reason and are not deleted. Possible duplicates stay in the
    valid set and are flagged.
    """
    cleaned = df.copy()

    text_columns = [
        "expense_id",
        "employee_id",
        "department",
        "category",
        "payment_method",
        "vendor",
    ]

    for column in text_columns:
        if column not in cleaned.columns:
            continue
        cleaned[column] = cleaned[column].astype("string").str.strip()

    amount_original = (
        cleaned["amount"].astype("string")
        if "amount" in cleaned.columns
        else pd.Series(pd.NA, index=cleaned.index)
    )
    date_original = (
        cleaned["expense_date"].astype("string")
        if "expense_date" in cleaned.columns
        else pd.Series(pd.NA, index=cleaned.index)
    )

    if "department" in cleaned.columns:
        cleaned["department"] = cleaned["department"].map(canonical_department)
    if "category" in cleaned.columns:
        cleaned["category"] = cleaned["category"].map(canonical_category)

    if "amount" not in cleaned.columns:
        cleaned["amount"] = np.nan
    cleaned["amount"] = parse_amount(cleaned["amount"])

    if "expense_date" not in cleaned.columns:
        cleaned["expense_date"] = pd.NaT
    cleaned["expense_date"] = parse_dates(cleaned["expense_date"])

    amount_bad = cleaned["amount"].isna()
    non_positive = cleaned["amount"].notna() & (cleaned["amount"] <= 0)
    date_bad = cleaned["expense_date"].isna()
    dept_bad = _blank_mask(cleaned["department"]) if "department" in cleaned.columns else pd.Series(True, index=cleaned.index)
    cat_bad = _blank_mask(cleaned["category"]) if "category" in cleaned.columns else pd.Series(True, index=cleaned.index)

    invalid_mask = amount_bad | non_positive | date_bad | dept_bad | cat_bad

    reasons = pd.Series("", index=cleaned.index, dtype="string")

    def add_reason(mask, text):
        selected = reasons.loc[mask]
        reasons.loc[mask] = np.where(
            selected.eq("") | selected.isna(),
            text,
            selected.astype("string") + "; " + text,
        )

    add_reason(amount_bad, "Invalid amount or unrecognised currency value")
    add_reason(non_positive, "Zero or negative amount")
    add_reason(date_bad, "Invalid or missing expense date")
    add_reason(dept_bad, "Missing department")
    add_reason(cat_bad, "Missing category")

    invalid_records = cleaned.loc[invalid_mask].copy()
    invalid_records["rejection_reason"] = reasons.loc[invalid_mask].astype("string")
    invalid_records["amount_original"] = amount_original.loc[invalid_mask]
    invalid_records["expense_date_original"] = date_original.loc[invalid_mask]

    cleaned = cleaned.loc[~invalid_mask].copy()

    duplicate_columns = [column for column in DUPLICATE_COLUMNS if column in cleaned.columns]
    if cleaned.empty or not duplicate_columns:
        cleaned["possible_duplicate"] = False
    else:
        cleaned["possible_duplicate"] = cleaned.duplicated(
            subset=duplicate_columns,
            keep=False,
        )

    cleaned = cleaned.reset_index(drop=True)
    invalid_records = invalid_records.reset_index(drop=True)

    if verbose:
        print("Data cleaning completed.")
        print(f"Valid records: {len(cleaned)}")
        print(f"Invalid records: {len(invalid_records)}")
        print(
            "Possible duplicate records:",
            int(cleaned["possible_duplicate"].sum()) if len(cleaned) else 0,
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
