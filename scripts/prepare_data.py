"""Prepare Ayuvora's six simulated CSV datasets for analysis.

Input folder (relative to this script): ../data/simulated/
Outputs (relative to this script): ../data/processed/

All input data are synthetic demonstration data. This script performs data
validation and feature preparation; it does not make clinical predictions.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import sys
import io

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.csv_encoding import read_csv_text

try:
    import polars as pl
except ImportError as exc:  # Friendly dependency error for first-time setup.
    raise SystemExit(
        "Polars is not installed. Run: python -m pip install polars\n"
        f"Original import error: {exc}"
    )


# ---------------------------------------------------------------------------
# 1. Paths and expected input files
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
INPUT_DIR = Path(__import__("os").environ.get("AYUVORA_INPUT_DIR", PROJECT_DIR / "data" / "simulated"))
OUTPUT_DIR = Path(__import__("os").environ.get("AYUVORA_OUTPUT_DIR", PROJECT_DIR / "data" / "processed"))

FILES = {
    "areas": INPUT_DIR / "area_metadata.csv",
    "clinic": INPUT_DIR / "clinic_reports.csv",
    "pharmacy": INPUT_DIR / "pharmacy_sales.csv",
    "weather": INPUT_DIR / "weather_data.csv",
    "mobility": INPUT_DIR / "mobility_data.csv",
    "outbreaks": INPUT_DIR / "outbreak_reports.csv",
}

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

DAILY_KEYS = ["date", "area_id"]

REQUIRED_COLUMNS = {
    "areas": {
        "area_id", "area_name", "latitude", "longitude",
        "population_estimate", "h3_resolution", "h3_cell", "area_type",
        "data_origin", "is_simulated",
    },
    "clinic": {
        "date", "area_id", "clinic_visits", "fever_cases",
        "respiratory_cases", "diarrhoea_cases", "dengue_suspected",
        "malaria_suspected", "data_origin", "is_simulated",
    },
    "pharmacy": {
        "date", "area_id", "fever_medicine_units", "ors_units",
        "cough_cold_medicine_units", "mosquito_repellent_units",
        "data_origin", "is_simulated",
    },
    "weather": {
        "date", "area_id", "temperature_c", "rainfall_mm",
        "humidity_percent", "data_origin", "is_simulated",
    },
    "mobility": {
        "week_start", "origin_area_id", "destination_area_id",
        "estimated_daily_trips", "distance_km", "data_origin",
        "is_simulated",
    },
    "outbreaks": {
        "outbreak_id", "report_date", "area_id", "area_name", "disease",
        "cases", "deaths", "start_date", "status", "data_origin",
        "is_simulated",
    },
}


# ---------------------------------------------------------------------------
# 2. Small validation helpers
# ---------------------------------------------------------------------------

def load_csv(name: str) -> pl.DataFrame:
    """Read a CSV and verify that its required columns are present."""
    path = FILES[name]
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {name} dataset: {path}\n"
            "Check that the simulated CSV files are inside data/simulated/."
        )

    decoded, _encoding = read_csv_text(path)
    frame = pl.read_csv(io.BytesIO(decoded.encode("utf-8")), infer_schema_length=10_000)
    missing = REQUIRED_COLUMNS[name] - set(frame.columns)
    if missing:
        raise ValueError(
            f"{path.name} is missing required columns: {', '.join(sorted(missing))}"
        )
    if frame.is_empty():
        raise ValueError(f"{path.name} has a header but no data rows.")
    return frame


def parse_date_column(frame: pl.DataFrame, column: str, file_label: str) -> pl.DataFrame:
    """Parse an ISO YYYY-MM-DD string into a Polars Date column."""
    result = frame.with_columns(
        pl.col(column).cast(pl.String).str.strptime(
            pl.Date, format="%Y-%m-%d", strict=False
        ).alias(column)
    )
    bad_count = result.select(pl.col(column).is_null().sum()).item()
    if bad_count:
        raise ValueError(
            f"{file_label}: {bad_count} invalid or blank values in '{column}'. "
            "Expected YYYY-MM-DD dates."
        )
    return result


def cast_numeric(frame: pl.DataFrame, columns: list[str], file_label: str) -> pl.DataFrame:
    """Cast selected columns to numbers and reject unparseable values."""
    result = frame.with_columns(
        [pl.col(column).cast(pl.Float64, strict=False).alias(column) for column in columns]
    )
    for column in columns:
        bad_count = result.select(pl.col(column).is_null().sum()).item()
        if bad_count:
            raise ValueError(
                f"{file_label}: {bad_count} missing/non-numeric values in '{column}'."
            )
    return result


def ensure_unique_keys(frame: pl.DataFrame, keys: list[str], label: str) -> None:
    duplicate_count = (
        frame.group_by(keys).len().filter(pl.col("len") > 1).height
    )
    if duplicate_count:
        raise ValueError(
            f"{label} contains {duplicate_count} duplicate rows for key(s) {keys}. "
            "Resolve duplicates before joining so counts are not multiplied."
        )


def ensure_same_daily_keys(
    left: pl.DataFrame, right: pl.DataFrame, left_name: str, right_name: str
) -> None:
    left_only = left.select(DAILY_KEYS).join(
        right.select(DAILY_KEYS), on=DAILY_KEYS, how="anti"
    ).height
    right_only = right.select(DAILY_KEYS).join(
        left.select(DAILY_KEYS), on=DAILY_KEYS, how="anti"
    ).height
    if left_only or right_only:
        raise ValueError(
            f"Daily keys do not match between {left_name} and {right_name}: "
            f"{left_only} rows only in {left_name}, {right_only} rows only in {right_name}."
        )


def ensure_known_areas(
    frame: pl.DataFrame, area_ids: pl.DataFrame, columns: list[str], label: str
) -> None:
    known = area_ids.select("area_id").unique()
    for column in columns:
        invalid = (
            frame.select(pl.col(column).alias("area_id"))
            .unique()
            .join(known, on="area_id", how="anti")
        )
        if invalid.height:
            values = invalid.get_column("area_id").to_list()
            raise ValueError(f"{label} contains unknown area IDs in {column}: {values}")


# ---------------------------------------------------------------------------
# 3. Load and clean the six input datasets
# ---------------------------------------------------------------------------

print("Ayuvora data preparation started")
print(f"Reading uploaded data from: {INPUT_DIR}")

areas = load_csv("areas")
clinic = load_csv("clinic")
pharmacy = load_csv("pharmacy")
weather = load_csv("weather")
mobility = load_csv("mobility")
outbreaks = load_csv("outbreaks")

# Parse date fields.
for name, frame, column in [
    ("clinic_reports.csv", clinic, "date"),
    ("pharmacy_sales.csv", pharmacy, "date"),
    ("weather_data.csv", weather, "date"),
    ("mobility_data.csv", mobility, "week_start"),
    ("outbreak_reports.csv", outbreaks, "report_date"),
    ("outbreak_reports.csv", outbreaks, "start_date"),
]:
    parsed = parse_date_column(frame, column, name)
    if name == "clinic_reports.csv":
        clinic = parsed
    elif name == "pharmacy_sales.csv":
        pharmacy = parsed
    elif name == "weather_data.csv":
        weather = parsed
    elif name == "mobility_data.csv":
        mobility = parsed
    else:
        outbreaks = parsed

# Cast numeric columns.
areas = cast_numeric(
    areas,
    ["latitude", "longitude", "population_estimate", "h3_resolution"],
    "area_metadata.csv",
)
clinic = cast_numeric(
    clinic,
    ["clinic_visits", "fever_cases", "respiratory_cases", "diarrhoea_cases",
     "dengue_suspected", "malaria_suspected"],
    "clinic_reports.csv",
)
pharmacy = cast_numeric(
    pharmacy,
    ["fever_medicine_units", "ors_units", "cough_cold_medicine_units",
     "mosquito_repellent_units"],
    "pharmacy_sales.csv",
)
weather = cast_numeric(
    weather,
    ["temperature_c", "rainfall_mm", "humidity_percent"],
    "weather_data.csv",
)
mobility = cast_numeric(
    mobility, ["estimated_daily_trips", "distance_km"], "mobility_data.csv"
)
outbreaks = cast_numeric(outbreaks, ["cases", "deaths"], "outbreak_reports.csv")

# Validate join keys before combining anything.
ensure_unique_keys(areas, ["area_id"], "area_metadata.csv")
ensure_unique_keys(clinic, DAILY_KEYS, "clinic_reports.csv")
ensure_unique_keys(pharmacy, DAILY_KEYS, "pharmacy_sales.csv")
ensure_unique_keys(weather, DAILY_KEYS, "weather_data.csv")
ensure_unique_keys(
    mobility, ["week_start", "origin_area_id", "destination_area_id"],
    "mobility_data.csv",
)
ensure_unique_keys(outbreaks, ["outbreak_id"], "outbreak_reports.csv")

area_ids = areas.select("area_id").unique()
ensure_known_areas(clinic, area_ids, ["area_id"], "clinic_reports.csv")
ensure_known_areas(pharmacy, area_ids, ["area_id"], "pharmacy_sales.csv")
ensure_known_areas(weather, area_ids, ["area_id"], "weather_data.csv")
ensure_known_areas(outbreaks, area_ids, ["area_id"], "outbreak_reports.csv")
ensure_known_areas(
    mobility, area_ids, ["origin_area_id", "destination_area_id"],
    "mobility_data.csv",
)

ensure_same_daily_keys(clinic, pharmacy, "clinic", "pharmacy")
ensure_same_daily_keys(clinic, weather, "clinic", "weather")

# All source tables are demonstration data. Warn if a source marker is unexpected.
for label, frame in [
    ("areas", areas), ("clinic", clinic), ("pharmacy", pharmacy),
    ("weather", weather), ("mobility", mobility), ("outbreaks", outbreaks),
]:
    if "data_origin" in frame.columns:
        origins = frame.get_column("data_origin").drop_nulls().unique().to_list()
        if any(str(value).upper() != "SIMULATED" for value in origins):
            print(f"WARNING: {label} contains data_origin values other than SIMULATED: {origins}")


# ---------------------------------------------------------------------------
# 4. Aggregate weekly mobility into area-level inbound/outbound features
# ---------------------------------------------------------------------------

outbound = (
    mobility.group_by(["week_start", "origin_area_id"])
    .agg(pl.col("estimated_daily_trips").sum().alias("estimated_daily_outbound_trips"))
    .rename({"origin_area_id": "area_id"})
)

inbound = (
    mobility.group_by(["week_start", "destination_area_id"])
    .agg(pl.col("estimated_daily_trips").sum().alias("estimated_daily_inbound_trips"))
    .rename({"destination_area_id": "area_id"})
)

# Mobility is weekly, while health and weather data are daily. Create a
# week_start matching the generator's 7-day windows, which begin on the first
# date in the dataset (not necessarily Monday).
base_date = clinic.get_column("date").min()
unique_dates = clinic.get_column("date").unique().sort().to_list()
week_map = pl.DataFrame({
    "date": unique_dates,
    "week_start": [
        base_date + timedelta(days=((day - base_date).days // 7) * 7)
        for day in unique_dates
    ],
})


# ---------------------------------------------------------------------------
# 5. Build the daily area-level feature table
# ---------------------------------------------------------------------------

ensure_same_daily_keys(clinic, pharmacy, "clinic", "pharmacy")
# Keep one copy of provenance columns in the daily table. The clinic file's
# data_origin/is_simulated fields are retained as the row-level source labels.
pharmacy_for_join = pharmacy.drop(["data_origin", "is_simulated"])
weather_for_join = weather.drop(["data_origin", "is_simulated"])
areas_for_join = areas.select([
    "area_id", "area_name", "latitude", "longitude",
    "population_estimate", "h3_resolution", "h3_cell", "area_type",
])

daily = (
    clinic
    .join(pharmacy_for_join, on=DAILY_KEYS, how="inner")
    .join(weather_for_join, on=DAILY_KEYS, how="inner")
    .join(areas_for_join, on="area_id", how="left")
    .join(week_map, on="date", how="left")
    .join(outbound, on=["week_start", "area_id"], how="left")
    .join(inbound, on=["week_start", "area_id"], how="left")
)

# Areas without a recorded mobility edge in a week receive zero movement for
# that direction. This means no simulated edge was recorded; it is not a real
# measurement of zero human movement.
daily = daily.with_columns([
    pl.col("estimated_daily_outbound_trips").fill_null(0),
    pl.col("estimated_daily_inbound_trips").fill_null(0),
])

# Derived features useful for later anomaly detection.
daily = daily.with_columns([
    (
        pl.col("fever_medicine_units")
        + pl.col("ors_units")
        + pl.col("cough_cold_medicine_units")
        + pl.col("mosquito_repellent_units")
    ).alias("total_medicine_units"),
    (
        pl.col("fever_cases")
        + pl.col("respiratory_cases")
        + pl.col("diarrhoea_cases")
    ).alias("total_symptom_reports"),
    (
        pl.col("dengue_suspected") + pl.col("malaria_suspected")
    ).alias("vector_borne_suspected"),
    (
        pl.col("estimated_daily_inbound_trips") - pl.col("estimated_daily_outbound_trips")
    ).alias("mobility_net_trips"),
]).sort(["date", "area_id"])

expected_rows = clinic.height
if daily.height != expected_rows:
    raise ValueError(
        f"Unexpected row count after joining: expected {expected_rows}, got {daily.height}. "
        "Check for missing metadata or mismatched source keys."
    )

# Keep simulated flags visible in the final output.
# The same area/date may include multiple source-specific flags, so preserve
# the clinic flag as the main row-level indicator and keep data_origin columns
# only once by dropping duplicated source marker columns.
columns_to_drop = [
    column for column in [
        "data_origin_right", "is_simulated_right", "data_origin_right_1",
        "is_simulated_right_1", "data_origin_right_2", "is_simulated_right_2",
    ] if column in daily.columns
]
if columns_to_drop:
    daily = daily.drop(columns_to_drop)

# Preserve source provenance. Mixed source rows are explicitly represented.
origin_values = []
for frame in (areas, clinic, pharmacy, weather, mobility, outbreaks):
    if "data_origin" in frame.columns:
        origin_values.extend(str(value).upper() for value in frame.get_column("data_origin").drop_nulls().unique().to_list())
provenance = {"SIMULATED", "OBSERVED", "MIXED", "UNKNOWN"}
origin_values = [value if value in provenance else "UNKNOWN" for value in origin_values]
dataset_label = origin_values[0] if origin_values and len(set(origin_values)) == 1 else ("MIXED" if origin_values else "UNKNOWN")
daily = daily.with_columns(pl.lit(dataset_label).alias("dataset_label"))


# ---------------------------------------------------------------------------
# 6. Optionally fill H3 cell IDs if the h3 package is installed
# ---------------------------------------------------------------------------

existing_h3_cells = (
    areas.get_column("h3_cell").cast(pl.String).fill_null("").to_list()
)
if not any(str(cell).strip() for cell in existing_h3_cells):
    try:
        import h3  # type: ignore

        cells: list[str] = []
        for row in areas.select(["latitude", "longitude", "h3_resolution"]).to_dicts():
            lat = float(row["latitude"])
            lon = float(row["longitude"])
            resolution = int(row["h3_resolution"])
            if hasattr(h3, "latlng_to_cell"):
                cells.append(h3.latlng_to_cell(lat, lon, resolution))
            elif hasattr(h3, "geo_to_h3"):
                cells.append(h3.geo_to_h3(lat, lon, resolution))
            else:
                cells.append("")
        areas = areas.with_columns(pl.Series("h3_cell", cells))
        daily = daily.drop("h3_cell").join(
            areas.select(["area_id", "h3_cell"]), on="area_id", how="left"
        )
        print("H3 cell IDs generated using the installed h3 package.")
    except ImportError:
        print("NOTE: H3 cell IDs are blank. Optional install: python -m pip install h3")


# ---------------------------------------------------------------------------
# 7. Save clean datasets for downstream models
# ---------------------------------------------------------------------------

# Save the aggregated daily feature table. Outbreak reports remain separate to
# avoid accidentally feeding a later official report into an early-warning
# model as an input feature (target leakage).
outputs = {
    "daily_area_features.csv": daily,
    "area_metadata_clean.csv": areas,
    "mobility_edges_clean.csv": mobility,
    "outbreak_reports_clean.csv": outbreaks,
}

for filename, frame in outputs.items():
    output_path = OUTPUT_DIR / filename
    frame.write_csv(output_path)
    print(f"Saved {filename}: {frame.height:,} rows, {len(frame.columns)} columns")


# ---------------------------------------------------------------------------
# 8. Final validation summary
# ---------------------------------------------------------------------------

print("\nDATA PREPARATION COMPLETED")
print(f"Daily feature rows: {daily.height:,}")
print(f"Areas: {areas.height}")
print(f"Date range: {daily.get_column('date').min()} to {daily.get_column('date').max()}")
print(f"Mobility edges: {mobility.height:,}")
print(f"Synthetic outbreak events: {outbreaks.height}")
print(f"Output folder: {OUTPUT_DIR}")
print(f"Dataset provenance: {dataset_label}. Scores are heuristic prioritisation indicators, not clinical predictions.")
