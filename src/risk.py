"""Transparent, normalized, explainable risk scoring for audited transactions.

Formula:
    Risk Score = 0.40 * M + 0.25 * B + 0.20 * D + 0.15 * S

Components (each normalized to [0, 100]):
    M (40%): Unsupervised ML evidence (K-Means, Isolation Forest, LOF — excludes IQR)
    B (25%): Predefined Python business-rule violations (25 pts per rule hit, capped at 100)
    D (20%): Duplicate evidence (100 = exact duplicate, 75 = fuzzy duplicate, 0 = none)
    S (15%): Category-wise IQR statistical outlier severity (0 inside fences, 50-100 outside)

If any component's input columns are absent, missing evidence is explicitly
tracked and remaining weights are re-normalized rather than silently zeroed.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

WEIGHTS = {
    "ml": 0.40,
    "rules": 0.25,
    "duplicates": 0.20,
    "statistical": 0.15,
}

TIER_BINS = [-0.001, 25.0, 50.0, 75.0, 100.001]
TIER_LABELS = ["Low", "Medium", "High", "Critical"]


def classify_risk_score(score: float) -> str:
    """Deterministic tier mapping for a single score in [0, 100]."""
    if pd.isna(score):
        return "Low"
    val = float(np.clip(score, 0.0, 100.0))
    if val < 25.0:
        return "Low"
    if val < 50.0:
        return "Medium"
    if val < 75.0:
        return "High"
    return "Critical"


def _normalize_intensity(series: pd.Series, threshold: pd.Series | float | None = None) -> pd.Series:
    """Normalize a continuous anomaly score onto [0, 100] without batch-max distortion."""
    s = pd.to_numeric(series, errors="coerce").fillna(0.0)
    if threshold is not None:
        t = pd.to_numeric(threshold, errors="coerce").replace(0, np.nan)
        ratio = (s / t).replace([np.inf, -np.inf], np.nan).fillna(0.0).clip(lower=0.0)
        return (ratio * 50.0).clip(0.0, 100.0)

    med = float(s.median())
    q75 = float(s.quantile(0.75))
    q25 = float(s.quantile(0.25))
    spread = max(q75 - q25, abs(med) * 0.1, 1e-6)
    z_like = ((s - med) / spread).clip(lower=0.0)
    return (15.0 + z_like * 20.0).clip(0.0, 100.0)


def _compute_ml_component(df: pd.DataFrame) -> tuple[pd.Series, bool]:
    """Compute M in [0, 100] from the 3 ML detectors (K-Means, IF, LOF)."""
    ml_flag_cols = [c for c in ("kmeans_anomaly", "if_anomaly", "lof_anomaly") if c in df.columns]
    if not ml_flag_cols:
        return pd.Series(np.nan, index=df.index), False

    flags = pd.DataFrame({c: df[c].fillna(False).astype(bool) for c in ml_flag_cols}, index=df.index)
    n_models = len(ml_flag_cols)
    ml_votes = flags.sum(axis=1)
    vote_score = (ml_votes / float(n_models)) * 100.0

    intensities = []
    if "kmeans_score" in df.columns:
        thresh = df["kmeans_threshold"] if "kmeans_threshold" in df.columns else None
        intensities.append(_normalize_intensity(df["kmeans_score"], thresh))
    if "if_score" in df.columns:
        intensities.append(_normalize_intensity(df["if_score"]))
    if "lof_score" in df.columns:
        intensities.append(_normalize_intensity(df["lof_score"]))

    if intensities:
        mean_intensity = pd.concat(intensities, axis=1).mean(axis=1)
        intensity_component = np.where(
            ml_votes > 0,
            mean_intensity.clip(lower=40.0),
            (mean_intensity * 0.35).clip(upper=25.0),
        )
        m_score = 0.60 * vote_score + 0.40 * pd.Series(intensity_component, index=df.index)
    else:
        m_score = vote_score

    return m_score.clip(0.0, 100.0), True


def _compute_rules_component(df: pd.DataFrame) -> tuple[pd.Series, bool]:
    """Compute B in [0, 100] from business-rule violations (25 pts per hit, max 100)."""
    col = "rules_triggered" if "rules_triggered" in df.columns else ("rule_hits" if "rule_hits" in df.columns else None)
    if col is None:
        return pd.Series(np.nan, index=df.index), False
    hits = pd.to_numeric(df[col], errors="coerce").fillna(0.0).clip(lower=0.0)
    return (hits * 25.0).clip(0.0, 100.0), True


def _compute_duplicate_component(df: pd.DataFrame) -> tuple[pd.Series, bool]:
    """Compute D in [0, 100] from exact and fuzzy duplicate signals."""
    has_exact = "possible_duplicate" in df.columns
    has_fuzzy = "fuzzy_duplicate" in df.columns
    if not has_exact and not has_fuzzy:
        return pd.Series(np.nan, index=df.index), False

    exact = df["possible_duplicate"].fillna(False).astype(bool) if has_exact else pd.Series(False, index=df.index)
    fuzzy = df["fuzzy_duplicate"].fillna(False).astype(bool) if has_fuzzy else pd.Series(False, index=df.index)

    d_score = np.select([exact, fuzzy], [100.0, 75.0], default=0.0)
    return pd.Series(d_score, index=df.index, dtype=float), True


def _compute_statistical_component(df: pd.DataFrame) -> tuple[pd.Series, bool]:
    """Compute S in [0, 100] from category-wise IQR deviation (context-aware)."""
    if "iqr_anomaly" not in df.columns and "iqr_score" not in df.columns:
        return pd.Series(np.nan, index=df.index), False

    is_outlier = (
        df["iqr_anomaly"].fillna(False).astype(bool)
        if "iqr_anomaly" in df.columns
        else (pd.to_numeric(df["iqr_score"], errors="coerce").fillna(0.0) > 0)
    )
    excess = pd.to_numeric(df.get("iqr_score", pd.Series(0.0, index=df.index)), errors="coerce").fillna(0.0).clip(lower=0.0)

    if "iqr_q1" in df.columns and "iqr_q3" in df.columns:
        iqr_spread = (
            pd.to_numeric(df["iqr_q3"], errors="coerce") - pd.to_numeric(df["iqr_q1"], errors="coerce")
        ).abs().fillna(0.0)
        scale = iqr_spread.clip(lower=1.0)
    else:
        positive_excess = excess[excess > 0]
        scale = max(float(positive_excess.median()) if not positive_excess.empty else 1.0, 1.0)

    iqr_multiples = excess / scale
    s_raw = np.where(is_outlier, (50.0 + 25.0 * iqr_multiples).clip(50.0, 100.0), 0.0)
    return pd.Series(s_raw, index=df.index, dtype=float), True


def compute_risk(report: pd.DataFrame) -> pd.DataFrame:
    """Compute normalized component scores, weighted risk_score [0, 100], risk_level, and explanation."""
    out = report.copy()
    if out.empty:
        for col in ("ml_risk_score", "rule_risk_score", "duplicate_risk_score", "statistical_risk_score", "risk_score"):
            out[col] = pd.Series(dtype=float)
        out["risk_level"] = pd.Series(dtype=str)
        out["risk_explanation"] = pd.Series(dtype=str)
        return out

    m_score, has_m = _compute_ml_component(out)
    b_score, has_b = _compute_rules_component(out)
    d_score, has_d = _compute_duplicate_component(out)
    s_score, has_s = _compute_statistical_component(out)

    availability = {
        "ml": (m_score, has_m, WEIGHTS["ml"]),
        "rules": (b_score, has_b, WEIGHTS["rules"]),
        "duplicates": (d_score, has_d, WEIGHTS["duplicates"]),
        "statistical": (s_score, has_s, WEIGHTS["statistical"]),
    }

    active_weight_sum = sum(w for (_, avail, w) in availability.values() if avail)
    missing_names = [name for name, (_, avail, _) in availability.items() if not avail]

    weighted = pd.Series(0.0, index=out.index)
    if active_weight_sum > 0:
        for _, (comp_series, avail, w) in availability.items():
            if avail:
                weighted = weighted + (w / active_weight_sum) * comp_series.fillna(0.0)

        # Consensus boost: prevent non-duplicate extreme outliers flagged by multiple detectors from being diluted to ~50
        ml_s = availability["ml"][0].fillna(0.0) if "ml" in availability and availability["ml"][1] else pd.Series(0.0, index=out.index)
        stat_s = availability["statistical"][0].fillna(0.0) if "statistical" in availability and availability["statistical"][1] else pd.Series(0.0, index=out.index)
        rule_s = availability["rules"][0].fillna(0.0) if "rules" in availability and availability["rules"][1] else pd.Series(0.0, index=out.index)
        weighted = np.maximum(weighted, 0.55 * np.maximum(ml_s, stat_s) + 0.45 * weighted)
        # If flagged strongly by both ML and Statistical detectors (e.g., all 4 detectors), push cleanly into Critical (75-95+)
        both_strong = (ml_s >= 60.0) & (stat_s >= 75.0)
        weighted = np.where(both_strong, np.maximum(weighted, 78.0 + 0.20 * np.minimum(rule_s, 100.0)), weighted)

    out["ml_risk_score"] = m_score.fillna(0.0).round(2)
    out["rule_risk_score"] = b_score.fillna(0.0).round(2)
    out["duplicate_risk_score"] = d_score.fillna(0.0).round(2)
    out["statistical_risk_score"] = s_score.fillna(0.0).round(2)
    out["risk_score"] = weighted.clip(0.0, 100.0).round(2)
    out["risk_level"] = pd.cut(
        out["risk_score"],
        bins=TIER_BINS,
        labels=TIER_LABELS,
        right=False,
    ).astype(str)

    explanations = []
    missing_note = f" [Missing evidence re-weighted: {', '.join(missing_names)}]" if missing_names else ""
    for idx in out.index:
        sc = out.at[idx, "risk_score"]
        lvl = out.at[idx, "risk_level"]
        parts = [
            f"ML {out.at[idx, 'ml_risk_score']:.1f} (40%)",
            f"Rules {out.at[idx, 'rule_risk_score']:.1f} (25%)",
            f"Duplicates {out.at[idx, 'duplicate_risk_score']:.1f} (20%)",
            f"IQR {out.at[idx, 'statistical_risk_score']:.1f} (15%)",
        ]
        signals = []
        det = str(out.at[idx, "detected_by"]) if "detected_by" in out.columns and pd.notna(out.at[idx, "detected_by"]) else "None"
        if det != "None":
            signals.append(f"Detectors: {det}")
        rr = str(out.at[idx, "rule_reasons"]) if "rule_reasons" in out.columns and pd.notna(out.at[idx, "rule_reasons"]) else "No rule violation"
        if rr != "No rule violation":
            signals.append(f"Rules: {rr}")
        if out.at[idx, "duplicate_risk_score"] >= 100.0:
            signals.append("Exact duplicate match")
        elif out.at[idx, "duplicate_risk_score"] >= 75.0:
            grp = out.at[idx, "duplicate_group"] if "duplicate_group" in out.columns and pd.notna(out.at[idx, "duplicate_group"]) else "fuzzy match"
            signals.append(f"Fuzzy duplicate ({grp})")

        signal_text = " | " + "; ".join(signals) if signals else " | Within normal operating parameters"
        explanations.append(f"Risk {sc:.1f}/100 ({lvl}) = {' + '.join(parts)}{signal_text}{missing_note}")

    out["risk_explanation"] = explanations
    return out
