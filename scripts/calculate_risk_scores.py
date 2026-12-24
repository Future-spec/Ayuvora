"""Calculate explainable, prototype-only daily risk scores for Ayuvora.

Inputs (created by scripts/prepare_data.py):
    data/processed/daily_area_features.csv
    data/processed/mobility_edges_clean.csv

Output:
    data/processed/risk_scores_daily.csv

Uses only Python's standard library. All scores are heuristic indicators for
SIMULATED demonstration data, not disease probabilities or clinical advice.
"""

from __future__ import annotations

import csv
import math
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# 1. Configuration
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent if SCRIPT_DIR.name.lower() == "scripts" else SCRIPT_DIR
PROCESSED_DIR = Path(__import__("os").environ.get("AYUVORA_PROCESSED_DIR", PROJECT_DIR / "data" / "processed"))

DAILY_FEATURES_FILE = PROCESSED_DIR / "daily_area_features.csv"
MOBILITY_FILE = PROCESSED_DIR / "mobility_edges_clean.csv"
OUTPUT_FILE = PROCESSED_DIR / "risk_scores_daily.csv"

# Only the preceding days are used to calculate a row's baseline.
BASELINE_WINDOW_DAYS = 28
MIN_BASELINE_DAYS = 14

# A positive robust deviation of 5 scale units or more maps to 100.
ROBUST_Z_FOR_MAX_SCORE = 5.0

# Top-level weights. They sum to exactly 1.00.
RISK_WEIGHTS = {
    "clinic": 0.45,
    "pharmacy": 0.30,
    "mobility": 0.15,
    "weather": 0.10,
}

# Sub-weights within the clinic score.
CLINIC_WEIGHTS = {
    "clinic_visits": 0.25,
    "fever_cases": 0.45,
    "vector_borne_suspected": 0.30,
}

# Sub-weights within the pharmacy score.
PHARMACY_WEIGHTS = {
    "fever_medicine_units": 0.50,
    "ors_units": 0.25,
    "mosquito_repellent_units": 0.25,
}

# Sub-weights within the weather score.
WEATHER_WEIGHTS = {
    "rainfall_anomaly": 0.50,
    "humidity_suitability": 0.30,
    "temperature_suitability": 0.20,
}

DAILY_REQUIRED_COLUMNS = {
    "date",
    "week_start",
    "area_id",
    "area_name",
    "clinic_visits",
    "fever_cases",
    "dengue_suspected",
    "malaria_suspected",
    "fever_medicine_units",
    "ors_units",
    "mosquito_repellent_units",
    "rainfall_mm",
    "humidity_percent",
    "temperature_c",
    "estimated_daily_inbound_trips",
    "dataset_label",
}

MOBILITY_REQUIRED_COLUMNS = {
    "week_start",
    "origin_area_id",
    "destination_area_id",
    "estimated_daily_trips",
}


# ---------------------------------------------------------------------------
# 2. CSV and validation helpers
# ---------------------------------------------------------------------------


def read_csv_rows(path: Path, required_columns: set[str]) -> list[dict[str, str]]:
    """Read a CSV and validate its header and non-empty contents."""
    if not path.exists():
        raise FileNotFoundError(
            f"Required file not found: {path}\n"
            "Run the data preparation step first: python scripts/prepare_data.py"
        )

    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        actual_columns = set(reader.fieldnames or [])
        missing = required_columns - actual_columns

        if missing:
            raise ValueError(
                f"{path.name} is missing required columns: "
                f"{', '.join(sorted(missing))}"
            )

        rows = list(reader)

    if not rows:
        raise ValueError(f"{path.name} contains a header but no data rows.")

    return rows


def parse_iso_date(value: str, column: str, file_label: str) -> date:
    """Parse YYYY-MM-DD dates and raise a useful error if invalid."""
    try:
        return date.fromisoformat(value.strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Invalid date '{value}' in {file_label}, column '{column}'. "
            "Expected YYYY-MM-DD."
        ) from exc


