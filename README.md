# AGROCORE

**Predictive agricultural intelligence and guarded irrigation research platform**

AGROCORE combines an ESP32-based two-zone agricultural monitoring prototype, a tested C++ irrigation policy, persistent telemetry storage, machine learning experiments and an interactive agricultural simulator. The V2.1 Command Center brings these components together as a local, read-only research workspace.

The project originated as a college agricultural automation prototype. This release extends the original threshold-based controller with measurable software experiments, explicit safety constraints and reproducible engineering tests.

> **Research status:** Synthetic model and controller benchmarks; no field validation of V2, measured water savings, or certification of pump safety. The dashboard and intelligence API do not actuate hardware.


## Dashboard Preview

### Digital Twin
![AGROCORE Digital Twin](docs/screenshots/digital-twin.png)

### Intelligence Lab
![AGROCORE Intelligence Lab](docs/screenshots/intelligence-lab.png)

### Engineering Benchmarks
![AGROCORE Engineering Benchmarks](docs/screenshots/engineering-benchmarks.png)


## Highlights

- **Guarded irrigation:** shared-pump wet-zone protection, moisture hysteresis, invalid/stale sample rejection, runtime cutoff, latched timeout and cooldown.
- **Offline ESP32 shadow mode:** evaluates policy requests while keeping relay actuation disabled; compiled for ESP32, not physically validated.
- **Persistent monitoring:** FastAPI and SQLite, range-validated telemetry, token-protected ingestion, bounded history queries and receipt-time freshness.
- **Predictive intelligence:** Random Forest 30-minute dry-down forecasting and Isolation Forest sensor anomaly experiments.
- **Water resources:** conditional pump-runtime and volume estimates, explicit uncertainty from missing telemetry and uncalibrated live measurements.
- **Digital twin:** 11 paired scenarios, 6,600 recorded one-second samples, comparison of original threshold decisions against the actual V2 C++ policy.
- **Command Center:** React/Vite workspace for simulation playback, intelligence, live monitoring and benchmark analysis.

## Experimental results

### Moisture forecasting

120 independent synthetic episodes; 4,200 training, 900 validation and 900 held-out test samples. The prediction target is the normalized moisture index after 30 minutes, conditional on no rain or irrigation. Episodes, rather than individual overlapping windows, are split. Model selection uses validation MAE.

| Predictor | Test MAE (index points) | RMSE | Bias |
|---|---:|---:|---:|
| Persistence | 2.2360 | 2.4421 | +2.2329 |
| Linear trend | 0.9573 | 1.1885 | -0.0385 |
| Random Forest | **0.7354** | **0.9288** | -0.0624 |

Random Forest reduced MAE by approximately 67.1% relative to persistence and 23.2% relative to the linear trend baseline, within this synthetic experiment.

### Sensor anomaly detection

180 synthetic episodes, with 999 held-out test windows. Isolation Forest learns from fault-free training episodes; thresholds for both approaches are selected on validation F1.

| Detector | Precision | Recall | F1 | False-positive rate |
|---|---:|---:|---:|---:|
| Sudden-step rule | 90.08% | 39.07% | 0.5450 | 1.67% |
| Isolation Forest | 65.66% | **69.89%** | **0.6771** | 14.17% |

Higher recall comes at the cost of more false alarms. Stuck-sensor recall remains limited (42.4%). Neither model output nor a lack of an anomaly flag establishes sensor health.

### Shared-pump controller benchmark

11 paired, 300-second synthetic stress scenarios. V1 reproduces the original decision comparisons, not the full hardware/network execution. V2 directly executes the tested C++ policy. The illustrative plant assumes a 10 L reservoir and nominal flow of 3 L/min; these are not calibrated farm parameters.

| Metric | V1 threshold rule | V2 guarded policy |
|---|---:|---:|
| Pump request duration | 716 s | 58 s |
| Unsafe request duration (modeled conditions) | 433 s | 0 s |
| Wet-zone request duration | 508 s | 0 s |
| Pump starts | 54 | 14 |
| Longest continuous request | 300 s | 10 s |
| Modeled water delivered | 29.8 L | 2.9 L |
| Dry-zone exposure (zone-seconds) | 1,462 | 3,664 |
| Timeout-latched duration | 0 s | 870 s |

The guarded policy prevented the benchmark's modeled unsafe requests, but increased dry-zone exposure. Reduced modeled water delivery is not proof of improved efficiency or crop outcomes. The stress scenarios are not a statistical representation of farms. No ML model operates either controller.

## Architecture

```mermaid
flowchart TD
    S[Soil, rain, DHT and tank sensors] --> F[ESP32 offline shadow sketch]
    P[C++ guarded irrigation policy] --> F
    F --> L[Serial policy requests; relay disabled]
    P --> T[Paired synthetic digital twin]
    T --> R[Recorded traces and reports]
    D[Synthetic drying episodes] --> M[Random Forest]
    E[Synthetic fault episodes] --> A[Isolation Forest]
    I[Compatible telemetry client] --> V[Token-protected ingestion]
    V --> DB[(SQLite)]
    DB --> W[Freshness and water analytics]
    R --> API[Unified FastAPI 2.1]
    M --> API
    A --> API
    W --> API
    API --> UI[React Command Center]
```

The offline shadow sketch has no network transport. Authenticated device integration is future work; the legacy firmware is retained for reference. No API-to-pump command path exists.

## Repository structure

```text
backend/                 Legacy and V2 monitoring, unified intelligence API
firmware/agrocore/       Sanitized original sketch and guarded policy header
firmware/agrocore_shadow/ Offline shadow-mode firmware
ml/                      Forecasting and anomaly experiments
analytics/               Water resource estimates
simulation/              C++ digital twin and Python benchmark runner
dashboard-v2/            V2 Command Center
src/                     Legacy React dashboard
tests/                   Python regression and C++ decision tests
vite.v2.config.js        V2 loopback development/preview configuration
```

