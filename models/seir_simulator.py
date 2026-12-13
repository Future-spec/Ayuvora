"""
AyuOra - SEIR What-If Simulator (Step 5: Response Sandbox)

Compartmental epidemic model (Susceptible → Exposed → Infectious → Recovered)
that simulates outbreak spread across hexagon cells and lets officials test
interventions before deploying resources.

Interventions supported:
  - Mobile testing vans: increases case detection/isolation, reduces transmission
  - Lockdown: reduces contact rate between cells
  - Vaccination: moves people from Susceptible to Recovered directly

For each intervention, the simulator computes a counterfactual curve (what
would happen without intervention) vs the intervention curve, so officials
can see the impact before committing resources.

Pure Python + numpy only (no h3, no sklearn C extensions).

Run:  python models/seir_simulator.py
"""

import os
import json
import numpy as np
import pandas as pd

DATA_DIR = os.path.join("data", "clean")
OUT_DIR = os.path.join("models", "output")
os.makedirs(OUT_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# SEIR model parameters (defaults, tunable)
# ---------------------------------------------------------------------------
BETA = 0.3        # base transmission rate (contacts × probability of spread)
SIGMA = 0.2       # incubation rate (1/avg incubation days; exposed→infectious)
GAMMA = 0.1       # recovery rate (1/avg infectious days; infectious→recovered)
DAYS = 60         # simulation horizon
POPULATION_DEFAULT = 50000  # fallback if zone data missing


def load_zones():
    """Load zone info (population, beds) for SEIR initial conditions."""
    path = os.path.join(DATA_DIR, "zone_info.csv")
    if os.path.exists(path):
        return pd.read_csv(path)
    return pd.DataFrame()


def seir_step(S, E, I, R, beta, sigma, gamma, N):
    """
    One SEIR time step (discrete Euler approximation).

    Returns new (S, E, I, R) values.
    """
    new_infections = beta * S * I / N
    new_exposed = sigma * E
    new_recoveries = gamma * I

    S_new = S - new_infections
    E_new = E + new_infections - new_exposed
    I_new = I + new_exposed - new_recoveries
    R_new = R + new_recoveries

    # Clamp to non-negative
    S_new = max(0.0, S_new)
    E_new = max(0.0, E_new)
    I_new = max(0.0, I_new)
    R_new = max(0.0, R_new)

    return S_new, E_new, I_new, R_new


def run_seir(N, I0=10, E0=0, R0=0, beta=BETA, sigma=SIGMA, gamma=GAMMA,
             days=DAYS):
    """
    Run a single-cell SEIR simulation.

    Returns a DataFrame with columns: day, S, E, I, R, total_infected.
    """
    S = N - I0 - E0 - R0
    E = E0
    I = I0
    R = R0

    rows = []
    for day in range(days + 1):
        rows.append({
            "day": day,
            "S": round(S, 1),
            "E": round(E, 1),
            "I": round(I, 1),
            "R": round(R, 1),
            "total_infected": round(I + R, 1),
        })
        S, E, I, R = seir_step(S, E, I, R, beta, sigma, gamma, N)

    return pd.DataFrame(rows)


def apply_intervention(beta, intervention, strength=0.5, day_start=7):
    """
    Modify transmission rate beta based on intervention type and strength.

    Parameters
    ----------
    beta : float
        Base transmission rate.
    intervention : str
        One of: 'none', 'testing_vans', 'lockdown', 'vaccination'.
    strength : float
        Intervention effectiveness (0 = no effect, 1 = maximum effect).
    day_start : int
        Day on which the intervention begins.

    Returns
    -------
    beta_fn : callable
        Function(day) -> effective beta for that day.
    """
    if intervention == "none":
        return lambda day: beta

    if intervention == "testing_vans":
        # Testing vans detect and isolate cases, reducing effective spread
        reduction = strength * 0.4  # max 40% reduction
        return lambda day: beta * (1 - reduction) if day >= day_start else beta

    if intervention == "lockdown":
        # Lockdown reduces contacts strongly
        reduction = strength * 0.7  # max 70% reduction
        return lambda day: beta * (1 - reduction) if day >= day_start else beta

    if intervention == "vaccination":
        # Vaccination reduces susceptible pool over time (modeled as beta decay)
        reduction = strength * 0.5  # max 50% reduction
        return lambda day: beta * (1 - reduction * min((day - day_start) / 14, 1.0)) \
            if day >= day_start else beta

    return lambda day: beta


def run_seir_with_intervention(N, intervention="none", strength=0.5,
                               day_start=7, I0=10, days=DAYS):
    """
    Run SEIR with a given intervention. Returns DataFrame with an extra
    'intervention' column and effective beta per day.
    """
    beta_fn = apply_intervention(BETA, intervention, strength, day_start)
    S = N - I0
    E = 0.0
    I = float(I0)
    R = 0.0

    rows = []
    for day in range(days + 1):
        beta_eff = beta_fn(day)
        rows.append({
            "day": day,
            "S": round(S, 1),
            "E": round(E, 1),
            "I": round(I, 1),
            "R": round(R, 1),
            "total_infected": round(I + R, 1),
            "beta_eff": round(beta_eff, 4),
            "intervention": intervention,
        })
        S, E, I, R = seir_step(S, E, I, R, beta_eff, SIGMA, GAMMA, N)

    return pd.DataFrame(rows)


def compare_interventions(N, interventions=None, strengths=None,
                          day_start=7, I0=10, days=DAYS):
    """
    Run SEIR for multiple interventions and return a combined DataFrame.

    Parameters
    ----------
    N : int
        Population size.
    interventions : list of str
        Intervention names to compare (default: ['none', 'testing_vans',
        'lockdown', 'vaccination']).
    strengths : dict
        {intervention_name: strength} overrides.
    day_start : int
        Day interventions begin.
    I0 : int
        Initial infectious count.
    days : int
        Simulation horizon.

    Returns
    -------
    pd.DataFrame with all scenarios stacked.
    """
    if interventions is None:
        interventions = ["none", "testing_vans", "lockdown", "vaccination"]
    if strengths is None:
        strengths = {}

    frames = []
    for iv in interventions:
        strength = strengths.get(iv, 0.5)
        df = run_seir_with_intervention(
            N, intervention=iv, strength=strength,
            day_start=day_start, I0=I0, days=days,
        )
        frames.append(df)

    return pd.concat(frames, ignore_index=True)


def peak_infection(df):
    """Return peak I value and the day it occurs."""
    idx = df["I"].idxmax()
    return int(df.loc[idx, "I"]), int(df.loc[idx, "day"])


def total_infected(df):
    """Return final total infected (I + R at last day)."""
    return int(df.iloc[-1]["total_infected"])


def intervention_impact(baseline_df, intervention_df):
    """
    Compute impact of an intervention vs baseline (no intervention).

    Returns dict with peak reduction %, total infected reduction %, and
    days delayed to peak.
    """
    base_peak, base_peak_day = peak_infection(baseline_df)
    int_peak, int_peak_day = peak_infection(intervention_df)
    base_total = total_infected(baseline_df)
    int_total = total_infected(intervention_df)

    peak_reduction = (base_peak - int_peak) / base_peak * 100 if base_peak > 0 else 0
    total_reduction = (base_total - int_total) / base_total * 100 if base_total > 0 else 0
    days_delayed = int_peak_day - base_peak_day

    return {
        "baseline_peak": int(base_peak),
        "baseline_peak_day": int(base_peak_day),
        "intervention_peak": int(int_peak),
        "intervention_peak_day": int(int_peak_day),
        "peak_reduction_pct": round(peak_reduction, 1),
        "baseline_total_infected": int(base_total),
        "intervention_total_infected": int(int_total),
        "total_reduction_pct": round(total_reduction, 1),
        "days_peak_delayed": days_delayed,
    }


def simulate_zone(zone_row, interventions=None, day_start=7, I0=10, days=DAYS):
    """
    Run SEIR for a single zone with all interventions compared.

    Returns dict with per-intervention results and impact metrics.
    """
    N = int(zone_row.get("population", POPULATION_DEFAULT))
    zone_id = zone_row.get("h3_cell", zone_row.get("zone_name", "unknown"))

    if interventions is None:
        interventions = ["none", "testing_vans", "lockdown", "vaccination"]

    comparison = compare_interventions(
        N, interventions=interventions, day_start=day_start, I0=I0, days=days,
    )

    baseline = comparison[comparison["intervention"] == "none"]
    results = {"zone_id": zone_id, "population": N, "scenarios": {}}

    for iv in interventions:
        if iv == "none":
            continue
        iv_df = comparison[comparison["intervention"] == iv]
        impact = intervention_impact(baseline, iv_df)
        results["scenarios"][iv] = {
            "peak_infected": int(iv_df["I"].max()),
            "peak_day": int(iv_df.loc[iv_df["I"].idxmax(), "day"]),
            "total_infected": int(iv_df.iloc[-1]["total_infected"]),
            "impact_vs_baseline": impact,
        }

    # Baseline scenario
    results["scenarios"]["none"] = {
        "peak_infected": int(baseline["I"].max()),
        "peak_day": int(baseline.loc[baseline["I"].idxmax(), "day"]),
        "total_infected": int(baseline.iloc[-1]["total_infected"]),
        "impact_vs_baseline": None,
    }

    # Save per-zone time series
    comparison_path = os.path.join(OUT_DIR, f"seir_{zone_id}.csv")
    comparison.to_csv(comparison_path, index=False)

    return results


def simulate_all_zones(zones_df, interventions=None, day_start=7, I0=10, days=DAYS):
    """
    Run SEIR what-if simulation for all zones.

    Returns list of zone result dicts and saves summary to JSON.
    """
    if interventions is None:
        interventions = ["none", "testing_vans", "lockdown", "vaccination"]

    all_results = []
    for _, zone in zones_df.iterrows():
        result = simulate_zone(zone, interventions=interventions,
                               day_start=day_start, I0=I0, days=days)
        all_results.append(result)

    # Save summary
    summary_path = os.path.join(OUT_DIR, "seir_summary.json")
    with open(summary_path, "w") as f:
        json.dump(all_results, f, indent=2)

    return all_results


def print_summary(results):
    """Print a human-readable summary of all zone simulations."""
    print("=" * 70)
    print("AyuOra SEIR What-If Simulator - Summary")
    print("=" * 70)

    for r in results:
        zone_id = r["zone_id"]
        pop = r["population"]
        print(f"\nZone {zone_id} (population {pop:,}):")
        print(f"  {'Scenario':<18} {'Peak Inf':>10} {'Peak Day':>9} {'Total Inf':>10} {'Peak red%':>8} {'Total red%':>8} {'Days delayed':>12}")
        for scen, data in r["scenarios"].items():
            impact = data["impact_vs_baseline"]
            if impact is None:
                print(f"  {scen:<18} {data['peak_infected']:>10} {data['peak_day']:>9} "
                      f"{data['total_infected']:>10} {'-':>8} {'-':>8} {'-':>12}")
            else:
                print(f"  {scen:<18} {data['peak_infected']:>10} {data['peak_day']:>9} "
                      f"{data['total_infected']:>10} {impact['peak_reduction_pct']:>7.1f}% "
                      f"{impact['total_reduction_pct']:>7.1f}% {impact['days_peak_delayed']:>12}")

    print("\nSaved per-zone time series to models/output/seir_<zone>.csv")
    print(f"Saved summary to models/output/seir_summary.json")
    print("=" * 70)


def main():
    zones = load_zones()
    if zones.empty:
        print("No zone data found. Run data generator first.")
        return

    print(f"[Load] {len(zones)} zones loaded")
    print(f"[SEIR] Simulating {DAYS} days, interventions start day 7")

    results = simulate_all_zones(zones)
    print_summary(results)


if __name__ == "__main__":
    main()
