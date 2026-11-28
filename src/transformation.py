
import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler


CATEGORICAL_FEATURES = [
    "department",
    "category",
    "payment_method",
]


def create_features(df):
    """
    Create numerical and encoded features without fitting a scaler.
    """

    transformed_df = df.copy()

    transformed_df["expense_date"] = pd.to_datetime(
        transformed_df["expense_date"],
        errors="coerce",
    )

    transformed_df["expense_month"] = (
        transformed_df["expense_date"].dt.month
    )

    transformed_df["expense_day"] = (
        transformed_df["expense_date"].dt.day
    )

    transformed_df["expense_weekday"] = (
        transformed_df["expense_date"].dt.day_of_week
    )

    transformed_df["log_amount"] = np.log1p(
        transformed_df["amount"].clip(lower=0)
    )

    encoded_features = pd.get_dummies(
        transformed_df[CATEGORICAL_FEATURES],
        dtype=int,
    )

    numerical_features = transformed_df[
        [
            "log_amount",
            "expense_month",
            "expense_day",
            "expense_weekday",
        ]
    ]

    feature_matrix = pd.concat(
        [numerical_features, encoded_features],
        axis=1,
    )

    return transformed_df, feature_matrix


def transform_expenses(df, verbose=True):
    """
    Backward-compatible transformation for the existing pipeline.
    Fits a scaler on the supplied complete dataset.
    """

    transformed_df, feature_matrix = create_features(df)

    scaler = StandardScaler()
    scaled_values = scaler.fit_transform(feature_matrix)

    scaled_features = pd.DataFrame(
        scaled_values,
        columns=feature_matrix.columns,
        index=feature_matrix.index,
    )

    if verbose:
        print("Feature engineering completed.")
        print(f"Records processed: {len(transformed_df)}")
        print(f"ML features created: {scaled_features.shape[1]}")

    return transformed_df, scaled_features, scaler


if __name__ == "__main__":
    from ingestion import load_expenses
    from cleaning import clean_expenses

    expenses = load_expenses()
    cleaned, invalid = clean_expenses(expenses)

    transformed, features, scaler = transform_expenses(cleaned)

    features.to_csv(
        "data/processed/ml_features.csv",
        index=False,
    )

    print("\nFeature matrix preview:")
    print(features.head())

    print("\nML feature dataset saved successfully.")