## Run locally (no hardware required)

Reference verification environment: macOS Apple Silicon, Python 3.14, C++11-capable compiler and Node.js/npm compatible with the locked Vite 8 dependency tree. Other platforms have not yet been verified. On macOS, install the Command Line Tools if `c++` is missing.

From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
npm ci
```

Generate the locally trained models and synthetic benchmark files before launching the unified API:

```bash
.venv/bin/python -m ml.moisture_forecast
.venv/bin/python -m ml.sensor_anomaly
.venv/bin/python -m simulation.irrigation_benchmark
```

Only load locally generated, trusted joblib artifacts. They are pickle-based and must not be loaded from untrusted sources. Regenerate artifacts using the same scikit-learn version as the serving environment. The API loads results at startup; restart it after regenerating them.

**Terminal 1 — unified backend (read-only demo):**

```bash
AGROCORE_LOAD_LOCAL_MODELS=1 \
AGROCORE_INGEST_TOKEN='' \
AGROCORE_DB_PATH="$PWD/backend/data/agrocore_intelligence_demo.sqlite3" \
.venv/bin/python -m uvicorn backend.intelligence:create_intelligence_app --factory --host 127.0.0.1 --port 8000
```

API documentation: <http://127.0.0.1:8000/docs>.

**Terminal 2 — V2 frontend:**

```bash
npm run dev -- --config vite.v2.config.js
```

Open <http://127.0.0.1:5174>. For a production bundle and local preview:

```bash
npm run build -- --config vite.v2.config.js
npm run preview -- --config vite.v2.config.js
```

Preview URL: <http://127.0.0.1:4174>. Both frontend modes proxy `/api` to the local backend. The demo intentionally has no physical telemetry; an empty Live Monitor is expected.

## Dashboard workspaces

| Workspace | Capability |
|---|---|
| Digital Twin | Paired scenario playback, speed and timeline controls, moisture and reservoir trajectories |
| Intelligence Lab | Synthetic forecasting/anomaly demonstrations and resource estimates |
| Live Monitor | Received telemetry, freshness and persistent observed pump events |
| Benchmarks | Model evaluation and controller trade-offs |

## API

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Base monitoring API status |
| POST | `/api/telemetry` | Token-protected telemetry ingestion (disabled without configuration) |
| GET | `/api/telemetry` | Latest received reading |
| GET | `/api/history` | Bounded telemetry history |
| GET | `/api/events` | Observed pump state transitions |
| GET | `/api/health` | Receipt-time freshness |
| GET | `/api/intelligence/status` | Model/report availability |
| GET | `/api/intelligence/live` | Conditional analysis of recent received samples |
| GET | `/api/intelligence/demo` | Isolated synthetic examples |
| GET | `/api/intelligence/benchmarks` | Experimental evaluation reports |
| GET | `/api/simulation/scenarios` | Available paired scenarios |
| GET | `/api/simulation/trace` | Recorded controller trace |

The demo API is intentionally loopback-only. An ingestion token protects writes when configured; reads do not have operator authentication. Do not expose this server publicly or use it as an authenticated production IoT service. Private network configuration belongs in ignored local files, not the repository.

## Verification

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
c++ -std=c++11 -Wall -Wextra -Werror tests/test_irrigation_policy.cpp -o /tmp/agrocore-policy-test
/tmp/agrocore-policy-test
npm run build -- --config vite.v2.config.js
npm audit
npm audit --omit=dev
```

Reported local verification: 86 Python tests and 23 C++ decision checks passed (109 automated checks total); ESP32 shadow sketch compilation and eight manual dashboard acceptance checks passed. After dependency remediation, a clean npm installation and V2 production build succeeded, with zero vulnerabilities reported by npm audit at the time of testing. These are software results, not a comprehensive security assessment or hardware safety validation.

For firmware review, open `firmware/agrocore_shadow/agrocore_shadow.ino` with Arduino IDE, install the ESP32 board support and required DHT library, and verify compilation only. Do not connect or energize a relay or pump for this check. The legacy sketch requires a local private configuration header; do not deploy it as the V2 controller.

## Research limitations and next steps

- Calibrate moisture indices, reservoir geometry and flow; collect independent field measurements. Rain index is surface wetness, not rainfall depth.
- Evaluate forecasts under real drying conditions and anomaly detection against independently verified sensor faults. Current evidence is synthetic; overlapping windows are correlated.
- Address unequal water distribution and the conservative shared-pump policy's increased dry-zone exposure. Explore independently actuated zones and safe hardware-level protection.
- Validate device acquisition timestamps, firmware scheduling and physical failsafes with disconnected-load bench tests before any controlled physical operation.
- Add compatible authenticated telemetry transport, TLS, device identity, read authorization, request limits and database retention before network deployment.
- Distinguish estimates of reported pump runtime from measured flow. Water consumption requires calibration and remains advisory.

## Technical notes

- [Guarded irrigation policy](tests/IRRIGATION_POLICY.md)
- [Persistent backend](tests/BACKEND_V2.md)
- [Forecasting experiment](ml/FORECAST.md)
- [Anomaly experiment](ml/ANOMALY.md)
- [Water resources](analytics/WATER_RESOURCES.md)
- [Digital twin](simulation/DIGITAL_TWIN.md)
- [Unified intelligence API](tests/INTELLIGENCE_API.md)
- [Command Center V2](dashboard-v2/README.md)

## Credits and usage

AGROCORE originated as a team college project. Confirm contributor credit and permission to publish team code, assets and data before public release. No open-source license is granted by this README; licensing should be decided by the relevant rights holders.
