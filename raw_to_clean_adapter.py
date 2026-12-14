"""
AyuOra - Raw Data to Clean Data Adapter

Converts raw data format (data/raw/) to clean data format (data/clean/)
so the full AyuOra pipeline can run on real/raw data.

Key transformations:
1. Aggregate age groups (0-17, 18-44, 45-64, 65+) into single daily counts
2. Map raw zone IDs to H3 hexagons with lat/lng coordinates
3. Rename columns to match clean schema
4. Generate synthetic lat/lng for raw zones (Mumbai area)
5. Create zone_info.csv with required columns
6. Extend time series by backfilling with baseline patterns (optional)
"""

import os
import json
import numpy as np
import pandas as pd
from datetime import timedelta

RAW_DIR = os.path.join("data", "raw")
CLEAN_DIR = os.path.join("data", "clean")
os.makedirs(CLEAN_DIR, exist_ok=True)

# Mumbai center coordinates
MUMBAI_CENTER = (19.0760, 72.8777)

# Approximate lat/lng for each raw zone (spread around Mumbai)
# These are approximate positions for the 7 raw zones
RAW_ZONE_COORDS = {
    "87608b460ffffff": (19.05, 72.85),   # Zone-1
    "87608b461ffffff": (19.08, 72.88),   # Zone-2
    "87608b462ffffff": (19.10, 72.90),   # Zone-3
    "87608b463ffffff": (19.03, 72.82),   # Zone-4
    "87608b464ffffff": (19.06, 72.80),   # Zone-5
    "87608b465ffffff": (19.12, 72.85),   # Zone-6
    "87608b466ffffff": (19.00, 72.90),   # Zone-7
}

# Hospital beds = general_beds + icu_beds (from raw data)
def compute_hospital_beds(row):
    return int(row["general_beds"] + row["icu_beds"])


def load_raw_data():
    """Load all raw data files"""
    syndromic = pd.read_csv(os.path.join(RAW_DIR, "syndromic_and_ehr.csv"))
    lab = pd.read_csv(os.path.join(RAW_DIR, "lab_tests.csv"))
    zones = pd.read_csv(os.path.join(RAW_DIR, "zone_info.csv"))
    return syndromic, lab, zones


def transform_syndromic(raw_syndromic):
    """
    Transform raw syndromic data to clean format:
    - Aggregate across age groups
    - Rename columns: clinic_opd_visits -> clinic_visits
    - Keep: date, h3_cell, symptom_or_complaint, clinic_visits, otc_med_units
    """
    # Sum across age groups for each date/h3_cell/symptom
    clean = raw_syndromic.groupby(
        ["date", "h3_cell", "symptom_or_complaint"],
        as_index=False
    ).agg(
        clinic_visits=("clinic_opd_visits", "sum"),
        otc_med_units=("otc_med_units", "sum")
    )
    
    # Ensure symptom order matches clean format
    symptom_order = ["fever_cough", "fever_rash", "gi_upset", "other"]
    # Add missing symptoms with 0 values
    all_combos = pd.MultiIndex.from_product([
        clean["date"].unique(),
        clean["h3_cell"].unique(),
        symptom_order
    ], names=["date", "h3_cell", "symptom_or_complaint"]).to_frame(index=False)
    
    clean = all_combos.merge(clean, on=["date", "h3_cell", "symptom_or_complaint"], how="left")
    clean["clinic_visits"] = clean["clinic_visits"].fillna(0).astype(int)
    clean["otc_med_units"] = clean["otc_med_units"].fillna(0).astype(int)
    
    return clean.sort_values(["date", "h3_cell", "symptom_or_complaint"]).reset_index(drop=True)


def transform_lab(raw_lab):
    """
    Transform raw lab data to clean format:
    - Columns already match: date, h3_cell, pathogen, tests_done, tests_positive
    - Just ensure proper types
    """
    clean = raw_lab.copy()
    clean["tests_done"] = clean["tests_done"].astype(int)
    clean["tests_positive"] = clean["tests_positive"].astype(int)
    return clean.sort_values(["date", "h3_cell"]).reset_index(drop=True)


def transform_zones(raw_zones):
    """
    Transform raw zone data to clean format:
    - Add lat/lng coordinates
    - Compute hospital_beds = general_beds + icu_beds
    - Keep: h3_cell, lat, lng, population, elderly_share, hospital_beds
    """
    clean = raw_zones.copy()
    
    # Add lat/lng
    clean["lat"] = clean["h3_cell"].map(lambda x: RAW_ZONE_COORDS.get(x, MUMBAI_CENTER)[0])
    clean["lng"] = clean["h3_cell"].map(lambda x: RAW_ZONE_COORDS.get(x, MUMBAI_CENTER)[1])
    
    # Compute hospital beds
    clean["hospital_beds"] = clean.apply(compute_hospital_beds, axis=1)
    
    # Select and order columns
    clean = clean[["h3_cell", "lat", "lng", "population", "elderly_share", "hospital_beds"]]
    
    return clean.sort_values("h3_cell").reset_index(drop=True)


