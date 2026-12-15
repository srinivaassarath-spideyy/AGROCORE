# AGROCORE unified intelligence API (2.1)

This additive module uses the original `backend/v2.py` application factory and retains its telemetry, history, event and health routes. No hardware actuation is added. The old root endpoint still identifies the underlying monitoring API as 2.0.0; `/api/intelligence/status` identifies the integrated layer as 2.1.0.

## Prerequisites and testing

Generate artifacts locally using the existing modules:

```sh
.venv/bin/python -m ml.moisture_forecast
.venv/bin/python -m ml.sensor_anomaly
.venv/bin/python -m simulation.irrigation_benchmark
.venv/bin/python -m unittest discover -s tests -p test_intelligence.py -v
```

Tests use temporary databases and the locally generated synthetic artifacts. They do not operate hardware. All prior dependencies are sufficient. Rebuild models with the same scikit-learn version used by the running API. Joblib files are pickle-based: only load files that you generated yourself or otherwise fully trust. Loading is disabled by default. The reports and simulation trace are loaded at application creation; restart after regenerating them.

## Local dashboard development

```sh
AGROCORE_LOAD_LOCAL_MODELS=1 AGROCORE_DB_PATH="$PWD/backend/data/agrocore_intelligence_demo.sqlite3" .venv/bin/python -m uvicorn backend.intelligence:create_intelligence_app --factory --host 127.0.0.1 --port 8000
```

Use a separate demo database. Keep ingestion unconfigured for the demo; if an ingestion token is already configured in your shell it will be inherited, so unset it or prefix the command with `AGROCORE_INGEST_TOKEN=''`. Never expose this development server to the public internet. The existing authenticated ingestion protects only writes, not read access. A trusted network, TLS and additional device and operator authentication are required for eventual network deployment. No firmware protocol changes are included here.

## New GET routes

- `/api/intelligence/status`: model load status, report availability and calibration state.
- `/api/intelligence/live`: latest received telemetry, receipt freshness, estimated water use and conditional model predictions; up to 5,000 latest records from the V2 database. Unknown or stale data does not become a prediction.
- `/api/intelligence/demo`: independent illustrative dry-down and anomaly model inputs plus the existing synthetic water example. Never writes demo readings to the telemetry database.
- `/api/intelligence/benchmarks`: locally generated forecasting/anomaly metrics and simulation summary recomputed from the trace.
- `/api/simulation/scenarios`: available scenario names and controller identifiers.
- `/api/simulation/trace?scenario=balanced_dry&controller=v2_policy`: recorded synthetic time series. The dashboard can play it back client-side. It is not a live simulation or a physical control API.

## Limitations

- Single-device V2 database; no sensor acquisition timestamps, device/session identifiers or verified hardware freshness. Receipt timing is a proxy only. The live analysis uses a bounded recent record window, not complete cumulative farm history. Database retention is not implemented.
- Forecast: seven samples approximately five minutes apart (within 5 seconds of target), no observed rain/pump activity in selected history, and reject adjacent receipt gaps >=15 seconds. Assumes dry future. Hidden switches and sensor calibration errors remain possible.
- Anomaly: twelve samples approximately five seconds apart (within 2 seconds of target), reject gaps >=8 seconds. Suspect is advisory, and not flagged is not proof of healthy sensors.
- The live API has no default flow or capacity calibration; liters remain unavailable unless configured through the application factory. Demo liters use explicitly illustrative assumptions. Runtime durations are estimates of reported states, not measured flow.
- All ML and simulation benchmark evidence is synthetic and not field validated. The ML models do not operate the pump. Shadow firmware has been compiled but not validated on physical hardware.