def parse_number(value: str, column: str, row_label: str) -> float:
    """Parse a finite numeric CSV value."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Missing or non-numeric value in {column} for {row_label}: {value!r}"
        ) from exc

    if not math.isfinite(number):
        raise ValueError(f"Non-finite value in {column} for {row_label}: {value!r}")

    return number


def weighted_score(parts: dict[str, float | None], weights: dict[str, float]) -> float | None:
    """Calculate a weighted mean; return None if any required part is missing."""
    if any(parts.get(name) is None for name in weights):
        return None

    return sum(float(parts[name]) * weight for name, weight in weights.items())


def clamp(value: float, lower: float = 0.0, upper: float = 100.0) -> float:
    return max(lower, min(upper, value))


# ---------------------------------------------------------------------------
# 3. Explainable rolling anomaly score
# ---------------------------------------------------------------------------


def rolling_increase_score(current_value: float, previous_values: list[float]) -> float | None:
    """Convert an unusually high value into a 0-100 score.

    Baseline = median of up to the previous 28 days (today is excluded).
    Robust scale = max(1.4826 * MAD, sqrt(max(median, 1)), 1).
    Robust deviation = (today - baseline) / robust scale.
    Score = clamp(robust deviation / 5 * 100, 0, 100).

    The square-root/count floor prevents a zero MAD in small integer count
    series from making tiny changes look infinitely large. Downward changes
    do not increase outbreak risk, so their score is zero.
    """
    history = previous_values[-BASELINE_WINDOW_DAYS:]
    if len(history) < MIN_BASELINE_DAYS:
        return None

    baseline_median = statistics.median(history)
    absolute_deviations = [abs(value - baseline_median) for value in history]
    mad = statistics.median(absolute_deviations)

    robust_scale = max(
        1.4826 * mad,
        math.sqrt(max(baseline_median, 1.0)),
        1.0,
    )

    robust_deviation = (current_value - baseline_median) / robust_scale
    return clamp((robust_deviation / ROBUST_Z_FOR_MAX_SCORE) * 100.0)


# ---------------------------------------------------------------------------
# 4. Weather context scores (transparent heuristics, not medical thresholds)
# ---------------------------------------------------------------------------


def humidity_suitability_score(humidity_percent: float) -> float:
    """Illustrative humidity context: 0 at/below 55%, 100 at/above 85%."""
    return clamp((humidity_percent - 55.0) / (85.0 - 55.0) * 100.0)


def temperature_suitability_score(temperature_c: float) -> float:
    """Illustrative temperature context: ramps to 100 from 18-24 C,
    remains 100 from 24-32 C, then ramps down to 0 from 32-38 C.
    """
    if temperature_c <= 18.0 or temperature_c >= 38.0:
        return 0.0
    if temperature_c < 24.0:
        return ((temperature_c - 18.0) / 6.0) * 100.0
    if temperature_c <= 32.0:
        return 100.0
    return ((38.0 - temperature_c) / 6.0) * 100.0


# ---------------------------------------------------------------------------
# 5. Load and validate daily features
# ---------------------------------------------------------------------------


def load_daily_features() -> list[dict[str, Any]]:
    raw_rows = read_csv_rows(DAILY_FEATURES_FILE, DAILY_REQUIRED_COLUMNS)
    rows: list[dict[str, Any]] = []
    seen_keys: set[tuple[date, str]] = set()

    numeric_columns = [
        "clinic_visits",
        "fever_cases",
        "dengue_suspected",
        "malaria_suspected",
        "fever_medicine_units",
        "ors_units",
        "mosquito_repellent_units",
        "rainfall_mm",
        "humidity_percent",
        "temperature_c",
        "estimated_daily_inbound_trips",
    ]

    for row_number, raw in enumerate(raw_rows, start=2):
        row_date = parse_iso_date(raw["date"], "date", DAILY_FEATURES_FILE.name)
        week_start = parse_iso_date(
            raw["week_start"], "week_start", DAILY_FEATURES_FILE.name
        )
        area_id = raw["area_id"].strip()
        area_name = raw["area_name"].strip()
        label = raw["dataset_label"].strip().upper()

        if not area_id or not area_name:
            raise ValueError(
                f"Blank area_id or area_name in {DAILY_FEATURES_FILE.name}, row {row_number}."
            )
        if label not in {"SIMULATED", "OBSERVED", "MIXED", "UNKNOWN"}:
            raise ValueError(
                f"Expected SIMULATED, OBSERVED, MIXED or UNKNOWN data in {DAILY_FEATURES_FILE.name}, row {row_number}; "
                f"found dataset_label={raw['dataset_label']!r}."
            )

        key = (row_date, area_id)
        if key in seen_keys:
            raise ValueError(
                f"Duplicate date + area_id in {DAILY_FEATURES_FILE.name}: {key}. "
                "Resolve duplicates before calculating risk scores."
            )
        seen_keys.add(key)

        parsed: dict[str, Any] = {
            "date_obj": row_date,
            "date": row_date.isoformat(),
            "week_start_obj": week_start,
            "week_start": week_start.isoformat(),
            "area_id": area_id,
            "area_name": area_name,
            "dataset_label": label,
        }

        for column in numeric_columns:
            number = parse_number(raw[column], column, f"{area_id} on {row_date}")
            if column != "temperature_c" and number < 0:
                raise ValueError(
                    f"Negative value in {column} for {area_id} on {row_date}: {number}"
                )
            parsed[column] = number

        if not 0.0 <= parsed["humidity_percent"] <= 100.0:
            raise ValueError(
                f"humidity_percent must be between 0 and 100 for {area_id} on {row_date}."
            )

        rows.append(parsed)

    rows.sort(key=lambda item: (item["date_obj"], item["area_id"]))
    return rows


# ---------------------------------------------------------------------------
# 6. Load mobility links
# ---------------------------------------------------------------------------


def load_mobility_edges(valid_area_ids: set[str]) -> dict[tuple[str, str], list[tuple[str, float]]]:
    raw_rows = read_csv_rows(MOBILITY_FILE, MOBILITY_REQUIRED_COLUMNS)
    # Key: (week_start, destination area) -> [(origin area, trips), ...]
    inbound_by_week_and_area: dict[tuple[str, str], list[tuple[str, float]]] = defaultdict(list)
    seen_edges: set[tuple[str, str, str]] = set()

    for row_number, raw in enumerate(raw_rows, start=2):
        week_start = parse_iso_date(
            raw["week_start"], "week_start", MOBILITY_FILE.name
        ).isoformat()
        origin = raw["origin_area_id"].strip()
        destination = raw["destination_area_id"].strip()
        trips = parse_number(
            raw["estimated_daily_trips"],
            "estimated_daily_trips",
            f"mobility row {row_number}",
        )

        if trips < 0:
            raise ValueError(f"Negative mobility trips in row {row_number}.")
        if origin not in valid_area_ids or destination not in valid_area_ids:
            raise ValueError(
                f"Unknown area ID in mobility row {row_number}: {origin} -> {destination}."
            )
        if origin == destination:
            raise ValueError(
                f"Self-link in mobility row {row_number}: {origin} -> {destination}."
            )

        edge_key = (week_start, origin, destination)
        if edge_key in seen_edges:
            raise ValueError(f"Duplicate mobility edge in {MOBILITY_FILE.name}: {edge_key}.")
        seen_edges.add(edge_key)

        inbound_by_week_and_area[(week_start, destination)].append((origin, trips))

    return inbound_by_week_and_area


# ---------------------------------------------------------------------------
# 7. Calculate clinic, pharmacy and weather scores by area/day
# ---------------------------------------------------------------------------


def calculate_local_component_scores(rows: list[dict[str, Any]]) -> None:
    by_area: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_area[row["area_id"]].append(row)

    for area_rows in by_area.values():
        histories: dict[str, list[float]] = defaultdict(list)

        for row in sorted(area_rows, key=lambda item: item["date_obj"]):
            vector_borne_suspected = (
                row["dengue_suspected"] + row["malaria_suspected"]
            )
            row["vector_borne_suspected"] = vector_borne_suspected

            # Clinic score: overall clinic attendance + fever + suspected
            # vector-borne symptoms. All baselines use previous days only.
            row["clinic_visits_score"] = rolling_increase_score(
                row["clinic_visits"], histories["clinic_visits"]
            )
            row["fever_cases_score"] = rolling_increase_score(
                row["fever_cases"], histories["fever_cases"]
            )
            row["vector_borne_suspected_score"] = rolling_increase_score(
                vector_borne_suspected, histories["vector_borne_suspected"]
            )
            row["clinic_score"] = weighted_score(
                {
                    "clinic_visits": row["clinic_visits_score"],
                    "fever_cases": row["fever_cases_score"],
                    "vector_borne_suspected": row["vector_borne_suspected_score"],
                },
                CLINIC_WEIGHTS,
            )

            # Pharmacy score: fever medicines, ORS and mosquito repellent.
            row["fever_medicine_score"] = rolling_increase_score(
                row["fever_medicine_units"], histories["fever_medicine_units"]
            )
            row["ors_score"] = rolling_increase_score(
                row["ors_units"], histories["ors_units"]
            )
            row["mosquito_repellent_score"] = rolling_increase_score(
                row["mosquito_repellent_units"], histories["mosquito_repellent_units"]
            )
            row["pharmacy_score"] = weighted_score(
                {
                    "fever_medicine_units": row["fever_medicine_score"],
                    "ors_units": row["ors_score"],
                    "mosquito_repellent_units": row["mosquito_repellent_score"],
                },
                PHARMACY_WEIGHTS,
            )

            # Weather score: rainfall anomaly plus transparent humidity and
            # temperature context heuristics.
            row["rainfall_anomaly_score"] = rolling_increase_score(
                row["rainfall_mm"], histories["rainfall_mm"]
            )
            row["humidity_suitability_score"] = humidity_suitability_score(
                row["humidity_percent"]
            )
            row["temperature_suitability_score"] = temperature_suitability_score(
                row["temperature_c"]
            )
            row["weather_score"] = weighted_score(
                {
                    "rainfall_anomaly": row["rainfall_anomaly_score"],
                    "humidity_suitability": row["humidity_suitability_score"],
                    "temperature_suitability": row["temperature_suitability_score"],
                },
                WEATHER_WEIGHTS,
            )

            row["baseline_days_used"] = min(
                len(histories["fever_cases"]), BASELINE_WINDOW_DAYS
            )

            # Append today only after today's scores are calculated. This
            # prevents the current day from leaking into its own baseline.
            history_values = {
                "clinic_visits": row["clinic_visits"],
                "fever_cases": row["fever_cases"],
                "vector_borne_suspected": vector_borne_suspected,
                "fever_medicine_units": row["fever_medicine_units"],
                "ors_units": row["ors_units"],
                "mosquito_repellent_units": row["mosquito_repellent_units"],
                "rainfall_mm": row["rainfall_mm"],
            }
            for metric, value in history_values.items():
                histories[metric].append(value)


# ---------------------------------------------------------------------------
# 8. Calculate mobility exposure and final weighted risk
# ---------------------------------------------------------------------------


def calculate_mobility_and_final_scores(
    rows: list[dict[str, Any]],
    inbound_edges: dict[tuple[str, str], list[tuple[str, float]]],
) -> None:
    clinic_score_lookup: dict[tuple[str, str], float | None] = {
        (row["date"], row["area_id"]): row["clinic_score"] for row in rows
    }

    for row in rows:
        edges = inbound_edges.get((row["week_start"], row["area_id"]), [])
        weighted_total = 0.0
        total_trips = 0.0
        linked_areas_used = 0

        for origin_area_id, trips in edges:
            origin_clinic_score = clinic_score_lookup.get((row["date"], origin_area_id))
            if origin_clinic_score is None or trips <= 0:
                continue
            weighted_total += origin_clinic_score * trips
            total_trips += trips
            linked_areas_used += 1

        if total_trips > 0:
            # How elevated are the clinic signals in places sending movement
            # into this area? This is a flow-weighted neighbour exposure score.
            row["mobility_score"] = weighted_total / total_trips
        elif not edges:
            row["mobility_score"] = 0.0
        else:
            # Usually occurs during the first 14 days, before clinic baselines
            # are available for connected areas.
            row["mobility_score"] = None

        row["mobility_linked_areas_used"] = linked_areas_used

        component_scores = {
            "clinic": row["clinic_score"],
            "pharmacy": row["pharmacy_score"],
            "mobility": row["mobility_score"],
            "weather": row["weather_score"],
        }

        if any(value is None for value in component_scores.values()):
            row["overall_risk_score"] = None
            row["risk_level"] = "INSUFFICIENT_BASELINE"
            row["risk_explanation"] = (
                f"At least {MIN_BASELINE_DAYS} previous days are required to establish "
                "the rolling baseline. No final score is shown until all four "
                "component scores are available."
            )
            continue

        overall = sum(
            float(component_scores[name]) * weight
            for name, weight in RISK_WEIGHTS.items()
        )
        row["overall_risk_score"] = overall

        if overall < 30:
            row["risk_level"] = "LOW"
        elif overall < 60:
            row["risk_level"] = "MODERATE"
        elif overall < 80:
            row["risk_level"] = "HIGH"
        else:
            row["risk_level"] = "CRITICAL"

        ranked = sorted(
            [(name.title(), float(score)) for name, score in component_scores.items()],
            key=lambda item: item[1],
            reverse=True,
        )
        top_two = ", ".join(f"{name} {score:.1f}/100" for name, score in ranked[:2])
        row["risk_explanation"] = (
            f"Overall = 45% Clinic + 30% Pharmacy + 15% Mobility + 10% Weather. "
            f"Highest component scores: {top_two}. "
            f"Mobility reflects flow-weighted clinic scores in connected origin areas."
        )


# ---------------------------------------------------------------------------
# 9. Write a transparent output CSV
# ---------------------------------------------------------------------------

OUTPUT_COLUMNS = [
    "date",
    "area_id",
    "area_name",
    "baseline_days_used",
    "clinic_visits",
    "fever_cases",
    "vector_borne_suspected",
    "clinic_visits_score",
    "fever_cases_score",
    "vector_borne_suspected_score",
    "clinic_score",
    "fever_medicine_units",
    "ors_units",
    "mosquito_repellent_units",
    "fever_medicine_score",
    "ors_score",
    "mosquito_repellent_score",
    "pharmacy_score",
    "estimated_daily_inbound_trips",
    "mobility_linked_areas_used",
    "mobility_score",
    "rainfall_mm",
    "rainfall_anomaly_score",
    "humidity_percent",
    "humidity_suitability_score",
    "temperature_c",
    "temperature_suitability_score",
    "weather_score",
    "overall_risk_score",
    "risk_level",
    "risk_explanation",
    "dataset_label",
]

SCORE_COLUMNS = {
    "clinic_visits_score",
    "fever_cases_score",
    "vector_borne_suspected_score",
    "clinic_score",
    "fever_medicine_score",
    "ors_score",
    "mosquito_repellent_score",
    "pharmacy_score",
    "mobility_score",
    "rainfall_anomaly_score",
    "humidity_suitability_score",
    "temperature_suitability_score",
    "weather_score",
    "overall_risk_score",
}


def output_value(column: str, value: Any) -> Any:
    if value is None:
        return ""
    if column in SCORE_COLUMNS:
        return round(float(value), 2)
    if isinstance(value, float):
        return round(value, 2)
    return value


def main() -> None:
    print("Ayuvora risk scoring started")
    print(f"Reading daily features: {DAILY_FEATURES_FILE}")
    print(f"Reading mobility edges: {MOBILITY_FILE}")

    rows = load_daily_features()
    area_ids = {row["area_id"] for row in rows}
    inbound_edges = load_mobility_edges(area_ids)

    calculate_local_component_scores(rows)
    calculate_mobility_and_final_scores(rows, inbound_edges)

    with OUTPUT_FILE.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                column: output_value(column, row.get(column))
                for column in OUTPUT_COLUMNS
            })

    scored_rows = [row for row in rows if row["overall_risk_score"] is not None]
    insufficient_rows = len(rows) - len(scored_rows)
    print("\nRISK SCORING COMPLETED")
    print(f"Rows processed: {len(rows):,}")
    print(f"Rows with a final risk score: {len(scored_rows):,}")
    print(f"Rows awaiting baseline: {insufficient_rows:,}")
    print(f"Areas: {len(area_ids)}")
    print(f"Date range: {rows[0]['date']} to {rows[-1]['date']}")
    print(f"Output saved to: {OUTPUT_FILE}")
    print("Reminder: scores are simulated, heuristic prioritisation indicators; not outbreak probabilities.")


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError) as error:
        raise SystemExit(f"\nERROR: {error}") from error
