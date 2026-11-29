"""Exploratory Data Analysis module.

Produces the descriptive statistics, univariate distributions, bivariate
correlations and category-level profiling required by Rubric 1.1. Outputs
are written to data/processed/eda/ as CSVs plus a plain-text summary.

This module does not modify the input DataFrame — it only describes it.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EDA_DIR = PROJECT_ROOT / "data" / "processed" / "eda"


def _numeric_summary(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Mean/median/std/min/max/quantiles/skew/kurtosis for numeric columns."""
    rows = []
    for c in cols:
        if c not in df.columns:
            continue
        s = pd.to_numeric(df[c], errors="coerce").dropna()
        if s.empty:
            continue
        rows.append({
            "column": c,
            "count": int(s.count()),
            "mean": round(float(s.mean()), 4),
            "median": round(float(s.median()), 4),
            "std": round(float(s.std(ddof=0)), 4),
            "min": round(float(s.min()), 4),
            "q1": round(float(s.quantile(0.25)), 4),
            "q3": round(float(s.quantile(0.75)), 4),
            "max": round(float(s.max()), 4),
            "skew": round(float(s.skew()), 4) if len(s) > 2 else None,
            "kurtosis": round(float(s.kurtosis()), 4) if len(s) > 3 else None,
        })
    return pd.DataFrame(rows)


def _categorical_summary(df: pd.DataFrame, cols: list[str], top_n: int = 8) -> pd.DataFrame:
    """Top-N value counts per categorical column."""
    frames = []
    for c in cols:
        if c not in df.columns:
            continue
        vc = df[c].astype("string").value_counts().head(top_n).reset_index()
        vc.columns = ["value", "count"]
        vc.insert(0, "column", c)
        vc["pct"] = (vc["count"] / max(len(df), 1) * 100).round(2)
        frames.append(vc)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _correlation_matrix(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Pearson correlation between numeric columns."""
    present = [c for c in cols if c in df.columns]
    if len(present) < 2:
        return pd.DataFrame()
    num = df[present].apply(pd.to_numeric, errors="coerce")
    return num.corr(numeric_only=True).round(4)


def _outlier_profile(df: pd.DataFrame, col: str = "amount") -> pd.DataFrame:
    """IQR-based outlier counts per category (Rubric 1.1 anomaly section)."""
    if col not in df.columns or "category" not in df.columns:
        return pd.DataFrame()
    rows = []
    for cat, g in df.groupby("category"):
        s = pd.to_numeric(g[col], errors="coerce").dropna()
        if s.empty:
            continue
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        out_high = int((s > upper).sum())
        out_low = int((s < lower).sum())
        rows.append({
            "category": cat,
            "count": int(s.count()),
            "q1": round(float(q1), 2),
            "median": round(float(s.median()), 2),
            "q3": round(float(q3), 2),
            "iqr": round(float(iqr), 2),
            "lower_fence": round(float(lower), 2),
            "upper_fence": round(float(upper), 2),
            "outliers_high": out_high,
            "outliers_low": out_low,
            "outlier_pct": round((out_high + out_low) / len(s) * 100, 2),
        })
    return pd.DataFrame(rows)




def _plot_visualizations(df, out_dir, verbose=True):
    """Generate PNG plots for rubric 1.1 visual analysis."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        if verbose: print("[eda] matplotlib not installed, skipping plots")
        return {}

    plots_made = []
    amount = pd.to_numeric(df.get("amount", pd.Series(dtype=float)), errors="coerce").dropna()

    # 1. Histogram of amount
    if not amount.empty:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        ax.hist(amount, bins=40, color="#14B8A6", edgecolor="white", alpha=0.85)
        ax.set_title("Distribution of Expense Amounts", fontsize=13, fontweight="bold")
        ax.set_xlabel("Amount (INR)"); ax.set_ylabel("Count")
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        path = out_dir / "plot_amount_histogram.png"
        fig.savefig(path, dpi=110); plt.close(fig); plots_made.append(path.name)

    # 2. Log-transformed amount histogram
    if not amount.empty and (amount > 0).all():
        fig, ax = plt.subplots(figsize=(8, 4.5))
        ax.hist(np.log1p(amount), bins=40, color="#0D9488", edgecolor="white", alpha=0.85)
        ax.set_title("Distribution of log1p(Amount) — Transformation Justification", fontsize=13, fontweight="bold")
        ax.set_xlabel("log1p(Amount)"); ax.set_ylabel("Count")
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        path = out_dir / "plot_amount_log_histogram.png"
        fig.savefig(path, dpi=110); plt.close(fig); plots_made.append(path.name)

    # 3. Boxplot per category
    if not amount.empty and "category" in df.columns:
        df2 = df.assign(amount=pd.to_numeric(df["amount"], errors="coerce")).dropna(subset=["amount"])
        cats = df2["category"].astype("string").unique().tolist()
        data = [df2.loc[df2["category"] == c, "amount"].values for c in cats]
        if data:
            fig, ax = plt.subplots(figsize=(10, 5))
            bp = ax.boxplot(data, tick_labels=cats, patch_artist=True, showfliers=True)
            for patch in bp["boxes"]:
                patch.set_facecolor("#14B8A6"); patch.set_alpha(0.7)
            ax.set_title("Expense Amount Distribution by Category — Outlier Visualisation", fontsize=13, fontweight="bold")
            ax.set_ylabel("Amount (INR)")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            ax.grid(axis="y", alpha=0.3)
            fig.tight_layout()
            path = out_dir / "plot_amount_boxplot_by_category.png"
            fig.savefig(path, dpi=110); plt.close(fig); plots_made.append(path.name)

    # 4. Correlation heatmap
    num_cols = ["amount", "risk_score", "iqr_score", "kmeans_score", "if_score", "lof_score"]
    present = [c for c in num_cols if c in df.columns]
    if len(present) < 2:
        # Raw input may only have `amount`. Use any numeric columns present.
        present = df.select_dtypes(include=["number"]).columns.tolist()[:6]
    if len(present) >= 2:
        corr = df[present].apply(pd.to_numeric, errors="coerce").corr()
        fig, ax = plt.subplots(figsize=(7, 6))
        im = ax.imshow(corr, cmap="RdYlGn_r", vmin=-1, vmax=1)
        ax.set_xticks(range(len(corr.columns))); ax.set_yticks(range(len(corr.index)))
        ax.set_xticklabels(corr.columns, rotation=45, ha="right")
        ax.set_yticklabels(corr.index)
        for i in range(len(corr)):
            for j in range(len(corr.columns)):
                v = corr.iloc[i, j]
                if not pd.isna(v):
                    ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=9,
                            color="white" if abs(v) > 0.5 else "black")
        ax.set_title("Correlation Matrix of Numeric Features", fontsize=13, fontweight="bold")
        fig.colorbar(im, ax=ax, fraction=0.045)
        fig.tight_layout()
        path = out_dir / "plot_correlation_heatmap.png"
        fig.savefig(path, dpi=110); plt.close(fig); plots_made.append(path.name)

    # 5. Missing values bar
    missing = df.isna().sum()
    missing = missing[missing > 0]
    fig, ax = plt.subplots(figsize=(8, 4))
    if len(missing) > 0:
        ax.bar(missing.index, missing.values, color="#F59E0B", alpha=0.85)
        ax.set_title("Missing Values by Column", fontsize=13, fontweight="bold")
        ax.set_ylabel("Missing count"); ax.tick_params(axis="x", rotation=30)
    else:
        ax.text(0.5, 0.5, "No missing values in dataset", ha="center", va="center", fontsize=12)
        ax.axis("off")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    path = out_dir / "plot_missing_values.png"
    fig.savefig(path, dpi=110); plt.close(fig); plots_made.append(path.name)

    if verbose:
        print(f"[eda] Generated {len(plots_made)} plots: {', '.join(plots_made)}")
    return {"plots": plots_made}


