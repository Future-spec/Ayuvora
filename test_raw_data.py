"""
Test script to run AyuOra models on raw data format
"""
import os
import json
import numpy as np
import pandas as pd

# Test with raw data
RAW_DATA_DIR = os.path.join("data", "raw")
CLEAN_DATA_DIR = os.path.join("data", "clean")

def load_raw_data():
    """Load raw data files"""
    syndromic = pd.read_csv(os.path.join(RAW_DATA_DIR, "syndromic_and_ehr.csv"))
    lab = pd.read_csv(os.path.join(RAW_DATA_DIR, "lab_tests.csv"))
    zones = pd.read_csv(os.path.join(RAW_DATA_DIR, "zone_info.csv"))
    return syndromic, lab, zones

def load_clean_data():
    """Load clean data files"""
    syndromic = pd.read_csv(os.path.join(CLEAN_DATA_DIR, "syndromic_and_ehr.csv"))
    lab = pd.read_csv(os.path.join(CLEAN_DATA_DIR, "lab_tests.csv"))
    zones = pd.read_csv(os.path.join(CLEAN_DATA_DIR, "zone_info.csv"))
    with open(os.path.join(CLEAN_DATA_DIR, "outbreak_ground_truth.json")) as f:
        ground_truth = json.load(f)
    return syndromic, lab, zones, ground_truth

def compare_data_formats():
    """Compare raw vs clean data formats"""
    print("=" * 60)
    print("DATA FORMAT COMPARISON")
    print("=" * 60)
    
    raw_syndromic, raw_lab, raw_zones = load_raw_data()
    clean_syndromic, clean_lab, clean_zones, ground_truth = load_clean_data()
    
    print("\n--- SYNDROMIC DATA ---")
    print(f"Raw columns: {list(raw_syndromic.columns)}")
    print(f"Clean columns: {list(clean_syndromic.columns)}")
    print(f"Raw shape: {raw_syndromic.shape}")
    print(f"Clean shape: {clean_syndromic.shape}")
    print(f"Raw date range: {raw_syndromic['date'].min()} to {raw_syndromic['date'].max()}")
    print(f"Clean date range: {clean_syndromic['date'].min()} to {clean_syndromic['date'].max()}")
    print(f"Raw unique cells: {raw_syndromic['h3_cell'].nunique()}")
    print(f"Clean unique cells: {clean_syndromic['h3_cell'].nunique()}")
    print(f"Raw unique symptoms: {raw_syndromic['symptom_or_complaint'].unique()}")
    print(f"Clean unique symptoms: {clean_syndromic['symptom_or_complaint'].unique()}")
    
    print("\n--- LAB DATA ---")
    print(f"Raw columns: {list(raw_lab.columns)}")
    print(f"Clean columns: {list(clean_lab.columns)}")
    print(f"Raw shape: {raw_lab.shape}")
    print(f"Clean shape: {clean_lab.shape}")
    print(f"Raw date range: {raw_lab['date'].min()} to {raw_lab['date'].max()}")
    print(f"Clean date range: {clean_lab['date'].min()} to {clean_lab['date'].max()}")
    print(f"Raw unique cells: {raw_lab['h3_cell'].nunique()}")
    print(f"Clean unique cells: {clean_lab['h3_cell'].nunique()}")
    
    print("\n--- ZONE DATA ---")
    print(f"Raw columns: {list(raw_zones.columns)}")
    print(f"Clean columns: {list(clean_zones.columns)}")
    print(f"Raw shape: {raw_zones.shape}")
    print(f"Clean shape: {clean_zones.shape}")
    print(f"Raw zones:\n{raw_zones}")
    print(f"Clean zones (first 5):\n{clean_zones.head()}")

def test_anomaly_detector_on_raw():
    """Test anomaly detector adapted for raw data format"""
    print("\n" + "=" * 60)
    print("TESTING ANOMALY DETECTOR ON RAW DATA")
    print("=" * 60)
    
    raw_syndromic, raw_lab, raw_zones = load_raw_data()
    
    # Aggregate raw data to match clean format
    # Sum across age groups
    synd_daily = raw_syndromic.groupby(["date", "h3_cell", "symptom_or_complaint"]).agg(
        clinic_visits=("clinic_opd_visits", "sum"),
        otc_med_units=("otc_med_units", "sum")
    ).reset_index()
    
    # Aggregate to daily per cell
    daily = synd_daily.groupby(["date", "h3_cell"]).agg(
        clinic_visits=("clinic_visits", "sum"),
        otc_med_units=("otc_med_units", "sum")
    ).reset_index()
    
    # Lab data
    lab_daily = raw_lab.groupby(["date", "h3_cell"]).agg(
        tests_done=("tests_done", "sum"),
        tests_positive=("tests_positive", "sum"),
    ).reset_index()
    lab_daily["lab_positivity_rate"] = np.where(
        lab_daily["tests_done"] > 0,
        lab_daily["tests_positive"] / lab_daily["tests_done"],
        0.0,
    )
    
    daily = daily.merge(lab_daily, on=["date", "h3_cell"], how="outer").fillna(0)
    daily["date"] = pd.to_datetime(daily["date"])
    daily = daily.sort_values(["h3_cell", "date"]).reset_index(drop=True)
    
    print(f"Aggregated daily records: {len(daily)}")
    print(f"Date range: {daily['date'].min()} to {daily['date'].max()}")
    print(f"Unique cells: {daily['h3_cell'].nunique()}")
    
    # Add z-scores (simplified for raw data)
    daily["weekday"] = daily["date"].dt.day_of_week
    daily["visits_3d_sum"] = (
        daily.groupby("h3_cell")["clinic_visits"]
        .transform(lambda s: s.rolling(3, min_periods=1).sum())
    )
    
    # Use all data as baseline (since we don't have ground truth)
    baseline_stats = (
        daily.groupby(["h3_cell", "weekday"])["visits_3d_sum"]
        .agg(["mean", "std"])
        .reset_index()
    )
    baseline_stats["std"] = baseline_stats["std"].fillna(0).replace(0, 1.0)
    
    daily = daily.merge(baseline_stats, on=["h3_cell", "weekday"], how="left")
    daily["z_score"] = (daily["visits_3d_sum"] - daily["mean"]) / daily["std"]
    daily["z_score"] = daily["z_score"].fillna(0)
    daily["layer1_alert"] = daily["z_score"] > 3.0
    
    print(f"Layer 1 alerts: {int(daily['layer1_alert'].sum())}")
    
    # Show top alerts
    alerts = daily[daily["layer1_alert"]].sort_values("z_score", ascending=False)
    print("\nTop Layer 1 Alerts:")
    for _, row in alerts.head(10).iterrows():
        print(f"  {row['date'].date()} | {row['h3_cell']} | z={row['z_score']:.2f} | visits={row['clinic_visits']} | 3d_sum={row['visits_3d_sum']}")

