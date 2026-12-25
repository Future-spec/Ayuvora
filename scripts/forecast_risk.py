"""Generate 7-day risk forecasts from an analysis session's risk_scores_daily.csv.

Reads AYUVORA_PROCESSED_DIR (defaults to data/processed). Writes
forecast_risk.json into that same directory.
"""

from __future__ import annotations

import csv
import json
import math
import os
import statistics
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys_path = ROOT
import sys
sys.path.insert(0, str(ROOT))

PROCESSED_DIR = Path(os.environ.get("AYUVORA_PROCESSED_DIR", ROOT / "data" / "processed"))

RISK_FILE = PROCESSED_DIR / "risk_scores_daily.csv"
OUTPUT_FILE = PROCESSED_DIR / "forecast_risk.json"

HORIZON = 7
MIN_HISTORY = 28
MAX_BACKTEST_WINDOWS = 8
CLASSIFICATIONS = ((80, "CRITICAL"), (60, "HIGH"), (30, "MODERATE"))


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def parse_date(value: str) -> date:
    return date.fromisoformat(value.strip())


def number(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        result = float(text)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(result):
        return None
    return result


def classify(score: float) -> str:
    if score < 30:
        return "LOW"
    if score < 60:
        return "MODERATE"
    if score < 80:
        return "HIGH"
    return "CRITICAL"


def clamp(value: float, lower: float = 0.0, upper: float = 100.0) -> float:
    return max(lower, min(upper, value))


def fit_holt(scores: list[float]):
    """Fit a fast least-squares linear trend to the recent risk scores.

    The function name is kept for compatibility with the risk payload.
    A closed-form fit avoids the heavy model refits that stalled the API on
    small Render instances.
    """
    if len(scores) < MIN_HISTORY:
        return None
    window = scores[-min(len(scores), 56):]
    n = len(window)
    mean_x = (n - 1) / 2
    mean_y = sum(window) / n
    denominator = sum((x - mean_x) ** 2 for x in range(n))
    if denominator == 0:
        return None
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(range(n), window)) / denominator
    level = mean_y + slope * mean_x
    forecast = [clamp(level + slope * (step + 1)) for step in range(HORIZON)]
    return {
        "alpha": None,
        "beta": None,
        "level": level,
        "trend": slope,
        "forecast": forecast,
    }