def run_eda(df: pd.DataFrame, out_dir: Path | None = None, verbose: bool = True) -> dict:
    """Run the full EDA suite and write CSVs. Returns summary dict."""
    out_dir = Path(out_dir) if out_dir else EDA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    numeric_cols = ["amount", "risk_score", "iqr_score", "kmeans_score",
                    "if_score", "lof_score", "models_flagged", "rules_triggered"]
    cat_cols = ["department", "category", "payment_method", "risk_level"]

    result = {
        "shape": {"rows": len(df), "columns": len(df.columns)},
        "numeric_summary": _numeric_summary(df, numeric_cols),
        "categorical_summary": _categorical_summary(df, cat_cols),
        "correlation": _correlation_matrix(df, ["amount", "risk_score", "iqr_score",
                                                 "kmeans_score", "if_score", "lof_score"]),
        "outlier_profile": _outlier_profile(df),
    }

    # Missing values report
    missing = df.isna().sum().reset_index()
    missing.columns = ["column", "missing_count"]
    missing["missing_pct"] = (missing["missing_count"] / max(len(df), 1) * 100).round(2)
    result["missing_values"] = missing[missing["missing_count"] > 0]

    # Write CSVs
    if not result["numeric_summary"].empty:
        result["numeric_summary"].to_csv(out_dir / "numeric_summary.csv", index=False)
    if not result["categorical_summary"].empty:
        result["categorical_summary"].to_csv(out_dir / "categorical_summary.csv", index=False)
    if not result["correlation"].empty:
        result["correlation"].to_csv(out_dir / "correlation_matrix.csv")
    if not result["outlier_profile"].empty:
        result["outlier_profile"].to_csv(out_dir / "outlier_profile.csv", index=False)
    if not result["missing_values"].empty:
        result["missing_values"].to_csv(out_dir / "missing_values.csv", index=False)

    # Plain text summary
    lines = ["EDA SUMMARY", "=" * 50,
             f"Rows: {len(df)}  Columns: {len(df.columns)}",
             "", "Missing values:"]
    if result["missing_values"].empty:
        lines.append("  none")
    else:
        for _, r in result["missing_values"].iterrows():
            lines.append(f"  {r['column']}: {r['missing_count']} ({r['missing_pct']}%)")
    lines += ["", "Numeric overview:"]
    if not result["numeric_summary"].empty:
        for _, r in result["numeric_summary"].iterrows():
            lines.append(f"  {r['column']}: mean={r['mean']} median={r['median']} "
                         f"skew={r['skew']} std={r['std']}")
    lines += ["", "Outliers by category (IQR 1.5x):"]
    if not result["outlier_profile"].empty:
        for _, r in result["outlier_profile"].iterrows():
            lines.append(f"  {r['category']}: {r['outliers_high'] + r['outliers_low']} "
                         f"({r['outlier_pct']}%) above {r['upper_fence']}")
    (out_dir / "eda_summary.txt").write_text("\n".join(lines), encoding="utf-8")

    # Visualizations (rubric 1.1)
    result["plots"] = _plot_visualizations(df, out_dir, verbose)

    if verbose:
        print("\n".join(lines))
        print(f"\nEDA outputs written to: {out_dir}")

    return result
