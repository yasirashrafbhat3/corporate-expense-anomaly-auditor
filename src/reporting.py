"""Report generation: CSV files + one multi-sheet Excel workbook."""
from __future__ import annotations
from pathlib import Path
import pandas as pd

HIGH_RISK_LEVELS = {"Critical", "High"}

def _safe_write(path, df):
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    return path

def write_reports(result, out_dir):
    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    report = result.report
    written = []

    written.append(_safe_write(out_dir / "all_transactions.csv", report))

    flagged = report[report.get("models_flagged", pd.Series(0, index=report.index)) > 0] \
        if "models_flagged" in report.columns else report.iloc[0:0]
    written.append(_safe_write(out_dir / "suspicious_transactions.csv", flagged))

    if "risk_level" in report.columns:
        high = report[report["risk_level"].isin(HIGH_RISK_LEVELS)]
    else:
        high = report.iloc[0:0]
    written.append(_safe_write(out_dir / "high_risk_transactions.csv", high))

    if "fuzzy_duplicate" in report.columns:
        dup = report[report["fuzzy_duplicate"] == True]  # noqa: E712
    else:
        dup = report.iloc[0:0]
    written.append(_safe_write(out_dir / "duplicate_transactions.csv", dup))

    if result.invalid is not None and len(result.invalid) > 0:
        written.append(_safe_write(out_dir / "invalid_records.csv", result.invalid))

    summary_df = pd.DataFrame([result.summary])
    written.append(_safe_write(out_dir / "summary.csv", summary_df))

    xlsx_path = out_dir / "audit_report.xlsx"
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        report.to_excel(writer, sheet_name="All Transactions", index=False)
        flagged.to_excel(writer, sheet_name="Suspicious", index=False)
        high.to_excel(writer, sheet_name="High Risk", index=False)
        dup.to_excel(writer, sheet_name="Duplicates", index=False)
        if result.invalid is not None and len(result.invalid) > 0:
            result.invalid.to_excel(writer, sheet_name="Invalid", index=False)
        if getattr(result, "eda", None):
            if not result.eda["numeric_summary"].empty:
                result.eda["numeric_summary"].to_excel(writer, sheet_name="EDA Numeric", index=False)
            if not result.eda["outlier_profile"].empty:
                result.eda["outlier_profile"].to_excel(writer, sheet_name="EDA Outliers", index=False)
        if getattr(result, "feature_selection", None) and result.feature_selection.get("anova") is not None:
            result.feature_selection["anova"].to_excel(writer, sheet_name="Feature Selection", index=False)
    written.append(xlsx_path)
    return written