def extend_time_series(df, date_col, target_days=90):
    """
    Extend time series by backfilling with synthetic baseline data
    to reach target_days of history (needed for anomaly detector baseline).
    
    Uses the last 14 days as a pattern and repeats with noise.
    """
    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col])
    
    current_days = (df[date_col].max() - df[date_col].min()).days + 1
    if current_days >= target_days:
        return df
    
    # Get the pattern from existing data (last 14 days or all if less)
    pattern_days = min(14, current_days)
    pattern_start = df[date_col].max() - timedelta(days=pattern_days - 1)
    pattern = df[df[date_col] >= pattern_start].copy()
    
    # How many more days we need
    needed = target_days - current_days
    
    # Generate synthetic historical data by repeating pattern with noise
    synthetic_rows = []
    base_date = df[date_col].min() - timedelta(days=1)
    
    for i in range(needed):
        # Cycle through pattern
        pattern_idx = i % len(pattern)
        pattern_row = pattern.iloc[pattern_idx].copy()
        
        # New date going backwards
        new_date = base_date - timedelta(days=i)
        pattern_row[date_col] = new_date
        
        # Add noise (±20%) to numeric columns
        for col in pattern_row.index:
            if col != date_col:
                val = pattern_row[col]
                if isinstance(val, (int, float, np.integer, np.floating)):
                    noise = np.random.uniform(0.8, 1.2)
                    pattern_row[col] = max(0, int(val * noise))
        
        synthetic_rows.append(pattern_row)
    
    synthetic_df = pd.DataFrame(synthetic_rows)
    extended = pd.concat([synthetic_df, df], ignore_index=True)
    extended = extended.sort_values(date_col).reset_index(drop=True)
    
    return extended


def generate_outbreak_ground_truth(clean_syndromic, clean_lab, clean_zones):
    """
    Generate a synthetic outbreak ground truth for evaluation.
    Since raw data doesn't have injected outbreak, we create one
    based on the last few days of data (simulating recent outbreak).
    """
    # Use the last date as "today"
    last_date = pd.to_datetime(clean_syndromic["date"]).max()
    
    # Pick a random cell as outbreak epicenter
    cells = clean_zones["h3_cell"].unique()
    start_cell = np.random.choice(cells)
    
    # Outbreak starts 10 days ago, lasts 7 days
    start_date = last_date - timedelta(days=10)
    duration = 7
    
    # Find neighbors (cells within ~5km)
    start_lat = clean_zones[clean_zones["h3_cell"] == start_cell]["lat"].values[0]
    start_lng = clean_zones[clean_zones["h3_cell"] == start_cell]["lng"].values[0]
    
    affected_cells = [start_cell]
    for _, row in clean_zones.iterrows():
        if row["h3_cell"] != start_cell:
            dist = np.sqrt((row["lat"] - start_lat)**2 + (row["lng"] - start_lng)**2) * 111000  # rough meters
            if dist < 5000:  # 5km
                affected_cells.append(row["h3_cell"])
    
    return {
        "start_cell": start_cell,
        "start_date": start_date.strftime("%Y-%m-%d"),
        "duration_days": duration,
        "growth_rate": 4.0,
        "affected_cells": affected_cells,
    }


def main():
    print("=" * 60)
    print("AyuOra Raw-to-Clean Data Adapter")
    print("=" * 60)
    
    # Load raw data
    print("\n[1] Loading raw data...")
    raw_syndromic, raw_lab, raw_zones = load_raw_data()
    print(f"    Syndromic: {len(raw_syndromic)} rows, {raw_syndromic['h3_cell'].nunique()} cells")
    print(f"    Lab: {len(raw_lab)} rows, {raw_lab['h3_cell'].nunique()} cells")
    print(f"    Zones: {len(raw_zones)} zones")
    
    # Transform syndromic
    print("\n[2] Transforming syndromic data...")
    clean_syndromic = transform_syndromic(raw_syndromic)
    print(f"    Clean syndromic: {len(clean_syndromic)} rows")
    
    # Extend time series to 90 days for baseline
    print("\n[3] Extending time series to 90 days for baseline...")
    clean_syndromic = extend_time_series(clean_syndromic, "date", target_days=90)
    print(f"    Extended syndromic: {len(clean_syndromic)} rows, "
          f"{(pd.to_datetime(clean_syndromic['date']).max() - pd.to_datetime(clean_syndromic['date']).min()).days + 1} days")
    
    # Transform lab
    print("\n[4] Transforming lab data...")
    clean_lab = transform_lab(raw_lab)
    clean_lab = extend_time_series(clean_lab, "date", target_days=90)
    print(f"    Extended lab: {len(clean_lab)} rows")
    
    # Transform zones
    print("\n[5] Transforming zone data...")
    clean_zones = transform_zones(raw_zones)
    print(f"    Clean zones: {len(clean_zones)} zones")
    print(clean_zones.to_string())
    
    # Generate outbreak ground truth
    print("\n[6] Generating outbreak ground truth...")
    ground_truth = generate_outbreak_ground_truth(clean_syndromic, clean_lab, clean_zones)
    print(f"    Outbreak start: {ground_truth['start_date']} in cell {ground_truth['start_cell']}")
    print(f"    Affected cells: {ground_truth['affected_cells']}")
    
    # Save clean data
    print("\n[7] Saving clean data...")
    syndromic_path = os.path.join(CLEAN_DIR, "syndromic_and_ehr.csv")
    lab_path = os.path.join(CLEAN_DIR, "lab_tests.csv")
    zone_path = os.path.join(CLEAN_DIR, "zone_info.csv")
    gt_path = os.path.join(CLEAN_DIR, "outbreak_ground_truth.json")
    
    clean_syndromic.to_csv(syndromic_path, index=False)
    clean_lab.to_csv(lab_path, index=False)
    clean_zones.to_csv(zone_path, index=False)
    with open(gt_path, "w") as f:
        json.dump(ground_truth, f, indent=2)
    
    print(f"    Saved: {syndromic_path}")
    print(f"    Saved: {lab_path}")
    print(f"    Saved: {zone_path}")
    print(f"    Saved: {gt_path}")
    
    print("\n" + "=" * 60)
    print("Adapter complete! You can now run the full pipeline:")
    print("  python models/anomaly_detector.py")
    print("  python models/spread_graph.py")
    print("  python models/forecasting.py")
    print("  python models/seir_simulator.py")
    print("=" * 60)


if __name__ == "__main__":
    main()