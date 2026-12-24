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
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.csv_encoding import CSVEncodingError, decode_csv_bytes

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
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"])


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
    result = subprocess.run([sys.executable, str(script)], cwd=ROOT, env={**os.environ, **env}, capture_output=True, text=True, timeout=180)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()[-1:] or ["analysis script failed"]
        raise RuntimeError(detail[0])


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def number(value: Any) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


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
        zones[area.get("area_name", row["area_id"])] = {"id": row["area_id"], "pos": [number(area.get("latitude")), number(area.get("longitude"))], "level": level, "score": score, "date": latest_date, "baseline_days": row.get("baseline_days_used"), "components": components, "contributions": contributions, "reasons": evidence, "explanation": row.get("risk_explanation", "")}
    names = {row["area_id"]: row.get("area_name", row["area_id"]) for row in areas}
    edges = [{"from": names.get(row["origin_area_id"], row["origin_area_id"]), "to": names.get(row["destination_area_id"], row["destination_area_id"]), "trips": number(row.get("estimated_daily_trips")) or 0} for row in mobility]
    return {"analysis_id": analysis_id, "latest_date": latest_date, "zones": zones, "edges": edges, "forecast": {"available": False, "message": "Forecast output is not connected to uploaded analysis data."}, "provenance": sorted({row.get("dataset_label", "UNKNOWN") for row in risk}), "method": "Interpretable rolling robust-anomaly heuristic; not a disease probability or clinical prediction."}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/analysis")
async def analyse(files: list[UploadFile] = File(...), roles: str | None = None) -> dict[str, Any]:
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
            content = await upload.read(MAX_FILE_BYTES + 1)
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
        analysis_id = folder.name; ANALYSES[analysis_id] = folder
        return result_payload(output_dir, analysis_id)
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
    data = result_payload(folder / "processed", analysis_id)
    names = data["zones"]; selected = set(request.isolation_zones)
    inbound = {name: 0.0 for name in names}; adjusted = {name: 0.0 for name in names}
    for edge in data["edges"]:
        trips = edge["trips"]; multiplier = 1 - request.activity_reduction
        if edge["from"] in selected or edge["to"] in selected: multiplier *= 1 - request.isolation_intensity
        inbound[edge["to"]] += trips; adjusted[edge["to"]] += trips * multiplier
    changes = []
    for name, zone in names.items():
        susceptibility = 1 - (request.vaccination_coverage * request.protection_factor if name in set(request.vaccination_zones) else 0)
        baseline = inbound[name] * (zone["score"] or 0) / 100
        intervention = adjusted[name] * (zone["score"] or 0) / 100 * susceptibility
        changes.append({"area_name": name, "baseline_exposure": round(baseline, 2), "intervention_exposure": round(intervention, 2), "relative_change_percent": round((intervention - baseline) / baseline * 100, 1) if baseline else None})
    return {"analysis_id": analysis_id, "assumptions": {"protection_factor": request.protection_factor, "label": "Illustrative network-exposure simulation; not infections prevented or clinical effectiveness."}, "changes": changes, "baseline_unchanged": True}


@app.delete("/api/analysis/{analysis_id}")
def delete_analysis(analysis_id: str) -> dict[str, bool]:
    folder = ANALYSES.pop(analysis_id, None)
    if not folder: raise HTTPException(404, "Analysis not found.")
    shutil.rmtree(folder, ignore_errors=True)
    return {"deleted": True}
