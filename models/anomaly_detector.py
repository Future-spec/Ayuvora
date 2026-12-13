"""
AyuOra - Anomaly Detector (Step 3: Early-Warning Detector)

Two-layer detection per hexagon per day:

Layer 1 (Statistical baseline): Z-score of today's 3-day moving sum vs
historical same-weekday mean/std. Flags when score crosses a threshold.

Layer 2 (Multi-signal ML): IsolationForest on normalized features
(clinic_visits_z, otc_sales_z, lab_positivity_rate, neighbor_avg_z) to
produce a 0-100 Outbreak Risk Score per hexagon.

Run:  python models/anomaly_detector.py
"""

import os
import json
import numpy as np
import pandas as pd
DATA_DIR = os.path.join("data", "clean")
OUT_DIR = os.path.join("models", "output")
os.makedirs(OUT_DIR, exist_ok=True)

Z_SCORE_THRESHOLD = 3.0          # Layer 1 alert threshold (stricter)
WINDOW_DAYS = 3                  # Moving sum window
RISK_TOP_PCT = 0.05              # Top 5% of cells flagged as Layer 2 anomalies
RISK_SCORE_THRESHOLD = 75        # Layer 2 risk score alert threshold
BASELINE_DAYS = 60               # Use first 60 days as clean historical baseline


def load_data():
    syndromic = pd.read_csv(os.path.join(DATA_DIR, "syndromic_and_ehr.csv"))
    lab = pd.read_csv(os.path.join(DATA_DIR, "lab_tests.csv"))
    zones = pd.read_csv(os.path.join(DATA_DIR, "zone_info.csv"))
    ground_truth_path = os.path.join(DATA_DIR, "outbreak_ground_truth.json")
    if os.path.exists(ground_truth_path):
        with open(ground_truth_path) as f:
            ground_truth = json.load(f)
    else:
        ground_truth = {"affected_cells": [], "start_date": None, "duration_days": 0}
    return syndromic, lab, zones, ground_truth


def aggregate_daily(syndromic, lab):
    """
    Aggregate to one row per (date, h3_cell) with all signals combined.
    """
    # Clinic visits + OTC per cell/day (sum across symptoms)
    synd_daily = (
        syndromic.groupby(["date", "h3_cell"])
        .agg(clinic_visits=("clinic_visits", "sum"),
             otc_med_units=("otc_med_units", "sum"))
        .reset_index()
    )

    # Lab positivity per cell/day
    lab_daily = lab.groupby(["date", "h3_cell"]).agg(
        tests_done=("tests_done", "sum"),
        tests_positive=("tests_positive", "sum"),
    ).reset_index()
    lab_daily["lab_positivity_rate"] = np.where(
        lab_daily["tests_done"] > 0,
        lab_daily["tests_positive"] / lab_daily["tests_done"],
        0.0,
    )

    daily = synd_daily.merge(lab_daily, on=["date", "h3_cell"], how="outer")
    daily = daily.fillna(0)
    daily["date"] = pd.to_datetime(daily["date"])
    daily = daily.sort_values(["h3_cell", "date"]).reset_index(drop=True)
    return daily


def add_z_scores(daily):
    """
    Layer 1: Z-score of 3-day moving sum vs historical same-weekday baseline.
    Baseline computed from the first BASELINE_DAYS only (clean period).
    If fewer than BASELINE_DAYS exist, uses all available data as baseline.
    """
    daily = daily.copy()
    daily["weekday"] = daily["date"].dt.day_of_week

    daily["visits_3d_sum"] = (
        daily.groupby("h3_cell")["clinic_visits"]
        .transform(lambda s: s.rolling(WINDOW_DAYS, min_periods=1).sum())
    )

    # Determine baseline period: first BASELINE_DAYS, or all data if shorter
    per_cell_counts = daily.groupby("h3_cell").cumcount()
    baseline_mask = per_cell_counts < min(BASELINE_DAYS, per_cell_counts.max() + 1)
    baseline = daily[baseline_mask]

    baseline_stats = (
        baseline.groupby(["h3_cell", "weekday"])["visits_3d_sum"]
        .agg(["mean", "std"])
        .reset_index()
    )
    baseline_stats["std"] = baseline_stats["std"].fillna(0).replace(0, 1.0)

    daily = daily.merge(baseline_stats, on=["h3_cell", "weekday"], how="left")

    daily["z_score"] = (
        (daily["visits_3d_sum"] - daily["mean"]) / daily["std"]
    )
    daily["z_score"] = daily["z_score"].fillna(0)

    daily["layer1_alert"] = daily["z_score"] > Z_SCORE_THRESHOLD
    return daily


