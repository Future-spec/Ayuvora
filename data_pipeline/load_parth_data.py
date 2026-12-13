"""
AyuOra - Parth Data Loader (Step 0: Load & Normalize)

Loads Parth's real-world data files and normalizes them to the pipeline's
expected schema so the anomaly detector, spread graph, and forecasting
modules can run on them without modification.

Parth's schema differences:
- syndromic_and_ehr.csv: has age_group dimension, column is clinic_opd_visits
- zone_info.csv: has zone_name, general_beds, icu_beds (no hospital_beds, no lat/lng)
- lab_tests.csv: same structure, fewer rows

Output: normalized CSVs in data/clean/ matching the pipeline schema.
"""

import os
import numpy as np
import pandas as pd

PARTH_DIR = os.path.join("data", "parth")
OUT_DIR = os.path.join("data", "clean")
os.makedirs(OUT_DIR, exist_ok=True)


def load_and_normalize():
    # --- zone_info.csv ---
    zones = pd.read_csv(os.path.join(PARTH_DIR, "zone_info.csv"))
    # Total beds = general + ICU
    zones["hospital_beds"] = zones["general_beds"] + zones["icu_beds"]
    # No lat/lng in Parth's data — generate synthetic coordinates on a grid
    # so the spread graph can compute adjacency
    n = len(zones)
    side = int(np.ceil(np.sqrt(n)))
    spacing_m = 2500.0
    lat_m_per_deg = 111320.0
    lng_m_per_deg = 111320.0 * np.cos(np.radians(19.0760))  # Mumbai
    lats, lngs = [], []
    for i in range(n):
        row = i // side
        col = i % side
        d_lat = (row - side // 2) * spacing_m / lat_m_per_deg * 0.866
        d_lng = (col - side // 2) * spacing_m / lng_m_per_deg
        lats.append(round(19.0760 + d_lat, 6))
        lngs.append(round(72.8777 + d_lng, 6))
    zones["lat"] = lats
    zones["lng"] = lngs
    zones = zones[["h3_cell", "zone_name", "lat", "lng", "population",
                   "elderly_share", "hospital_beds"]]
    zones.to_csv(os.path.join(OUT_DIR, "zone_info.csv"), index=False)
    print(f"[Zones] {len(zones)} zones written to {OUT_DIR}/zone_info.csv")

    # --- syndromic_and_ehr.csv ---
    synd = pd.read_csv(os.path.join(PARTH_DIR, "syndromic_and_ehr.csv"))
    # Sum clinic_opd_visits across age_groups to get per-cell/day/symptom visits
    synd_agg = (
        synd.groupby(["date", "h3_cell", "symptom_or_complaint"])
        .agg(clinic_visits=("clinic_opd_visits", "sum"),
             otc_med_units=("otc_med_units", "sum"))
        .reset_index()
    )
    synd_agg.to_csv(os.path.join(OUT_DIR, "syndromic_and_ehr.csv"), index=False)
    print(f"[Syndromic] {len(synd_agg)} rows written to {OUT_DIR}/syndromic_and_ehr.csv")

    # --- lab_tests.csv ---
    lab = pd.read_csv(os.path.join(PARTH_DIR, "lab_tests.csv"))
    lab.to_csv(os.path.join(OUT_DIR, "lab_tests.csv"), index=False)
    print(f"[Lab] {len(lab)} rows written to {OUT_DIR}/lab_tests.csv")

    return zones, synd_agg, lab


if __name__ == "__main__":
    load_and_normalize()
    print("\nDone. Parth's data is now normalized in data/clean/")
