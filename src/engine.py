"""Shared analysis engine for the Corporate Expense Anomaly Auditor."""
from __future__ import annotations
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import pandas as pd
from src.cleaning import clean_expenses
from src.transformation import transform_expenses
from src.anomaly_detection import (
    detect_anomalies, detect_category_iqr, build_explanations,
)
from src.rules import detect_rules
from src.duplicates import detect_fuzzy_duplicates
from src.risk import compute_risk
from src.eda import run_eda
from src.feature_selection import select_features

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REQUIRED_EXPENSE_COLUMNS = [
    "expense_id", "employee_id", "department", "category",
    "amount", "expense_date", "payment_method", "vendor",
]
MIN_VALID_ROWS = 10


class _EngineFlags:
    run_eda = True


engine_flags = _EngineFlags()
SUPPORTED_SUFFIXES = {".csv", ".xlsx", ".xls"}


@dataclass
class AuditResult:
    report: pd.DataFrame
    cleaned: pd.DataFrame
    invalid: pd.DataFrame
    duplicates: pd.DataFrame
    summary: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    source_path: Optional[str] = None
    budgets: Optional[pd.DataFrame] = None
    eda: dict | None = None
    feature_selection: dict | None = None

    def to_summary_json(self, indent: int = 2) -> str:
        return json.dumps(self.summary, indent=indent, default=str)


def load_file(path):
    path = Path(path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type '{suffix}'. Supported: {sorted(SUPPORTED_SUFFIXES)}")
    df = pd.read_csv(path) if suffix == ".csv" else pd.read_excel(path)
    if df.empty:
        raise ValueError(f"File is empty: {path}")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _validate_expense_columns(df):
    missing = set(REQUIRED_EXPENSE_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing required expense columns: {sorted(missing)}. Expected columns: {REQUIRED_EXPENSE_COLUMNS}")


def run_audit(expenses, budgets=None, verbose=True, amount_limit=50000.0, flag_weekends=True):
    notes = []
    if isinstance(expenses, (str, Path)):
        source = str(expenses)
        raw = load_file(expenses)
        notes.append(f"Loaded expenses from {source}")
    else:
        source = "<dataframe>"
        raw = expenses.copy()
        raw.columns = [str(c).strip() for c in raw.columns]
        notes.append("Received expenses as an in-memory DataFrame")
    _validate_expense_columns(raw)

    budgets_df = None
    if budgets is not None:
        budgets_df = load_file(budgets) if isinstance(budgets, (str, Path)) else budgets.copy()
        budgets_df.columns = [str(c).strip() for c in budgets_df.columns]
        notes.append(f"Loaded {len(budgets_df)} budget rows")

    cleaned, invalid = clean_expenses(raw, verbose=verbose)
    notes.append(f"Cleaning: {len(cleaned)} valid, {len(invalid)} invalid")
    if len(cleaned) < MIN_VALID_ROWS:
        raise ValueError(f"Only {len(cleaned)} valid transactions found; at least {MIN_VALID_ROWS} are required for anomaly detection.")

    duplicates = cleaned[cleaned["possible_duplicate"]].copy() if "possible_duplicate" in cleaned.columns else cleaned.iloc[0:0].copy()
    notes.append(f"Possible duplicates flagged: {len(duplicates)}")

    transformed, features, _scaler = transform_expenses(cleaned, verbose=verbose)
    notes.append(f"Feature matrix: {features.shape[0]} rows x {features.shape[1]} cols")

    ml_results = detect_anomalies(features, verbose=verbose)
    iqr_results = detect_category_iqr(cleaned)
    report = pd.concat(
        [cleaned.reset_index(drop=True), ml_results.reset_index(drop=True), iqr_results.reset_index(drop=True)],
        axis=1,
    )
    report = build_explanations(report)
    report = detect_rules(report, amount_limit=float(amount_limit), budgets=budgets_df, flag_weekends=bool(flag_weekends))
    report = detect_fuzzy_duplicates(report)
    report = compute_risk(report)

    summary = _build_summary(report, invalid, duplicates)

    eda_result = None
    fs_result = None
    if getattr(engine_flags, "run_eda", True):
        try:
            eda_result = run_eda(report, verbose=verbose)
            notes.append("EDA outputs written to data/processed/eda/")
        except Exception as e:
            notes.append(f"EDA failed: {e}")
            if verbose:
                print(f"[engine] EDA failed: {e}")
        try:
            fs_result = select_features(features, cleaned["category"], verbose=False)
            notes.append("Feature-selection outputs written")
        except Exception as e:
            notes.append(f"Feature selection failed: {e}")
            if verbose:
                print(f"[engine] FS failed: {e}")

    return AuditResult(
        report=report,
        cleaned=cleaned,
        invalid=invalid,
        duplicates=duplicates,
        summary=summary,
        notes=notes,
        source_path=source,
        budgets=budgets_df,
        eda=eda_result,
        feature_selection=fs_result,
    )


def _build_summary(report, invalid, duplicates):
    flagged_mask = report.get("models_flagged", pd.Series(0, index=report.index)) > 0
    flagged = report[flagged_mask]

    def _cp(name):
        return int((report["review_priority"] == name).sum()) if "review_priority" in report.columns else 0

    def _rl(name):
        return int((report["risk_level"] == name).sum()) if "risk_level" in report.columns else 0

    fuzzy_count = int(report["fuzzy_duplicate"].fillna(False).sum()) if "fuzzy_duplicate" in report.columns else 0
    critical_count = _rl("Critical")
    high_tier_count = _rl("High")

    return {
        "total_transactions": int(len(report)),
        "total_expenses": float(report["amount"].sum()) if "amount" in report else 0.0,
        "flagged_transactions": int(len(flagged)),
        "flagged_amount": float(flagged["amount"].sum()) if "amount" in flagged else 0.0,
        "invalid_records": int(len(invalid)),
        "possible_duplicates": int(len(duplicates)),
        "fuzzy_duplicate_transactions": fuzzy_count,
        "high_priority": _cp("High"),
        "medium_priority": _cp("Medium"),
        "low_priority": _cp("Low"),
        "critical_risk": critical_count,
        "high_risk": critical_count + high_tier_count,
        "medium_risk": _rl("Medium"),
        "low_risk": _rl("Low"),
        "kmeans_flagged": int(report.get("kmeans_anomaly", pd.Series(False, index=report.index)).sum()),
        "iforest_flagged": int(report.get("if_anomaly", pd.Series(False, index=report.index)).sum()),
        "lof_flagged": int(report.get("lof_anomaly", pd.Series(False, index=report.index)).sum()),
        "iqr_flagged": int(report.get("iqr_anomaly", pd.Series(False, index=report.index)).sum()),
    }
