"""
AyuOra - 14-Day Forecasting Module with Hospital Bed Strain Translation

Forecasts clinic visits per hex cell for the next 14 days and translates
those forecasts into hospital bed strain, flagging cells where projected
bed demand exceeds 80% of available capacity.

Pipeline:
  1. Load syndromic_and_ehr.csv and aggregate to daily clinic visits per h3_cell.
  2. For each cell, fit a seasonal Holt-Winters (ExponentialSmoothing) model
     with additive trend and seasonal period=7 (weekly cycle).
  3. Fallback to a pure-numpy 7-day moving average if statsmodels fails.
  4. Forecast 14 days ahead for clinic_visits per cell.
  5. Translate forecasted visits to hospital bed strain:
         admission_rate = 0.05        (5% of clinic visits get admitted)
         avg_stay_days  = 5           (average length of stay in days)
         beds_needed    = visits * admission_rate * avg_stay_days / 7
                                            (daily average bed demand over a week)
         strain_pct     = beds_needed / hospital_beds * 100
  6. Flag cells where strain_pct > 80% as "high strain".

Pure Python + numpy + pandas + statsmodels only (no Prophet, no sklearn C extensions).

Run:  python models/forecasting.py
"""

import os
import json
import numpy as np
import pandas as pd

# Try importing statsmodels; if unavailable we fall back to pure-numpy MA.
try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    STATSMODELS_AVAILABLE = True
except Exception:  # pragma: no cover - depends on environment
    ExponentialSmoothing = None
    STATSMODELS_AVAILABLE = False

DATA_DIR = os.path.join("data", "clean")
OUT_DIR = os.path.join("models", "output")
os.makedirs(OUT_DIR, exist_ok=True)

# --- Bed strain translation constants -------------------------------------
ADMISSION_RATE = 0.05      # 5% of clinic visits result in hospital admission
AVG_STAY_DAYS = 5          # average length of stay (days)
STRAIN_THRESHOLD = 80.0    # strain_pct above this => "high strain"
HORIZON = 14               # default forecast horizon (days)
SEASONAL_PERIOD = 7        # weekly seasonality


def load_data(syndromic_path=None, zones_path=None):
    """
    Load syndromic_and_ehr.csv and zone_info.csv.

    Parameters
    ----------
    syndromic_path : str or None
        Path to syndromic_and_ehr.csv. Defaults to data/clean/syndromic_and_ehr.csv.
    zones_path : str or None
        Path to zone_info.csv. Defaults to data/clean/zone_info.csv.

    Returns
    -------
    syndromic : pd.DataFrame
        Raw syndromic/EHR rows (date, h3_cell, symptom_or_complaint,
        clinic_visits, otc_med_units).
    zones : pd.DataFrame
        Zone info (h3_cell, lat, lng, population, elderly_share, hospital_beds).
    """
    if syndromic_path is None:
        syndromic_path = os.path.join(DATA_DIR, "syndromic_and_ehr.csv")
    if zones_path is None:
        zones_path = os.path.join(DATA_DIR, "zone_info.csv")

    syndromic = pd.read_csv(syndromic_path)
    zones = pd.read_csv(zones_path)
    zones["h3_cell"] = zones["h3_cell"].astype(str)
    return syndromic, zones


def aggregate_daily(syndromic):
    """
    Aggregate syndromic rows to one row per (date, h3_cell) with total
    clinic_visits summed across all symptom categories.

    Parameters
    ----------
    syndromic : pd.DataFrame
        Raw syndromic/EHR rows.

    Returns
    -------
    daily : pd.DataFrame
        Columns: date (datetime), h3_cell (str), clinic_visits (int).
        Sorted by h3_cell then date.
    """
    daily = (
        syndromic.groupby(["date", "h3_cell"], as_index=False)["clinic_visits"]
        .sum()
    )
    daily["date"] = pd.to_datetime(daily["date"])
    daily["h3_cell"] = daily["h3_cell"].astype(str)
    daily = daily.sort_values(["h3_cell", "date"]).reset_index(drop=True)
    return daily


def _moving_average_forecast(series, horizon=HORIZON, window=7):
    """
    Pure-numpy fallback forecast: repeat the last `window`-day moving average
    for every step in the horizon.

    Parameters
    ----------
    series : 1-D array-like
        Historical daily clinic visits for a single cell.
    horizon : int
        Number of days to forecast.
    window : int
        Moving-average window (days).

    Returns
    -------
    forecast : np.ndarray of float, length `horizon`.
    """
    series = np.asarray(series, dtype=float)
    if series.size == 0:
        return np.zeros(horizon, dtype=float)
    k = min(window, series.size)
    avg = float(np.mean(series[-k:]))
    return np.full(horizon, avg, dtype=float)