def test_forecasting_on_raw():
    """Test forecasting on raw data"""
    print("\n" + "=" * 60)
    print("TESTING FORECASTING ON RAW DATA")
    print("=" * 60)
    
    raw_syndromic, raw_lab, raw_zones = load_raw_data()
    
    # Aggregate
    daily = raw_syndromic.groupby(["date", "h3_cell"]).agg(
        clinic_visits=("clinic_opd_visits", "sum")
    ).reset_index()
    daily["date"] = pd.to_datetime(daily["date"])
    daily["h3_cell"] = daily["h3_cell"].astype(str)
    daily = daily.sort_values(["h3_cell", "date"]).reset_index(drop=True)
    
    print(f"Daily records: {len(daily)}")
    print(f"Date range: {daily['date'].min()} to {daily['date'].max()}")
    print(f"Unique cells: {daily['h3_cell'].nunique()}")
    
    # Simple moving average forecast for each cell
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    
    HORIZON = 14
    SEASONAL_PERIOD = 7
    
    results = []
    for cell_id in sorted(daily["h3_cell"].unique()):
        cell_df = daily[daily["h3_cell"] == cell_id].sort_values("date")
        series = cell_df["clinic_visits"].values
        
        if len(series) < 14:
            # Not enough data, use simple average
            forecast = np.full(HORIZON, np.mean(series))
            model_used = "simple_average"
        else:
            try:
                model = ExponentialSmoothing(
                    series, trend="add", seasonal="add", 
                    seasonal_periods=SEASONAL_PERIOD, damped_trend=False
                )
                fitted = model.fit(optimized=True)
                forecast = fitted.forecast(HORIZON)
                forecast = np.clip(forecast, 0, None)
                model_used = "holt_winters"
            except:
                forecast = np.full(HORIZON, np.mean(series[-7:]))
                model_used = "moving_average"
        
        last_date = cell_df["date"].iloc[-1]
        for i, pred in enumerate(forecast):
            results.append({
                "cell_id": cell_id,
                "date": (last_date + pd.Timedelta(days=i+1)).strftime("%Y-%m-%d"),
                "forecasted_visits": round(float(pred), 1),
                "model_used": model_used
            })
    
    results_df = pd.DataFrame(results)
    print(f"\nGenerated {len(results_df)} forecasts")
    print(f"Models used: {results_df['model_used'].value_counts().to_dict()}")
    
    # Show sample
    print("\nSample forecasts (first 3 cells, first 3 days):")
    for cell_id in sorted(results_df["cell_id"].unique())[:3]:
        cell_forecasts = results_df[results_df["cell_id"] == cell_id].head(3)
        print(f"  {cell_id}:")
        for _, row in cell_forecasts.iterrows():
            print(f"    {row['date']}: {row['forecasted_visits']} visits ({row['model_used']})")

def main():
    compare_data_formats()
    test_anomaly_detector_on_raw()
    test_forecasting_on_raw()
    
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print("""
Key Differences Between Raw and Clean Data:

1. RAW DATA (data/raw/):
   - 7 zones (Zone-1 to Zone-7) with different H3 cell IDs
   - Age-group breakdown (0-17, 18-44, 45-64, 65+)
   - Columns: date, h3_cell, age_group, symptom_or_complaint, clinic_opd_visits, otc_med_units
   - Date range: ~2 weeks (Nov 30 - Dec 13)
   - Zone info: zone_name, population, elderly_share, general_beds, icu_beds
   - Lab data: ~2 weeks, 7 cells

2. CLEAN DATA (data/clean/):
   - 30 hexagons covering Mumbai (generated by data_pipeline)
   - No age groups (aggregated)
   - Columns: date, h3_cell, symptom_or_complaint, clinic_visits, otc_med_units
   - Date range: 90 days (Sep 15 - Dec 13)
   - Zone info: h3_cell, lat, lng, population, elderly_share, hospital_beds
   - Lab data: 90 days, 30 cells
   - Includes injected outbreak with ground truth

3. MODELS EXPECT CLEAN DATA FORMAT:
   - Anomaly detector: expects clean format with 90-day baseline
   - Forecasting: expects clean format with sufficient history
   - SEIR simulator: expects clean zone_info with lat/lng
   - Spread graph: expects clean zone_info with lat/lng

TO USE RAW DATA WITH MODELS:
   - Need to aggregate age groups
   - Need to map raw zone IDs to clean format
   - Need lat/lng coordinates for spatial models
   - Limited history (2 weeks) affects anomaly detection and forecasting accuracy
""")

if __name__ == "__main__":
    main()