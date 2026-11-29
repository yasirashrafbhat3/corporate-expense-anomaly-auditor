#!/usr/bin/env python3
"""Terminal / CLI entry point for the Corporate Expense Anomaly Auditor.

Usage:
    python3 main.py --input data/raw/expenses.csv
    python3 main.py --input data/raw/expenses.csv --budgets data/raw/budgets.csv
    python3 main.py --input expenses.xlsx --out data/processed
"""

from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.engine import DEFAULT_PROCESSED_DIR, run_audit  # noqa: E402
from src.reporting import write_reports
from src.database import persist_run


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="corporate-expense-auditor",
        description=(
            "Analyse a corporate expense file and detect anomalies, "
            "duplicates and high-risk transactions."
        ),
    )
    parser.add_argument("--input", "-i", required=True,
        help="Path to the expense file (.csv, .xlsx or .xls).")
    parser.add_argument("--budgets", "-b", default=None,
        help="Optional path to a budget file (.csv, .xlsx or .xls).")
    parser.add_argument("--out", "-o", default=str(DEFAULT_PROCESSED_DIR),
        help="Directory to write reports into.")
    parser.add_argument("--json-summary", action="store_true",
        help="Print a machine-readable JSON summary to stdout.")
    parser.add_argument("--no-eda", action="store_true", help="Skip EDA and feature-selection reports.")
    parser.add_argument("--quiet", "-q", action="store_true",
        help="Suppress progress output from the pipeline.")
    return parser.parse_args(argv)


def _print_human_summary(summary, source, out_dir):
    print()
    print("=" * 60)
    print("CORPORATE EXPENSE ANOMALY AUDIT — SUMMARY")
    print("=" * 60)
    print(f"Source              : {source}")
    print(f"Transactions        : {summary['total_transactions']:,}")
    print(f"Total expense       : {summary['total_expenses']:,.2f}")
    print(f"Invalid records     : {summary['invalid_records']:,}")
    print(f"Possible duplicates : {summary['possible_duplicates']:,}")
    print()
    print("Anomaly detection")
    print(f"  Flagged (any)     : {summary['flagged_transactions']:,}")
    print(f"  Flagged amount    : {summary['flagged_amount']:,.2f}")
    print(f"  K-Means           : {summary['kmeans_flagged']:,}")
    print(f"  Isolation Forest  : {summary['iforest_flagged']:,}")
    print(f"  LOF               : {summary['lof_flagged']:,}")
    print(f"  Category-wise IQR : {summary['iqr_flagged']:,}")
    print()
    print("Review priority")
    print(f"  High              : {summary['high_priority']:,}")
    print(f"  Medium            : {summary['medium_priority']:,}")
    print(f"  Low               : {summary['low_priority']:,}")
    print()
    print(f"Reports directory   : {out_dir}")
    print("=" * 60)


def main(argv=None) -> int:
    args = _parse_args(argv)
    verbose = not args.quiet
    from src.engine import engine_flags
    engine_flags.run_eda = not args.no_eda
    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        result = run_audit(expenses=args.input, budgets=args.budgets, verbose=verbose)
    except FileNotFoundError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3
    except Exception:
        print("Unexpected error while running the audit:", file=sys.stderr)
        traceback.print_exc()
        return 1

    written = write_reports(result, out_dir)
    run_id = persist_run(result)
    result.summary["run_id"] = run_id
    result.summary["reports_written"] = len(written)

    report_path = out_dir / "audit_report.csv"
    result.report.to_csv(report_path, index=False)

    if result.invalid is not None and len(result.invalid) > 0:
        (out_dir / "invalid_expenses.csv").write_text(
            result.invalid.to_csv(index=False), encoding="utf-8")
    if result.duplicates is not None and len(result.duplicates) > 0:
        (out_dir / "possible_duplicates.csv").write_text(
            result.duplicates.to_csv(index=False), encoding="utf-8")

    if args.json_summary:
        print(result.to_summary_json())
    else:
        _print_human_summary(result.summary, str(args.input), out_dir)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
