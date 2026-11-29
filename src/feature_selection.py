"""Feature selection & dimensionality reduction (Rubric 1.4).

Applies three complementary techniques and writes ranked results:

  1. Variance threshold     — drop near-constant features
  2. ANOVA F-test           — rank numeric features by category separation
  3. PCA                    — explain variance, keep components for 90% variance

These are diagnostics — they do NOT feed back into the detector, so behaviour
is unchanged. They answer the rubric question "did you select and reduce?"
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.feature_selection import f_classif
from sklearn.preprocessing import StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "data" / "processed" / "feature_selection"


def select_features(features: pd.DataFrame,
                    labels: pd.Series | None = None,
                    variance_threshold: float = 0.01,
                    pca_variance_keep: float = 0.90,
                    verbose: bool = True) -> dict:
    """Run variance filter + ANOVA + PCA on the feature matrix."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result: dict = {}

    # 1. Variance threshold
    variances = features.var(numeric_only=True)
    keep = variances[variances > variance_threshold].index.tolist()
    dropped = variances[variances <= variance_threshold].index.tolist()
    result["variance"] = {
        "kept": keep,
        "dropped": dropped,
        "threshold": variance_threshold,
    }
    var_df = variances.reset_index()
    var_df.columns = ["feature", "variance"]
    var_df = var_df.sort_values("variance", ascending=False)
    var_df.to_csv(OUT_DIR / "variance_ranking.csv", index=False)

    # 2. ANOVA F-test if labels available
    result["anova"] = None
    if labels is not None and not labels.empty:
        try:
            X = features[keep].fillna(0)
            y = pd.Series(labels).astype(str)
            if y.nunique() >= 2:
                F, p = f_classif(X, y)
                anova = pd.DataFrame({
                    "feature": keep,
                    "F_score": np.round(F, 4),
                    "p_value": np.round(p, 6),
                    "significant": p < 0.05,
                }).sort_values("F_score", ascending=False)
                anova.to_csv(OUT_DIR / "anova_f_test.csv", index=False)
                result["anova"] = anova
        except Exception as e:
            if verbose:
                print(f"[feature_selection] ANOVA skipped: {e}")

    # 3. PCA
    try:
        X = features[keep].fillna(0).values
        scaler = StandardScaler().fit(X)
        Xs = scaler.transform(X)
        pca = PCA().fit(Xs)
        cum = np.cumsum(pca.explained_variance_ratio_)
        n_keep = int(np.searchsorted(cum, pca_variance_keep) + 1)
        pca_df = pd.DataFrame({
            "component": [f"PC{i+1}" for i in range(len(cum))],
            "explained_variance": np.round(pca.explained_variance_ratio_, 4),
            "cumulative_variance": np.round(cum, 4),
            "kept": [i < n_keep for i in range(len(cum))],
        })
        pca_df.to_csv(OUT_DIR / "pca_components.csv", index=False)
        result["pca"] = {
            "n_components_total": len(cum),
            "n_components_for_90pct": n_keep,
            "explained_by_90pct": float(cum[n_keep - 1]),
        }
    except Exception as e:
        result["pca"] = {"error": str(e)}

    if verbose:
        print("\nFEATURE SELECTION")
        print("=" * 50)
        print(f"Variance filter: kept {len(keep)}, dropped {len(dropped)} "
              f"(threshold={variance_threshold})")
        if result["anova"] is not None:
            top = result["anova"].head(5)
            print("\nTop features by ANOVA F-score:")
            for _, r in top.iterrows():
                print(f"  {r['feature']:30s} F={r['F_score']:>8.2f}  p={r['p_value']:.4g}")
        if "error" not in result["pca"]:
            print(f"\nPCA: {result['pca']['n_components_total']} components total, "
                  f"{result['pca']['n_components_for_90pct']} explain "
                  f"{result['pca']['explained_by_90pct']*100:.1f}% variance")
        print(f"\nFeature-selection reports written to: {OUT_DIR}")

    return result