def fit_and_forecast(cell_series, horizon=HORIZON):
    """
    Fit a seasonal Holt-Winters model to a single cell's daily visit series
    and forecast `horizon` days ahead.

    Uses ExponentialSmoothing with:
      - trend='add'      (additive trend)
      - seasonal='add'   (additive weekly seasonality)
      - seasonal_periods=7 (weekly cycle)
      - damped_trend=False

    If statsmodels is unavailable or fitting fails (e.g., too little data,
    non-finite values, convergence problems), falls back to a pure-numpy
    7-day moving average.

    Parameters
    ----------
    cell_series : pd.Series or array-like
        Historical daily clinic visits for one cell (chronological order).
    horizon : int
        Number of days to forecast.

    Returns
    -------
    forecast : np.ndarray of float, length `horizon`.
    model_used : str
        "holt_winters" if the seasonal fit succeeded, else "moving_average".
    """
    series = pd.Series(cell_series).astype(float).reset_index(drop=True)

    # Drop leading/trailing NaNs; statsmodels cannot handle them.
    series = series.dropna()
    if series.size < 2 * SEASONAL_PERIOD:
        # Not enough history for a reliable seasonal fit -> use MA fallback.
        return _moving_average_forecast(series.values, horizon=horizon), "moving_average"

    if STATSMODELS_AVAILABLE:
        try:
            model = ExponentialSmoothing(
                series,
                trend="add",
                seasonal="add",
                seasonal_periods=SEASONAL_PERIOD,
                damped_trend=False,
                initialization_method="estimated",
            )
            fitted = model.fit(optimized=True)
            forecast = fitted.forecast(horizon)
            # Guard against non-finite or negative forecasts.
            forecast = np.asarray(forecast, dtype=float)
            if not np.all(np.isfinite(forecast)):
                raise ValueError("non-finite forecast values")
            forecast = np.clip(forecast, a_min=0.0, a_max=None)
            return forecast, "holt_winters"
        except Exception:
            # Any fitting failure -> fall back to moving average.
            pass

    return _moving_average_forecast(series.values, horizon=horizon), "moving_average"


def forecast_cell(cell_id, daily_df, zones_df, horizon=HORIZON):
    """
    Produce a 14-day (or `horizon`-day) clinic-visit forecast for a single
    cell and translate it into hospital bed strain.

    Parameters
    ----------
    cell_id : str
        The h3_cell id to forecast.
    daily_df : pd.DataFrame
        Aggregated daily visits (output of aggregate_daily): columns
        date, h3_cell, clinic_visits.
    zones_df : pd.DataFrame
        Zone info with h3_cell and hospital_beds columns.
    horizon : int
        Forecast horizon in days (default 14).

    Returns
    -------
    result : dict
        {
          "cell_id": str,
          "dates": list[str],           # forecast dates (YYYY-MM-DD)
          "forecasted_visits": list[float],
          "beds_needed": list[float],   # daily-average beds needed per day
          "strain_pct": list[float],    # beds_needed / hospital_beds * 100
          "hospital_beds": int,
          "high_strain": bool,          # True if any day's strain_pct > 80%
          "max_strain_pct": float,      # peak strain over the horizon
          "model_used": str,            # "holt_winters" or "moving_average"
        }
    """
    cell_id = str(cell_id)

    # Pull this cell's historical series, sorted by date.
    cell_df = daily_df[daily_df["h3_cell"] == cell_id].sort_values("date")
    series = cell_df["clinic_visits"].values

    # Determine the last historical date so the forecast starts the next day.
    last_date = pd.to_datetime(cell_df["date"].iloc[-1])
    forecast_dates = [last_date + pd.Timedelta(days=i + 1) for i in range(horizon)]

    # Fit model & forecast.
    forecast, model_used = fit_and_forecast(series, horizon=horizon)

    # Hospital beds for this cell.
    zones_df = zones_df.copy()
    zones_df["h3_cell"] = zones_df["h3_cell"].astype(str)
    zone_row = zones_df[zones_df["h3_cell"] == cell_id]
    if len(zone_row) == 0:
        hospital_beds = 0
    else:
        hospital_beds = int(zone_row["hospital_beds"].iloc[0])

    # Translate visits -> bed strain.
    # beds_needed = visits * admission_rate * avg_stay_days / 7
    beds_needed = forecast * ADMISSION_RATE * AVG_STAY_DAYS / 7.0

    if hospital_beds > 0:
        strain_pct = beds_needed / hospital_beds * 100.0
    else:
        strain_pct = np.full(horizon, np.inf, dtype=float)

    high_strain = bool(np.any(strain_pct > STRAIN_THRESHOLD))
    max_strain_pct = float(np.max(strain_pct)) if horizon > 0 else 0.0

    return {
        "cell_id": cell_id,
        "dates": [d.strftime("%Y-%m-%d") for d in forecast_dates],
        "forecasted_visits": [float(v) for v in forecast],
        "beds_needed": [float(b) for b in beds_needed],
        "strain_pct": [float(s) if np.isfinite(s) else float("inf") for s in strain_pct],
        "hospital_beds": hospital_beds,
        "high_strain": high_strain,
        "max_strain_pct": round(max_strain_pct, 2) if np.isfinite(max_strain_pct) else float("inf"),
        "model_used": model_used,
    }


