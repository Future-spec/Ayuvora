# Ayuvora

Ayuvora is a prototype for reviewing **aggregated area-level health signals**. Its integrated application accepts six CSV datasets, computes explainable risk scores, displays geographic zones, forecasts risk and clinic demand where history permits, and compares illustrative mobility-network exposure under user-selected interventions. Scores and forecasts support prioritisation; they are not outbreak probabilities or clinical predictions.

## Current application workflow

1. Upload six CSVs to the dashboard (or `POST /api/analysis`): area metadata, clinic reports, pharmacy sales, weather data, mobility data and outbreak reports. The API identifies roles from headers, validates the uploads, and keeps each analysis in a separate working directory. The outbreak reports are retained separately; they are not fed into the early-warning score.
2. `scripts/prepare_data.py` validates and normalises the six inputs and builds daily area features and clean mobility links.
3. `scripts/calculate_risk_scores.py` compares current clinic and pharmacy signals against preceding rolling robust baselines. It combines clinic (45%), pharmacy (30%), mobility (15%) and weather (10%) component scores into a 0–100 area/day risk score. If the required baseline or a component is unavailable, the zone is marked `INSUFFICIENT_BASELINE`, not high risk.
4. The React dashboard shows the latest scored zones as H3 hexagons (using supplied cells or coordinates), a matching risk legend, component contributions and evidence, and priorities sorted by observed scores. Mobility links are inputs to network exposure, not proof of disease spread.
5. On `main`, `scripts/forecast_risk.py` projects seven days of risk using a least-squares linear trend, with naive persistence selected when its backtest performs better. `models/forecasting.py` projects 14 days of **clinic visits** using a least-squares trend with a seven-day seasonal shape; short series use a seven-day moving-average fallback. The dashboard reports MAE/RMSE only when backtesting evaluated the selected model; otherwise it shows N/A. A missing forecast does not prevent viewing the analysis.
6. The Response Sandbox recomputes an illustrative network-exposure index from mobility trips and origin clinic scores, adjusting trips for isolation/activity and destination susceptibility for the chosen scenario. It leaves the observed risk scores unchanged. If the required links or clinic scores are unavailable, exposure is N/A; partial results explicitly cover only usable links. This is not an estimate of infections prevented or clinical intervention effectiveness.

The API returns the analysis ID, latest zones, mobility links and available forecasts. `POST /api/analysis/{analysis_id}/sandbox` returns simulation status, validation coverage and comparison results. See [VERSIONS.md](./VERSIONS.md) for the branch-specific forecasting implementations.

## Forecast versions

The `main` branch uses closed-form least-squares trend models for risk and seasonal clinic-demand forecasting. The `original-version` branch uses statsmodels Holt's linear trend for risk and Holt-Winters for clinic demand. The backtest field names `holt_mae`/`holt_rmse` are retained for API compatibility on `main`, but there they refer to its least-squares model. The selected-model identifier determines which metrics the UI displays.

## Experimental and legacy modules

`data_pipeline/generate_data.py`, `models/anomaly_detector.py`, `models/spread_graph.py` and `models/seir_simulator.py` are standalone/legacy experiments. They are **not** the detection, mapping or response engines used by the six-CSV dashboard. The standalone bed-strain path in `models/forecasting.py` is also not part of the uploaded-data workflow: uploaded data do not provide hospital capacity or validated admission/length-of-stay assumptions, so the integrated dashboard does not predict hospital bed shortages. Do not interpret the Sandbox as an SEIR simulation or as actual infections prevented.