def add_neighbor_features(daily, zones):
    """
    Add neighbor-average z-score feature (spatial context).
    Uses geographic proximity via cell id prefix grouping as a proxy
    for H3 adjacency when h3 library is unavailable.
    """
    daily = daily.copy()
    # Group cells by first 8 chars as a coarse "neighborhood" proxy
    daily["cell_group"] = daily["h3_cell"].astype(str).str[:8]

    daily["neighbor_avg_z"] = (
        daily.groupby(["cell_group", "date"])["z_score"]
        .transform("mean")
        .fillna(0)
    )
    return daily


def isolation_forest_score(X, n_trees=50, sample_size=256, random_state=42):
    """
    Pure-numpy Isolation Forest approximation.

    Builds n_trees isolation trees. Each tree recursively splits a random
    feature at a random value between min and max. Anomalous points are
    isolated faster (shorter path length). Returns anomaly scores where
    higher = more anomalous.
    """
    rng = np.random.RandomState(random_state)
    n_samples, n_features = X.shape
    sample_size = min(sample_size, n_samples)

    def c(n):
        if n <= 2:
            return 1.0
        return 2.0 * (np.log(n - 1) + 0.5772156649) - 2.0 * (n - 1) / n

    tree_depths = np.zeros(n_samples)

    for _ in range(n_trees):
        idx = rng.choice(n_samples, size=sample_size, replace=False)
        X_sub = X[idx]

        def traverse(indices, depth):
            if len(indices) <= 1 or depth >= 20:
                return depth + c(len(indices))
            feat = rng.randint(n_features)
            col = X_sub[indices, feat]
            if col.min() == col.max():
                return depth + c(len(indices))
            split = rng.uniform(col.min(), col.max())
            left_mask = col <= split
            left_idx = indices[left_mask]
            right_idx = indices[~left_mask]
            if len(left_idx) == 0 or len(right_idx) == 0:
                return depth + c(len(indices))
            return 0.5 * (traverse(left_idx, depth + 1) + traverse(right_idx, depth + 1))

        all_idx = np.arange(sample_size)
        depths = traverse(all_idx, 0)
        tree_depths[idx] += depths / sample_size

    avg_depth = tree_depths / n_trees
    scores = 2.0 ** (-avg_depth / c(n_samples))
    return scores


def train_anomaly_scorer(daily):
    """
    Layer 2: Multi-signal anomaly scoring (pure-numpy Isolation Forest approx).
    Returns daily dataframe with risk_score (0-100) and layer2_anomaly flag.
    """
    feature_cols = ["clinic_visits", "otc_med_units", "lab_positivity_rate",
                    "z_score", "neighbor_avg_z"]
    X = daily[feature_cols].copy()

    # Robust normalization (median + IQR) to resist outlier skew
    median = X.median()
    iqr = X.quantile(0.75) - X.quantile(0.25)
    iqr = iqr.replace(0, 1.0)
    X_norm = (X - median) / iqr
    X_np = X_norm.values

    scores = isolation_forest_score(X_np)

    daily = daily.copy()
    daily["raw_anomaly_score"] = scores

    # Convert to 0-100 risk score
    s_min, s_max = scores.min(), scores.max()
    if s_max > s_min:
        daily["risk_score"] = ((scores - s_min) / (s_max - s_min) * 100).round(1)
    else:
        daily["risk_score"] = 0.0

    # Flag top RISK_TOP_PCT as anomalies
    threshold = np.percentile(scores, 100 * (1 - RISK_TOP_PCT))
    daily["layer2_anomaly"] = scores >= threshold
    return daily