def forecast_all(daily_df, zones_df, horizon=HORIZON):
    """
    Run the forecast for every cell in daily_df and return a flat DataFrame.

    Each row = one (cell, forecast_date) combination with the forecasted
    visits, beds_needed, strain_pct, and high_strain flag.

    Parameters
    ----------
    daily_df : pd.DataFrame
        Aggregated daily visits (output of aggregate_daily).
    zones_df : pd.DataFrame
        Zone info with h3_cell and hospital_beds columns.
    horizon : int
        Forecast horizon in days (default 14).

    Returns
    -------
    results_df : pd.DataFrame
        Columns: cell_id, date, forecasted_visits, beds_needed, strain_pct,
        hospital_beds, high_strain, max_strain_pct, model_used.
    """
    cell_ids = sorted(daily_df["h3_cell"].unique())
    rows = []

    for cell_id in cell_ids:
        result = forecast_cell(cell_id, daily_df, zones_df, horizon=horizon)
        for i in range(horizon):
            rows.append({
                "cell_id": result["cell_id"],
                "date": result["dates"][i],
                "forecasted_visits": result["forecasted_visits"][i],
                "beds_needed": result["beds_needed"][i],
                "strain_pct": result["strain_pct"][i],
                "hospital_beds": result["hospital_beds"],
                "high_strain": result["high_strain"],
                "max_strain_pct": result["max_strain_pct"],
                "model_used": result["model_used"],
            })

    results_df = pd.DataFrame(rows)
    results_df = results_df.sort_values(["cell_id", "date"]).reset_index(drop=True)
    return results_df


def main():
    """
    Entry point: load data, aggregate to daily visits per cell, run the
    14-day forecast for all cells, print the top at-risk cells by strain,
    and save models/output/forecast_14day.csv.
    """
    print("=" * 60)
    print("AyuOra 14-Day Forecasting with Hospital Bed Strain")
    print("=" * 60)

    # 1. Load raw syndromic/EHR data and static zone info.
    syndromic, zones = load_data()
    print(f"[Load] {len(syndromic)} syndromic rows, {len(zones)} zones")

    # 2. Aggregate to daily clinic visits per h3_cell (sum across symptoms).
    daily = aggregate_daily(syndromic)
    print(f"[Aggregate] {len(daily)} daily cell records, "
          f"{daily['h3_cell'].nunique()} cells, "
          f"{daily['date'].min().date()} to {daily['date'].max().date()}")

    # 3. Run the 14-day forecast for every cell.
    results = forecast_all(daily, zones, horizon=HORIZON)
    print(f"[Forecast] Generated {len(results)} cell-day forecasts "
          f"({results['cell_id'].nunique()} cells x {HORIZON} days)")

    # 4. Identify high-strain cells (any day over the 80% threshold).
    high_strain_cells = results[results["high_strain"]]["cell_id"].unique()
    print(f"[Strain] {len(high_strain_cells)} cell(s) flagged as HIGH STRAIN "
          f"(strain_pct > {STRAIN_THRESHOLD}%)")

    # 5. Print top at-risk cells ranked by peak strain.
    top_cells = (
        results.groupby("cell_id")
        .agg(
            max_strain_pct=("strain_pct", "max"),
            avg_strain_pct=("strain_pct", "mean"),
            hospital_beds=("hospital_beds", "first"),
            high_strain=("high_strain", "max"),
        )
        .reset_index()
        .sort_values("max_strain_pct", ascending=False)
    )

    print("-" * 60)
    print("Top at-risk cells by peak bed strain (next 14 days):")
    print("-" * 60)
    for _, row in top_cells.head(10).iterrows():
        flag = "HIGH STRAIN" if row["high_strain"] else "ok"
        print(
            f"  {row['cell_id']}  "
            f"peak_strain={row['max_strain_pct']:.1f}%  "
            f"avg_strain={row['avg_strain_pct']:.1f}%  "
            f"beds={row['hospital_beds']}  [{flag}]"
        )

    # 6. Save the full forecast to CSV.
    out_path = os.path.join(OUT_DIR, "forecast_14day.csv")
    results.to_csv(out_path, index=False)
    print("-" * 60)
    print(f"Saved: {out_path}")
    print("=" * 60)
    print("Forecasting complete.")


if __name__ == "__main__":
    main()
