"""Ayuvora upload and analysis API.

Each analysis gets a private temporary directory. Uploaded CSVs are validated by
header and by the existing Polars preparation and standard-library risk scripts.
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from backend.csv_encoding import CSVEncodingError, decode_csv_bytes
except ImportError:
    from csv_encoding import CSVEncodingError, decode_csv_bytes

ROOT = Path(__file__).resolve().parents[1]
WORK_ROOT = Path(os.environ.get("AYUVORA_WORK_ROOT", tempfile.gettempdir())) / "ayuvora-analyses"
WORK_ROOT.mkdir(parents=True, exist_ok=True)
MAX_FILE_BYTES = int(os.environ.get("AYUVORA_MAX_FILE_BYTES", str(10 * 1024 * 1024)))

ROLE_COLUMNS = {
    "areas": {"area_id", "area_name", "latitude", "longitude", "population_estimate", "h3_resolution", "h3_cell", "area_type", "data_origin", "is_simulated"},
    "clinic": {"date", "area_id", "clinic_visits", "fever_cases", "respiratory_cases", "diarrhoea_cases", "dengue_suspected", "malaria_suspected", "data_origin", "is_simulated"},
    "pharmacy": {"date", "area_id", "fever_medicine_units", "ors_units", "cough_cold_medicine_units", "mosquito_repellent_units", "data_origin", "is_simulated"},
    "weather": {"date", "area_id", "temperature_c", "rainfall_mm", "humidity_percent", "data_origin", "is_simulated"},
    "mobility": {"week_start", "origin_area_id", "destination_area_id", "estimated_daily_trips", "distance_km", "data_origin", "is_simulated"},
    "outbreaks": {"outbreak_id", "report_date", "area_id", "area_name", "disease", "cases", "deaths", "start_date", "status", "data_origin", "is_simulated"},
}
ROLE_FILES = {"areas": "area_metadata.csv", "clinic": "clinic_reports.csv", "pharmacy": "pharmacy_sales.csv", "weather": "weather_data.csv", "mobility": "mobility_data.csv", "outbreaks": "outbreak_reports.csv"}
ANALYSES: dict[str, Path] = {}

app = FastAPI(title="Ayuvora analysis API", version="1.0")
ALLOWED_ORIGINS = [origin.strip() for origin in (os.environ.get("AYUVORA_ALLOWED_ORIGINS") or os.environ.get("CORS_ORIGINS") or "*").split(",") if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["*"])


def safe_name(name: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(name or "upload.csv").name)
    return value if value.lower().endswith(".csv") else f"{value}.csv"


def headers(path: Path) -> set[str]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return {item.strip() for item in (next(csv.reader(handle), [])) if item.strip()}


def identify(path: Path, requested: str | None = None) -> str:
    if requested and requested in ROLE_COLUMNS:
        return requested
    matches = [role for role, required in ROLE_COLUMNS.items() if required.issubset(headers(path))]
    if len(matches) != 1:
        raise ValueError(f"Could not uniquely identify {path.name}; matching roles: {matches or 'none'}. Required headers are available for Areas, Clinic, Pharmacy, Weather, Mobility and Outbreaks.")
    return matches[0]


def run_script(script: Path, env: dict[str, str]) -> None:
    started = time.perf_counter()
    print(f"[analysis] start {script.name}", flush=True)
    result = subprocess.run([sys.executable, str(script)], cwd=ROOT, env={**os.environ, **env}, capture_output=True, text=True, timeout=180)
    print(f"[analysis] done {script.name} in {time.perf_counter() - started:.1f}s rc={result.returncode}", flush=True)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()[-1:] or ["analysis script failed"]
        print(f"[analysis] {script.name}: {detail[0]}", flush=True)
        raise RuntimeError(detail[0])


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def number(value: Any) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def load_forecast(folder: Path) -> dict[str, Any]:
    risk_path = folder / "forecast_risk.json"
    clinic_path = folder / "clinic_forecast.json"
    error_path = folder / "forecast_error.txt"
    risk_data = None
    clinic_data = None
    error = None
    if error_path.exists():
        error = error_path.read_text(encoding="utf-8").strip()
    try:
        if risk_path.exists():
            risk_data = json.loads(risk_path.read_text(encoding="utf-8"))
    except Exception as exc:
        error = f"Risk forecast could not be read: {exc}"
    try:
        if clinic_path.exists():
            clinic_data = json.loads(clinic_path.read_text(encoding="utf-8"))
    except Exception as exc:
        error = (error + "; " if error else "") + f"Clinic forecast could not be read: {exc}"
    available = bool(risk_data and risk_data.get("available")) or bool(clinic_data and clinic_data.get("available"))
    return {
        "available": available,
        "status": "available" if available else (risk_data or {}).get("status", "unavailable") if risk_data else "unavailable",
        "risk": risk_data,
        "clinic_demand": clinic_data,
        "error": error,
    }


def result_payload(folder: Path, analysis_id: str) -> dict[str, Any]:
    areas = read_rows(folder / "area_metadata_clean.csv")
    mobility = read_rows(folder / "mobility_edges_clean.csv")
    risk = read_rows(folder / "risk_scores_daily.csv")
    latest_date = max(row["date"] for row in risk)
    latest = [row for row in risk if row["date"] == latest_date]
    area_by_id = {row["area_id"]: row for row in areas}
    zones: dict[str, Any] = {}
    for row in latest:
        area = area_by_id.get(row["area_id"], {})
        level = row.get("risk_level", "INSUFFICIENT_BASELINE")
        score = number(row.get("overall_risk_score"))
        components = {key: number(row.get(key)) for key in ("clinic_score", "pharmacy_score", "mobility_score", "weather_score")}
        contributions = {key: None if value is None else round(value * weight, 2) for key, (value, weight) in zip(components, [(components["clinic_score"], .45), (components["pharmacy_score"], .30), (components["mobility_score"], .15), (components["weather_score"], .10)])}
        evidence = []
        for field, label, score_field in [("clinic_visits", "Clinic visits", "clinic_visits_score"), ("fever_cases", "Fever cases", "fever_cases_score"), ("vector_borne_suspected", "Vector-borne suspected", "vector_borne_suspected_score"), ("fever_medicine_units", "Fever medicine units", "fever_medicine_score"), ("ors_units", "ORS units", "ors_score"), ("mosquito_repellent_units", "Mosquito repellent units", "mosquito_repellent_score")]:
            current = number(row.get(field)); anomaly = number(row.get(score_field))
            if current is not None and anomaly is not None:
                evidence.append({"feature": field, "label": label, "current_value": current, "anomaly_score": anomaly, "reason": f"{label} contributed an anomaly score of {anomaly:.1f}/100 against the preceding rolling baseline."})
        zones[area.get("area_name", row["area_id"])] = {"id": row["area_id"], "name": area.get("area_name", row["area_id"]), "pos": [number(area.get("latitude")), number(area.get("longitude"))], "h3_cell": area.get("h3_cell"), "h3_resolution": number(area.get("h3_resolution")), "area_type": area.get("area_type"), "risk_level": level, "level": level, "score": score, "date": latest_date, "baseline_days": row.get("baseline_days_used"), "components": components, "contributions": contributions, "reasons": evidence, "explanation": row.get("risk_explanation", "")}
    names = {row["area_id"]: row.get("area_name", row["area_id"]) for row in areas}
    edges = [{"from": names.get(row["origin_area_id"], row["origin_area_id"]), "to": names.get(row["destination_area_id"], row["destination_area_id"]), "trips": number(row.get("estimated_daily_trips")) or 0} for row in mobility]

    forecast = load_forecast(folder)
    return {"analysis_id": analysis_id, "latest_date": latest_date, "zones": zones, "edges": edges, "forecast": forecast, "provenance": sorted({row.get("dataset_label", "UNKNOWN") for row in risk}), "method": ""}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/analysis")
def analyse(files: list[UploadFile] = File(...), roles: str | None = None) -> dict[str, Any]:
    request_started = time.perf_counter()
    print(f"[analysis] received {len(files)} files", flush=True)
    if len(files) > 6:
        raise HTTPException(400, "At most six CSV files are accepted.")
    folder = WORK_ROOT / uuid.uuid4().hex
    input_dir = folder / "input"; output_dir = folder / "processed"; input_dir.mkdir(parents=True)
    requested = json.loads(roles) if roles else {}
    seen: set[str] = set()
    try:
        for upload in files:
            if (upload.content_type and upload.content_type not in {"text/csv", "application/vnd.ms-excel", "application/octet-stream"}) or not (upload.filename or "").lower().endswith(".csv"):
                raise ValueError(f"{upload.filename or 'file'} must be a CSV.")
            content = upload.file.read(MAX_FILE_BYTES + 1)
            if len(content) > MAX_FILE_BYTES:
                raise ValueError(f"{upload.filename} exceeds the {MAX_FILE_BYTES} byte file limit.")
            filename = upload.filename or "upload.csv"
            try:
                decoded, _encoding = decode_csv_bytes(content, filename)
            except CSVEncodingError as exc:
                raise ValueError(str(exc)) from exc
            temp = folder / safe_name(filename)
            # Downstream Polars reads only this normalized UTF-8 representation.
            temp.write_bytes(decoded.encode("utf-8"))
            role = identify(temp, requested.get(upload.filename) if isinstance(requested, dict) else None)
            if role in seen: raise ValueError(f"Duplicate dataset role: {role}.")
            seen.add(role); temp.rename(input_dir / ROLE_FILES[role])
        missing = set(ROLE_FILES) - seen
        if missing: raise ValueError(f"Missing required datasets: {', '.join(sorted(missing))}.")
        run_script(ROOT / "scripts" / "prepare_data.py", {"AYUVORA_INPUT_DIR": str(input_dir), "AYUVORA_OUTPUT_DIR": str(output_dir)})
        run_script(ROOT / "scripts" / "calculate_risk_scores.py", {"AYUVORA_PROCESSED_DIR": str(output_dir)})
        try:
            run_script(ROOT / "scripts" / "forecast_risk.py", {"AYUVORA_PROCESSED_DIR": str(output_dir)})
        except Exception as exc:
            (output_dir / "forecast_error.txt").write_text(str(exc), encoding="utf-8")
        try:
            run_script(ROOT / "models" / "forecasting.py", {"AYUVORA_PROCESSED_DIR": str(output_dir)})
        except Exception as exc:
            existing = (output_dir / "forecast_error.txt").read_text(encoding="utf-8") if (output_dir / "forecast_error.txt").exists() else ""
            (output_dir / "forecast_error.txt").write_text((existing + "\n" + str(exc)).strip(), encoding="utf-8")
        analysis_id = folder.name; ANALYSES[analysis_id] = folder
        payload = result_payload(output_dir, analysis_id)
        print(f"[analysis] complete in {time.perf_counter() - request_started:.1f}s", flush=True)
        return payload
    except Exception as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/analysis/{analysis_id}")
def get_analysis(analysis_id: str) -> dict[str, Any]:
    folder = ANALYSES.get(analysis_id)
    if not folder or not folder.exists(): raise HTTPException(404, "Analysis not found.")
    return result_payload(folder / "processed", analysis_id)


class SandboxRequest(BaseModel):
    isolation_zones: list[str] = Field(default_factory=list)
    isolation_intensity: float = Field(0, ge=0, le=1)
    vaccination_zones: list[str] = Field(default_factory=list)
    vaccination_coverage: float = Field(0, ge=0, le=1)
    protection_factor: float = Field(.5, ge=0, le=1)
    activity_reduction: float = Field(0, ge=0, le=1)


@app.post("/api/analysis/{analysis_id}/sandbox")
def sandbox(analysis_id: str, request: SandboxRequest) -> dict[str, Any]:
    folder = ANALYSES.get(analysis_id)
    if not folder or not folder.exists(): raise HTTPException(404, "Analysis not found.")
    processed = folder / "processed"
    data = result_payload(processed, analysis_id)
    names = list(data["zones"].keys())
    name_set = set(names)
    selected_iso = set(request.isolation_zones)
    selected_vax = set(request.vaccination_zones)

    # latest observation date and its mobility week
    risk_rows = read_rows(processed / "risk_scores_daily.csv")
    latest_date = max(row["date"] for row in risk_rows)
    base_date = min(row["date"] for row in risk_rows)
    from datetime import date as _date, timedelta as _td
    base = _date.fromisoformat(base_date)
    latest = _date.fromisoformat(latest_date)
    week_start = (base + _td(days=((latest - base).days // 7) * 7)).isoformat()

    # origin clinic scores from matching daily risk record
    origin_clinic: dict[str, float | None] = {}
    for row in risk_rows:
        if row["date"] == latest_date:
            origin_clinic[row["area_id"]] = number(row.get("clinic_score"))
    mobility_rows = read_rows(processed / "mobility_edges_clean.csv")
    filtered_edges = [r for r in mobility_rows if r.get("week_start") == week_start]
    available_weeks = sorted({r.get("week_start", "") for r in mobility_rows if r.get("week_start")})

    # area names from areas file
    areas_rows = read_rows(processed / "area_metadata_clean.csv")
    area_name_by_id = {r["area_id"]: r.get("area_name", r["area_id"]) for r in areas_rows}

    baseline_exposure = {name: 0.0 for name in names}
    adjusted_exposure_raw = {name: 0.0 for name in names}
    baseline_trips_by_area = {name: 0.0 for name in names}
    adjusted_trips_by_area = {name: 0.0 for name in names}
    usable_links = 0
    unavailable_links = 0
    total_baseline_trips = 0.0
    total_adjusted_trips = 0.0
    edge_records = []
    unmatched_mobility_rows = 0

    for row in filtered_edges:
        origin_id = row["origin_area_id"]
        dest_id = row["destination_area_id"]
        origin_name = area_name_by_id.get(origin_id, origin_id)
        dest_name = area_name_by_id.get(dest_id, dest_id)
        if origin_name not in name_set or dest_name not in name_set:
            unmatched_mobility_rows += 1
            continue
        trips = number(row.get("estimated_daily_trips")) or 0.0
        isolation_mult = 1.0
        if origin_name in selected_iso or dest_name in selected_iso:
            isolation_mult *= (1.0 - request.isolation_intensity)
        adjusted_trips = trips * (1.0 - request.activity_reduction) * isolation_mult
        origin_score = origin_clinic.get(origin_id)
        if origin_score is None:
            unavailable_links += 1
            usable = False
        else:
            usable_links += 1
            usable = True
            baseline_exposure[dest_name] += trips * origin_score / 100.0
            adjusted_exposure_raw[dest_name] += adjusted_trips * origin_score / 100.0
            baseline_trips_by_area[dest_name] += trips
            adjusted_trips_by_area[dest_name] += adjusted_trips
            total_baseline_trips += trips
            total_adjusted_trips += adjusted_trips
        edge_records.append({
            "from": origin_name,
            "to": dest_name,
            "baseline_trips": round(trips, 2),
            "adjusted_trips": round(adjusted_trips, 2),
            "origin_clinic_score": None if origin_score is None else round(origin_score, 2),
            "usable": usable,
        })

    susceptibility = {}
    for name in names:
        if name in selected_vax:
            susceptibility[name] = 1.0 - (request.vaccination_coverage * request.protection_factor)
        else:
            susceptibility[name] = 1.0

    intervention_exposure = {}
    for name in names:
        intervention_exposure[name] = adjusted_exposure_raw[name] * susceptibility[name]

    changes = []
    for name in names:
        baseline = baseline_exposure[name]
        intervention = intervention_exposure[name]
        abs_change = intervention - baseline
        pct_change = (abs_change / baseline * 100.0) if baseline else None
        changes.append({
            "area_name": name,
            "baseline_exposure": round(baseline, 2),
            "intervention_exposure": round(intervention, 2),
            "absolute_change": round(abs_change, 2),
            "relative_change_percent": None if pct_change is None else round(pct_change, 1),
            "baseline_trips": round(baseline_trips_by_area[name], 2),
            "adjusted_trips": round(adjusted_trips_by_area[name], 2),
            "susceptibility_multiplier": round(susceptibility[name], 4),
        })

    total_baseline_exposure = sum(baseline_exposure.values())
    total_intervention_exposure = sum(intervention_exposure.values())
    total_abs_change = total_intervention_exposure - total_baseline_exposure
    total_pct_change = (total_abs_change / total_baseline_exposure * 100.0) if total_baseline_exposure else None
    if not mobility_rows:
        mobility_status = "unavailable"
        mobility_message = "No mobility records are available; exposure calculations are unavailable."
    elif not filtered_edges:
        mobility_status = "unavailable"
        mobility_message = f"No mobility links match the analysis week {week_start}; exposure calculations are unavailable. Available mobility weeks: {', '.join(available_weeks) or 'none'}."
    elif unmatched_mobility_rows == len(filtered_edges):
        mobility_status = "unavailable"
        mobility_message = f"No mobility links for {week_start} match the analysed zones; exposure calculations are unavailable."
    elif not usable_links:
        mobility_status = "unavailable"
        mobility_message = f"No links for {week_start} have usable origin clinic scores; exposure calculations are unavailable."
    elif unmatched_mobility_rows or unavailable_links:
        mobility_status = "partial"
        mobility_message = f"Exposure calculations cover only {usable_links} usable link{'s' if usable_links != 1 else ''} for {week_start}; {unmatched_mobility_rows} links did not match analysed zones and {unavailable_links} lacked origin clinic scores."
    else:
        mobility_status = "available"
        mobility_message = f"Exposure calculations cover all {usable_links} links for {week_start}."

    if mobility_status == "unavailable":
        for change in changes:
            change.update(baseline_exposure=None, intervention_exposure=None, absolute_change=None,
                          relative_change_percent=None, baseline_trips=None, adjusted_trips=None)

    reductions = sorted(
        [{"area_name": c["area_name"], "reduction": round(c["baseline_exposure"] - c["intervention_exposure"], 2), "reduction_percent": (round((c["baseline_exposure"] - c["intervention_exposure"]) / c["baseline_exposure"] * 100.0, 1) if c["baseline_exposure"] else None)} for c in changes if c["baseline_exposure"] is not None],
        key=lambda x: x["reduction"],
        reverse=True,
    )

    return {
        "analysis_id": analysis_id,
        "status": mobility_status,
        "observation_date": latest_date,
        "mobility_week_start": week_start,
        "baseline_unchanged": True,
        "assumptions": {
            "isolation_intensity": request.isolation_intensity,
            "vaccination_coverage": request.vaccination_coverage,
            "protection_factor": request.protection_factor,
            "activity_reduction": request.activity_reduction,
            "origin_clinic_score_source": "matching daily risk record clinic_score",
            "exposure_formula": "estimated_daily_trips * origin_clinic_score / 100",
            "label": "Illustrative network-exposure simulation; not infections prevented, vaccine effectiveness, or clinically validated intervention outcomes.",
        },
        "methodology": "Baseline exposure sums incoming mobility contributions using origin clinic scores from the selected observation week. Intervention exposure recomputes trips with activity reduction and isolation multipliers, then applies destination susceptibility multipliers from vaccination. Origin clinic scores come from the matching daily risk record; destination overall risk is not substituted.",
        "validation": {
            "usable_links": usable_links,
            "unavailable_links": unavailable_links,
            "total_links": usable_links + unavailable_links,
            "mobility_status": mobility_status,
            "mobility_message": mobility_message,
            "matched_mobility_rows": len(filtered_edges),
            "unmatched_mobility_rows": unmatched_mobility_rows,
        },
        "summary": {
            "baseline_total_exposure": round(total_baseline_exposure, 2) if usable_links else None,
            "intervention_total_exposure": round(total_intervention_exposure, 2) if usable_links else None,
            "absolute_change": round(total_abs_change, 2) if usable_links else None,
            "percentage_change": None if total_pct_change is None else round(total_pct_change, 1),
            "baseline_total_trips": round(total_baseline_trips, 2) if usable_links else None,
            "adjusted_total_trips": round(total_adjusted_trips, 2) if usable_links else None,
        },
        "baseline_exposure_by_area": {c["area_name"]: c["baseline_exposure"] for c in changes},
        "intervention_exposure_by_area": {c["area_name"]: c["intervention_exposure"] for c in changes},
        "changes": changes,
        "edge_records": edge_records,
        "largest_reductions": reductions[:5],
        "disclaimer": "Illustrative network-exposure indices. Not actual infections prevented, vaccine effectiveness estimates, or clinically validated intervention outcomes.",
    }


@app.delete("/api/analysis/{analysis_id}")
def delete_analysis(analysis_id: str) -> dict[str, bool]:
    folder = ANALYSES.pop(analysis_id, None)
    if not folder: raise HTTPException(404, "Analysis not found.")
    shutil.rmtree(folder, ignore_errors=True)
    return {"deleted": True}
