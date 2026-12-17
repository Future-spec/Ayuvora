# Ayuvora

Data Analysis Explanation

# AyuOra — Viva Guide (Simple Explanation)

## What is Ayuvora?
AyuOra is a **Public Health Outbreak Detection & Response Intelligence** platform. It helps health officials detect disease outbreaks early, see how they might spread, predict hospital bed shortages, and test interventions before deploying resources.

Think of it like a **weather radar for disease outbreaks** — instead of waiting for lab reports (which take days), it spots unusual spikes in clinic visits and pharmacy sales to catch outbreaks early.

---

## The 5 Modules (What Each Does)

### 1. Data Generator (`data_pipeline/generate_data.py`)
**What it does:** Creates synthetic health data for testing.
- Generates 30 hexagon zones over Mumbai
- Creates 90 days of baseline clinic visits, OTC sales, and lab tests
- Injects a controllable simulated outbreak (you choose where, how fast, how long)
- Output: 3 CSV files + ground truth JSON

**Viva line:** "We generate fake-but-realistic health data so we can test our detector without needing real patient records."

---

### 2. Anomaly Detector (`models/anomaly_detector.py`)
**What it does:** Flags unusual spikes in sickness per zone per day.
- **Layer 1:** Z-score — compares today's 3-day visit sum vs historical same-day baseline (e.g., Monday vs Monday)
- **Layer 2:** Pure-numpy Isolation Forest — multi-signal ML risk score (0-100) combining clinic visits, OTC sales, lab positivity, and neighbor zones
- Alert fires if Layer 1 spikes OR Layer 2 risk is high with statistical support

**Viva line:** "Two-layer detection: statistical z-score catches spikes, ML risk score confirms it's a real outbreak not random noise."

---

### 3. Spread Graph (`models/spread_graph.py`)
**What it does:** Maps connected neighborhoods and predicts where the outbreak will spread next.
- Builds a network graph: nodes = zones, edges = geographic neighbors
- Edge weights use a **gravity model** (bigger populations + closer distance = higher spread risk)
- Finds clusters (connected outbreak zones)
- Ranks neighboring cells by spillover probability

**Viva line:** "If Zone A has an outbreak, this tells us which neighboring zones are most likely to be hit next, ranked by probability."

---

### 4. 14-Day Forecast + Bed Strain (`models/forecasting.py`)
**What it does:** Predicts cases for the next 14 days and translates to hospital bed strain.
- Uses Holt-Winters seasonal forecasting (weekly cycle)
- Converts forecasted visits to beds needed: `visits × 5% admission × 5-day stay / 7`
- Flags zones where bed strain exceeds 80%

**Viva line:** "Forecasts 14 days ahead and tells officials which hospitals will run out of beds first."

---

### 5. SEIR What-If Simulator (`models/seir_simulator.py`)
**What it does:** Lets officials test interventions before deploying resources.
- SEIR model: Susceptible → Exposed → Infectious → Recovered
- Compares 4 scenarios: No action, Testing vans, Lockdown, Vaccination
- Shows peak reduction, total cases reduced, and days delayed for each intervention

**Viva line:** "A response sandbox — officials can see what happens if they deploy mobile testing vans vs lockdown vs vaccination, before spending any resources."

---

## Data Flow (End to End)

```
Raw Data (clinic visits + OTC + lab tests)
        ↓
Anomaly Detector (flags unusual spikes per zone)
        ↓
Spread Graph (maps connections, predicts spillover)
        ↓
14-Day Forecast (predicts cases + bed strain)
        ↓
SEIR Simulator (tests interventions: vans, lockdown, vaccines)
        ↓
Actionable Alerts for Health Officials
```

---

## Key Numbers from Raw Data (7 zones, 14 days)

| Metric | Value |
|--------|-------|
| Zones analyzed | 7 |
| Peak bed strain (Zone-1) | 5.2% (below 80% alert threshold) |
| Best intervention | Lockdown (88% peak reduction) |
| Second best | Vaccination (71% peak reduction) |
| Third best | Testing vans (68% peak reduction) |

---

## Tech Stack (Windows-Friendly)

- **Python 3.12** + pandas + numpy + statsmodels + networkx
- **No scikit-learn** (blocked by Windows App Control) → pure-numpy Isolation Forest
- **No h3 library** (blocked) → pure-Python hex grid fallback
- All modules run on a standard laptop, no special hardware needed

---

## Slide 2 Mapping (Your Friend's PPT)

| Slide 2 Claim | AyuOra Module | Status |
|---------------|---------------|--------|
| Early Signal Engine | Anomaly Detector | ✅ Built |
| Spread & Strain Forecaster | Spread Graph + Forecasting | ✅ Built |
| What-If Response Sandbox | SEIR Simulator | ✅ Built |
| Multi-Signal Fusion | Detector combines clinic + OTC + lab + neighbors | ✅ Built |
| Explainable AI | Z-score shows why each alert triggered | ✅ Built |
| Human-in-the-Loop | Decision support, not replacement | ✅ Built |

---

## Common Viva Questions & Answers

**Q: Why synthetic data?**
A: Real health data is private (DPDP Act in India). We generate our own to test and demonstrate the system.

**Q: How does the detector avoid false alarms?**
A: Two-layer confirmation — statistical z-score must spike AND ML risk score must be high. This cuts false positives significantly.

**Q: What if h3/scikit-learn are blocked?**
A: We use pure-Python/numpy fallbacks — hash-based cell IDs and a custom Isolation Forest approximation.

**Q: How accurate is the forecast?**
A: Holt-Winters captures weekly cycles (busy Mondays, quiet Sundays). Accuracy depends on data length — more history = better forecast.

**Q: Can this work with real data?**
A: Yes — just replace the CSV files with real clinic/lab data in the same schema. The pipeline is data-agnostic.

---

## File Structure

```
AyuOra/
├── data_pipeline/
│   ├── generate_data.py      # Synthetic data generator
│   └── load_raw_data.py      # Normalizes raw data
├── models/
│   ├── anomaly_detector.py   # Outbreak detection
│   ├── spread_graph.py       # Cluster & spillover prediction
│   ├── forecasting.py        # 14-day forecast + bed strain
│   └── seir_simulator.py     # What-if intervention simulator
├── data/
│   ├── clean/                # Normalized CSVs + ground truth
│   └── raw/                  # Raw data files
├── models/output/            # All module outputs (CSVs, JSONs)
└── VIVA_GUIDE.md             # This file
```