def backtest(scores: list[float]) -> dict[str, Any]:
    n = len(scores)
    horizon = HORIZON
    min_train = MIN_HISTORY
    holt_abs: list[float] = []
    holt_sq: list[float] = []
    naive_abs: list[float] = []
    naive_sq: list[float] = []
    windows = 0
    last_origin = n - horizon
    available = max(0, last_origin - min_train + 1)
    step = max(1, available // MAX_BACKTEST_WINDOWS) if available else 1
    origins = list(range(min_train, last_origin + 1, step)) if available else []
    if origins and origins[-1] != last_origin:
        origins.append(last_origin)
    for t in origins:
        train = scores[:t]
        actual = scores[t:t + horizon]
        holt_fit = fit_holt(train)
        if holt_fit is None:
            holt_fc = [train[-1]] * horizon
        else:
            holt_fc = holt_fit["forecast"]
        naive_fc = [train[-1]] * horizon
        for a, p in zip(actual, holt_fc):
            holt_abs.append(abs(a - p))
            holt_sq.append((a - p) ** 2)
        for a, p in zip(actual, naive_fc):
            naive_abs.append(abs(a - p))
            naive_sq.append((a - p) ** 2)
        windows += 1

    if windows == 0:
        return {
            "windows": 0,
            "sufficient_data": False,
            "holt_mae": None,
            "holt_rmse": None,
            "naive_mae": None,
            "naive_rmse": None,
        }
    holt_mae = sum(holt_abs) / len(holt_abs)
    holt_rmse = math.sqrt(sum(holt_sq) / len(holt_sq))
    naive_mae = sum(naive_abs) / len(naive_abs)
    naive_rmse = math.sqrt(sum(naive_sq) / len(naive_sq))
    return {
        "windows": windows,
        "sufficient_data": True,
        "holt_mae": round(holt_mae, 3),
        "holt_rmse": round(holt_rmse, 3),
        "naive_mae": round(naive_mae, 3),
        "naive_rmse": round(naive_rmse, 3),
        "holt_errors": holt_abs,
        "naive_errors": naive_abs,
    }


def escalation_text(current: float | None, forecasts: list[float]) -> str | None:
    if current is None or not forecasts:
        return None
    current_cat = classify(current)
    highest = max(forecasts)
    highest_cat = classify(highest)
    order = {"LOW": 0, "MODERATE": 1, "HIGH": 2, "CRITICAL": 3}
    if order[highest_cat] > order[current_cat]:
        return f"Risk may escalate from {current_cat} to {highest_cat} during the forecast horizon."
    if order[highest_cat] < order[current_cat]:
        return f"Risk may ease from {current_cat} to {highest_cat} during the forecast horizon."
    return f"No category escalation expected; risk remains {current_cat}."


def main() -> None:
    if not RISK_FILE.exists():
        result = {"available": False, "status": "unavailable", "error": f"Missing {RISK_FILE}", "areas": {}}
        OUTPUT_FILE.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return

    rows = read_rows(RISK_FILE)
    # group by area
    by_area: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_area.setdefault(row["area_id"], []).append(row)

    area_names: dict[str, str] = {}
    for row in rows:
        area_names[row["area_id"]] = row.get("area_name") or row["area_id"]

    areas_out: dict[str, Any] = {}
    overall_available = False

    for area_id, area_rows in by_area.items():
        area_rows.sort(key=lambda r: r["date"])
        dates_all = [r["date"] for r in area_rows]
        scores_all = [number(r.get("overall_risk_score")) for r in area_rows]
        area_name = area_names.get(area_id, area_id)

        # usable observations: non-null scores
        usable_dates = [d for d, s in zip(dates_all, scores_all) if s is not None]
        usable_scores = [s for s in scores_all if s is not None]

        # validate consecutiveness
        consecutive = True
        if len(usable_dates) >= 2:
            parsed = [parse_date(d) for d in usable_dates]
            for i in range(1, len(parsed)):
                if parsed[i] != parsed[i - 1] + timedelta(days=1):
                    consecutive = False
                    break

        insufficient = (len(usable_scores) < MIN_HISTORY) or (not consecutive)

        # backtesting
        bt = backtest(usable_scores) if len(usable_scores) >= MIN_HISTORY else {
            "windows": 0, "sufficient_data": False,
            "holt_mae": None, "holt_rmse": None,
            "naive_mae": None, "naive_rmse": None,
        }
        if consecutive is False:
            bt["sufficient_data"] = False

        # model selection
        selected_model = "holt_linear_trend"
        holt_errors = bt.get("holt_errors")
        naive_errors = bt.get("naive_errors")
        if bt.get("sufficient_data"):
            if bt["naive_mae"] is not None and bt["holt_mae"] is not None and bt["naive_mae"] < bt["holt_mae"]:
                selected_model = "naive_persistence"

        current_score = scores_all[-1] if scores_all else None
        last_date = parse_date(dates_all[-1]) if dates_all else None

        forecast_dates = []
        forecast_scores = []
        level = None
        trend = None
        alpha = None
        beta = None
        model_name = "Least-squares linear trend"
        uncertainty = {"available": False, "reason": "Insufficient historical forecast errors."}

        if insufficient:
            status = "insufficient_history"
        else:
            if selected_model == "holt_linear_trend":
                holt_result = fit_holt(usable_scores)
                if holt_result is None:
                    selected_model = "naive_persistence"
                else:
                    level = holt_result["level"]
                    trend = holt_result["trend"]
                    alpha = holt_result["alpha"]
                    beta = holt_result["beta"]
                    forecast_scores = holt_result["forecast"]
            if selected_model == "naive_persistence":
                model_name = "Naive persistence (most recent observed risk score)"
                if level is None:
                    level = usable_scores[-1]
                trend = 0.0
                alpha = None
                beta = None
                forecast_scores = [clamp(usable_scores[-1])] * HORIZON
            else:
                model_name = "Least-squares linear trend"

            if last_date is not None:
                forecast_dates = [(last_date + timedelta(days=i + 1)).isoformat() for i in range(HORIZON)]

            # uncertainty
            errors = holt_errors if selected_model == "holt_linear_trend" else naive_errors
            if errors and len(errors) >= 7:
                std = statistics.stdev(errors)
                margin = 1.96 * std
                lower = [clamp(s - margin) for s in forecast_scores]
                upper = [clamp(s + margin) for s in forecast_scores]
                uncertainty = {
                    "available": True,
                    "method": "Empirical 95% interval from rolling-origin backtesting residuals.",
                    "lower": [round(x, 2) for x in lower],
                    "upper": [round(x, 2) for x in upper],
                    "residual_std": round(std, 3),
                    "limitations": "Based on historical backtesting errors; not a calibrated prediction interval and may not cover future shocks.",
                }
            else:
                uncertainty = {
                    "available": False,
                    "reason": "Insufficient historical forecast errors to estimate an empirical interval.",
                }

            status = "available"
            overall_available = True

        forecast_categories = [classify(s) for s in forecast_scores] if forecast_scores else []
        highest_forecast = max(forecast_scores) if forecast_scores else None
        highest_forecast_cat = classify(highest_forecast) if highest_forecast is not None else None

        # clean backtest output (remove raw errors)
        bt_out = {k: v for k, v in bt.items() if k not in ("holt_errors", "naive_errors")}

        areas_out[area_id] = {
            "area_id": area_id,
            "area_name": area_name,
            "status": status,
            "historical": {
                "dates": dates_all,
                "scores": [None if s is None else round(s, 2) for s in scores_all],
            },
            "usable_observations": len(usable_scores),
            "consecutive_history": consecutive,
            "current_risk_score": None if current_score is None else round(current_score, 2),
            "smoothed_level": None if level is None else round(level, 2),
            "daily_trend": None if trend is None else round(trend, 2),
            "smoothing_parameters": (
                None if (alpha is None and beta is None and selected_model != "holt_linear_trend")
                else {"alpha": None if alpha is None else round(alpha, 4), "beta": None if beta is None else round(beta, 4)}
            ),
            "forecast_dates": forecast_dates,
            "forecast_scores": [round(s, 2) for s in forecast_scores],
            "forecast_categories": forecast_categories,
            "highest_forecast_risk": None if highest_forecast is None else round(highest_forecast, 2),
            "highest_forecast_category": highest_forecast_cat,
            "risk_escalation": escalation_text(current_score, forecast_scores),
            "model_name": model_name,
            "backtesting": bt_out,
            "selected_model": selected_model,
            "uncertainty": uncertainty,
            "explanation": build_explanation(model_name, trend, current_score, forecast_scores, bt_out, selected_model),
        }

    result = {
        "available": overall_available,
        "status": "available" if overall_available else "insufficient_history",
        "horizon_days": HORIZON,
        "areas": areas_out,
        "limitations": [
            "Heuristic risk scores are prioritisation indicators, not outbreak probabilities or clinical predictions.",
            "Forecasts are based on historical risk-score trends only.",
            "Uncertainty intervals are empirical and not calibrated prediction intervals.",
        ],
    }
    OUTPUT_FILE.write_text(json.dumps(result, indent=2), encoding="utf-8")


def build_explanation(model_name, trend, current_score, forecast_scores, bt, selected_model):
    if not forecast_scores:
        return "Insufficient history to produce a forecast."
    direction = "stable"
    if trend is not None:
        if trend > 0.5:
            direction = "rising"
        elif trend < -0.5:
            direction = "falling"
    parts = [f"The forecast is {direction}."]
    if trend is not None:
        parts.append(f"Estimated daily trend: {trend:+.2f} risk points per day.")
    if current_score is not None:
        parts.append(f"Current risk score: {current_score:.1f}/100.")
    if forecast_scores:
        parts.append(f"Highest forecast risk: {max(forecast_scores):.1f}/100 ({classify(max(forecast_scores))}).")
    parts.append(f"Model: {model_name}.")
    if bt.get("sufficient_data"):
        selected_mae = bt.get("naive_mae") if selected_model == "naive_persistence" else bt.get("holt_mae")
        selected_rmse = bt.get("naive_rmse") if selected_model == "naive_persistence" else bt.get("holt_rmse")
        parts.append(
            f"Backtesting ({bt.get('windows')} windows): selected model MAE {selected_mae}, "
            f"RMSE {selected_rmse}; linear-trend MAE {bt.get('holt_mae')}, RMSE {bt.get('holt_rmse')}; "
            f"naive MAE {bt.get('naive_mae')}, RMSE {bt.get('naive_rmse')}."
        )
        if selected_model == "naive_persistence":
            parts.append("The naive persistence model performed better in backtesting, so it was selected transparently.")
    else:
        parts.append("Insufficient data for backtesting evaluation.")
    return " ".join(parts)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        OUTPUT_FILE.write_text(json.dumps({"available": False, "status": "error", "error": str(exc), "areas": {}}, indent=2), encoding="utf-8")
        raise SystemExit(f"\nERROR: {exc}")
