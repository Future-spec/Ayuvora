"""
AyuOra - Data Generator (Step 1: Gather & Clean)

Generates three clean CSV files for the Public Health Outbreak Detection prototype:

1. syndromic_and_ehr.csv  - clinic & OPD visits + pharmacy sales by hexagon/day/symptom
2. lab_tests.csv          - lab test counts and positivity by hexagon/day/pathogen
3. zone_info.csv          - static zone facts (population, beds, elderly share)

All data is synthetic (fake but realistic). Real health data is private under
privacy laws (e.g., India's DPDP Act), so we generate our own baseline and
inject a controllable outbreak for testing.

Run:  python generate_data.py
"""

import os
import json
import math
import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Pure-Python H3-compatible grid (fallback when h3 C extension is blocked)
# ---------------------------------------------------------------------------
try:
    import h3  # type: ignore
    H3_AVAILABLE = True
except ImportError:
    H3_AVAILABLE = False


def latlng_to_cell(lat, lng, resolution):
    """Return a stable hex cell ID for a lat/lng (H3-compatible format)."""
    if H3_AVAILABLE:
        return h3.latlng_to_cell(lat, lng, resolution)
    # Deterministic hash-based cell id when h3 is unavailable
    cell_id = abs(hash((round(lat, 4), round(lng, 4), resolution))) % 10**15
    return f"8{cell_id:014d}"


def grid_disk(center_cell, k):
    """Return neighbor cell ids within k steps (H3-compatible)."""
    if H3_AVAILABLE:
        return h3.grid_disk(center_cell, k)
    # Fallback: return just the center cell (no real neighbor topology)
    return [center_cell]

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
CITY_CENTER = (19.0760, 72.8777)   # Mumbai, India (lat, lng)
H3_RESOLUTION = 7                  # ~5 km^2 hexagons (neighborhood-sized)
NUM_HEXAGONS = 30                  # how many hexagons to cover
NUM_DAYS = 90                      # days of baseline history
SEED = 42                          # reproducible results

np.random.seed(SEED)