def evaluate(daily, ground_truth):
    """
    Compare detected alerts against injected outbreak ground truth.
    Evaluation only on days >= BASELINE_DAYS (post-baseline period).
    Handles missing ground truth gracefully (Parth's real data).
    """
    affected_cells = set(str(c) for c in ground_truth.get("affected_cells", []))
    start_date = ground_truth.get("start_date")
    outbreak_start = pd.Timestamp(start_date) if start_date else None

    daily = daily.copy()
    daily["h3_cell"] = daily["h3_cell"].astype(str)
    daily["date"] = pd.to_datetime(daily["date"])

    # Only evaluate post-baseline period (or all data if shorter than baseline)
    max_cumcount = daily.groupby("h3_cell").cumcount().max()
    baseline_cutoff = min(BASELINE_DAYS, max_cumcount + 1)
    eval_mask = daily.groupby("h3_cell").cumcount() >= baseline_cutoff
    daily_eval = daily[eval_mask].copy()

    # Alert: Layer 1 statistical spike, OR Layer 2 high risk with statistical support
    daily_eval["alert"] = daily_eval["layer1_alert"] | \
                          ((daily_eval["risk_score"] >= RISK_SCORE_THRESHOLD) &
                           (daily_eval["z_score"] > 1.5))

    # True positives: alert in affected cell on/after outbreak start
    if outbreak_start is not None and affected_cells:
        tp_mask = daily_eval["alert"] & daily_eval["h3_cell"].isin(affected_cells) & \
                  (daily_eval["date"] >= outbreak_start)
    else:
        tp_mask = daily_eval["alert"] & False  # no ground truth -> no TPs
    tp = int(tp_mask.sum())

    # False positives: alert not in affected cell OR before outbreak
    fp_mask = daily_eval["alert"] & (~tp_mask)
    fp = int(fp_mask.sum())

    # Total actual outbreak cell-days
    if outbreak_start is not None and affected_cells:
        duration = ground_truth.get("duration_days", 0)
        outbreak_end = outbreak_start + pd.Timedelta(days=duration)
        actual_mask = daily_eval["h3_cell"].isin(affected_cells) & \
                      (daily_eval["date"] >= outbreak_start) & \
                      (daily_eval["date"] < outbreak_end)
        actual = int(actual_mask.sum())
    else:
        actual = 0

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / actual if actual > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

    # Detection lead time: first alert date in affected cells vs outbreak start
    alert_dates = daily_eval.loc[tp_mask, "date"]
    if len(alert_dates) > 0 and outbreak_start is not None:
        first_alert = alert_dates.min()
        lead_time = int((outbreak_start - first_alert).days)
    else:
        lead_time = None

    # False alerts per week (in non-outbreak cells during eval period)
    if affected_cells:
        non_outbreak = daily_eval[~daily_eval["h3_cell"].isin(affected_cells)]
    else:
        non_outbreak = daily_eval
    fp_weeks = max(len(non_outbreak["date"].unique()) / 7, 1)
    false_alerts_per_week = round(fp / fp_weeks, 2)

    return {
        "true_positives": tp,
        "false_positives": fp,
        "actual_outbreak_cell_days": actual,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1_score": round(f1, 3),
        "detection_lead_time_days": lead_time,
        "false_alerts_per_week": false_alerts_per_week,
        "outbreak_start_date": ground_truth.get("start_date"),
    }


def main():
    print("=" * 60)
    print("AyuOra Anomaly Detector")
    print("=" * 60)

    syndromic, lab, zones, ground_truth = load_data()
    print(f"[Load] {len(syndromic)} syndromic rows, {len(lab)} lab rows, {len(zones)} zones")

    daily = aggregate_daily(syndromic, lab)
    print(f"[Aggregate] {len(daily)} daily cell records")

    daily = add_z_scores(daily)
    print(f"[Layer 1] Z-score alerts: {int(daily['layer1_alert'].sum())}")

    daily = add_neighbor_features(daily, zones)
    daily = train_anomaly_scorer(daily)
    print(f"[Layer 2] Anomaly-scorer flags: {int(daily['layer2_anomaly'].sum())}")

    metrics = evaluate(daily, ground_truth)
    print("-" * 60)
    print("Evaluation Metrics:")
    for k, v in metrics.items():
        print(f"  {k}: {v}")

    # Save outputs
    daily_path = os.path.join(OUT_DIR, "daily_risk_scores.csv")
    daily.to_csv(daily_path, index=False)
    metrics_path = os.path.join(OUT_DIR, "evaluation_metrics.json")
    with open(metrics_path, "w") as f:
        json.dump(metrics, f, indent=2)

    print("-" * 60)
    print(f"Saved: {daily_path}")
    print(f"Saved: {metrics_path}")
    print("=" * 60)
    print("Step 3 complete. Next: cluster & spread graph.")


if __name__ == "__main__":
    main()