# Output folder
OUT_DIR = os.path.join("data", "clean")
os.makedirs(OUT_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Step A: Build H3 hexagon grid over the city
# ---------------------------------------------------------------------------
def build_hex_grid(center, resolution, num_hexagons):
    """
    Stamp a honeycomb grid of H3 hexagons around the city center.
    Returns a list of (cell_id, lat, lng) tuples.
    """
    if H3_AVAILABLE:
        center_cell = h3.latlng_to_cell(center[0], center[1], resolution)
        k = int(np.ceil(np.sqrt(num_hexagons / 2)))
        cells = h3.grid_disk(center_cell, k)
        return [(c, *h3.cell_to_latlng(c)) for c in list(cells)[:num_hexagons]]

    # Fallback: create distinct cells by offsetting lat/lng around center.
    # Approx meters per degree: 111,320 m (lat), 111,320 * cos(lat) m (lng)
    lat_m_per_deg = 111320.0
    lng_m_per_deg = 111320.0 * math.cos(math.radians(center[0]))
    # Hexagon spacing ~ 2.5 km for resolution 7 (~5 km^2 area)
    spacing_m = 2500.0
    cells = []
    # Generate a roughly square grid, then trim to num_hexagons
    side = int(math.ceil(math.sqrt(num_hexagons)))
    for i in range(side):
        for j in range(side):
            if len(cells) >= num_hexagons:
                break
            d_lat = (i - side // 2) * spacing_m / lat_m_per_deg * 0.866  # hex row offset
            d_lng = (j - side // 2) * spacing_m / lng_m_per_deg
            lat = center[0] + d_lat
            lng = center[1] + d_lng
            cell = latlng_to_cell(lat, lng, resolution)
            if cell not in [c[0] for c in cells]:
                cells.append((cell, lat, lng))
        if len(cells) >= num_hexagons:
            break
    return cells


# ---------------------------------------------------------------------------
# Step B: Generate baseline (normal) daily data
# ---------------------------------------------------------------------------
def generate_baseline(hex_cells, num_days):
    """
    Generate 90 days of normal (non-outbreak) daily records.

    Weekly pattern: busier Mondays, quieter Sundays.
    Lab results have a 2-3 day reporting lag vs clinic visits.
    """
    dates = pd.date_range(end=pd.Timestamp.today(), periods=num_days, freq="D")

    syndromic_rows = []
    lab_rows = []

    for cell in hex_cells:
        # Each hexagon has its own baseline intensity (some neighborhoods busier)
        base_visits = np.random.randint(8, 25)      # clinic/OPD visits per day
        base_otc = np.random.randint(15, 60)        # OTC medicine packs per day
        base_tests = np.random.randint(20, 80)      # lab tests per day
        base_pos_rate = np.random.uniform(0.02, 0.06)  # 2-6% normal positivity

        for i, date in enumerate(dates):
            # Weekly cycle: Monday=1.2x, Sunday=0.6x, rest ~1.0x
            weekday = date.weekday()  # 0=Mon ... 6=Sun
            weekly_mult = {0: 1.2, 1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0, 5: 0.8, 6: 0.6}[weekday]

            # Add Poisson-like noise around baseline
            visits = max(0, int(np.random.poisson(base_visits * weekly_mult)))
            otc = max(0, int(np.random.poisson(base_otc * weekly_mult)))
            tests = max(0, int(np.random.poisson(base_tests * weekly_mult)))

            # Split visits across symptom categories (proportions sum to 1)
            symptom_probs = {"fever_cough": 0.35, "fever_rash": 0.10,
                             "gi_upset": 0.15, "other": 0.40}
            symptoms = list(symptom_probs.keys())
            probs = list(symptom_probs.values())
            symptom_split = np.random.multinomial(visits, probs)

            for sym, count in zip(symptoms, symptom_split):
                syndromic_rows.append({
                    "date": date.strftime("%Y-%m-%d"),
                    "h3_cell": cell,
                    "symptom_or_complaint": sym,
                    "clinic_visits": int(count),
                    "otc_med_units": int(otc / len(symptoms)),  # spread OTC across symptoms
                })

            # Lab positivity: 2-3 day reporting lag (shift the date forward)
            lag_days = np.random.randint(2, 4)
            lab_date = (date + pd.Timedelta(days=lag_days)).strftime("%Y-%m-%d")
            positives = max(0, int(np.random.binomial(tests, base_pos_rate)))

            lab_rows.append({
                "date": lab_date,
                "h3_cell": cell,
                "pathogen": "respiratory_panel",
                "tests_done": int(tests),
                "tests_positive": int(positives),
            })

    syndromic_df = pd.DataFrame(syndromic_rows)
    lab_df = pd.DataFrame(lab_rows)
    return syndromic_df, lab_df


# ---------------------------------------------------------------------------
# Step C: Inject a controllable simulated outbreak
# ---------------------------------------------------------------------------
def inject_outbreak(syndromic_df, lab_df, hex_cells, start_cell, start_day_offset,
                    growth_rate=3.0, duration_days=7, neighbor_spread=True):
    """
    Inject a fake outbreak into the baseline data.

    Parameters
    ----------
    start_cell : str
        H3 cell where the outbreak begins.
    start_day_offset : int
        Days from the end of the baseline where the outbreak starts.
    growth_rate : float
        Multiplier for daily case growth during the outbreak.
    duration_days : int
        How many days the outbreak lasts.
    neighbor_spread : bool
        Whether the outbreak spreads to neighboring hexagons.

    Returns
    -------
    syndromic_df, lab_df, outbreak_info
        Updated dataframes and a dict describing the injected outbreak
        (ground truth for evaluation).
    """
    dates = pd.date_range(end=pd.Timestamp.today(), periods=NUM_DAYS, freq="D")
    outbreak_start_date = dates[NUM_DAYS - 1 - start_day_offset]

    # Find neighboring hexagons for spread
    neighbors = []
    if neighbor_spread:
        try:
            neighbors = grid_disk(start_cell, 1)
            neighbors = [c for c in neighbors if c in hex_cells and c != start_cell]
        except Exception:
            neighbors = []

    outbreak_info = {
        "start_cell": start_cell,
        "start_date": outbreak_start_date.strftime("%Y-%m-%d"),
        "duration_days": duration_days,
        "growth_rate": growth_rate,
        "affected_cells": [start_cell] + neighbors,
    }

    # Boost clinic visits and OTC sales in affected cells
    for day_offset in range(duration_days):
        cur_date = (outbreak_start_date + pd.Timedelta(days=day_offset)).strftime("%Y-%m-%d")
        # Outbreak grows then plateaus
        intensity = min(growth_rate, 1.0 + (day_offset / max(duration_days - 1, 1)) * (growth_rate - 1.0))

        cells_to_boost = [start_cell]
        if day_offset >= 1 and neighbor_spread:
            cells_to_boost += neighbors  # spread to neighbors after 1 day

        for cell in cells_to_boost:
            # Boost fever_cough visits (the primary outbreak symptom)
            mask = (syndromic_df["date"] == cur_date) & \
                   (syndromic_df["h3_cell"] == cell) & \
                   (syndromic_df["symptom_or_complaint"] == "fever_cough")
            syndromic_df.loc[mask, "clinic_visits"] = \
                (syndromic_df.loc[mask, "clinic_visits"] * intensity).astype(int)

            # Also boost other respiratory symptoms slightly
            for sym in ["fever_rash", "gi_upset"]:
                mask_s = (syndromic_df["date"] == cur_date) & \
                         (syndromic_df["h3_cell"] == cell) & \
                         (syndromic_df["symptom_or_complaint"] == sym)
                syndromic_df.loc[mask_s, "clinic_visits"] = \
                    (syndromic_df.loc[mask_s, "clinic_visits"] * max(intensity, 1.5)).astype(int)

            # Boost OTC sales across all symptoms for that cell/day
            mask_otc = (syndromic_df["date"] == cur_date) & \
                       (syndromic_df["h3_cell"] == cell)
            syndromic_df.loc[mask_otc, "otc_med_units"] = \
                (syndromic_df.loc[mask_otc, "otc_med_units"] * intensity).astype(int)

            # Lab positivity also rises (with 2-3 day lag)
            lag = 2
            lab_date = (pd.Timestamp(cur_date) + pd.Timedelta(days=lag)).strftime("%Y-%m-%d")
            lab_mask = (lab_df["date"] == lab_date) & (lab_df["h3_cell"] == cell)
            lab_df.loc[lab_mask, "tests_positive"] = \
                (lab_df.loc[lab_mask, "tests_positive"] * intensity).astype(int)
            # Cap positives at tests_done
            lab_df.loc[lab_mask, "tests_positive"] = lab_df.loc[
                lab_mask, ["tests_positive", "tests_done"]].min(axis=1)

    return syndromic_df, lab_df, outbreak_info


# ---------------------------------------------------------------------------
# Step D: Generate static zone info
# ---------------------------------------------------------------------------
def generate_zone_info(hex_grid):
    """
    Static facts per hexagon: population, elderly share, hospital beds,
    plus reconstructed lat/lng coordinates (needed for the spread graph).
    """
    rows = []
    for cell, lat, lng in hex_grid:
        population = np.random.randint(20000, 80000)
        elderly_share = np.random.uniform(0.08, 0.20)   # 8-20% are 65+
        hospital_beds = max(10, int(population * 0.003))  # ~3 beds per 1000 people
        rows.append({
            "h3_cell": cell,
            "lat": round(float(lat), 6),
            "lng": round(float(lng), 6),
            "population": int(population),
            "elderly_share": round(float(elderly_share), 3),
            "hospital_beds": int(hospital_beds),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main: generate everything and save CSVs
# ---------------------------------------------------------------------------
def main():
    print("=" * 60)
    print("AyuOra Data Generator")
    print("=" * 60)

    # A. H3 grid (returns list of (cell_id, lat, lng) tuples)
    hex_grid = build_hex_grid(CITY_CENTER, H3_RESOLUTION, NUM_HEXAGONS)
    hex_cells = [c[0] for c in hex_grid]
    cell_coords = {c[0]: (c[1], c[2]) for c in hex_grid}
    print(f"[A] Generated {len(hex_cells)} H3 hexagons (res {H3_RESOLUTION}) over Mumbai")

    # B. Baseline data
    syndromic_df, lab_df = generate_baseline(hex_cells, NUM_DAYS)
    print(f"[B] Generated {len(syndromic_df)} syndromic rows and {len(lab_df)} lab rows over {NUM_DAYS} days")

    # C. Inject outbreak (ground truth)
    start_cell = hex_cells[len(hex_cells) // 2]  # middle hexagon
    syndromic_df, lab_df, outbreak_info = inject_outbreak(
        syndromic_df, lab_df, hex_cells,
        start_cell=start_cell,
        start_day_offset=10,   # outbreak starts 10 days before "today"
        growth_rate=4.0,
        duration_days=7,
        neighbor_spread=True,
    )
    print(f"[C] Injected outbreak starting {outbreak_info['start_date']} "
          f"in cell {start_cell}, spreading to {len(outbreak_info['affected_cells'])} cells")

    # D. Zone info (now includes lat/lng)
    zone_df = generate_zone_info(hex_grid)
    print(f"[D] Generated zone info for {len(zone_df)} hexagons")

    # Save CSVs
    syndromic_path = os.path.join(OUT_DIR, "syndromic_and_ehr.csv")
    lab_path = os.path.join(OUT_DIR, "lab_tests.csv")
    zone_path = os.path.join(OUT_DIR, "zone_info.csv")
    outbreak_path = os.path.join(OUT_DIR, "outbreak_ground_truth.json")

    syndromic_df.to_csv(syndromic_path, index=False)
    lab_df.to_csv(lab_path, index=False)
    zone_df.to_csv(zone_path, index=False)

    import json
    with open(outbreak_path, "w") as f:
        json.dump(outbreak_info, f, indent=2)

    print("-" * 60)
    print(f"Saved: {syndromic_path}")
    print(f"Saved: {lab_path}")
    print(f"Saved: {zone_path}")
    print(f"Saved: {outbreak_path}")
    print("=" * 60)
    print("Step 1 complete. Next: build the anomaly detector.")


if __name__ == "__main__":
    main()
