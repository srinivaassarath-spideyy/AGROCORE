# AGROCORE synthetic soil sensor anomaly experiment

Run from the project root:

```sh
.venv/bin/python -m unittest discover -s tests -p test_sensor_anomaly.py -v
.venv/bin/python -m ml.sensor_anomaly
```

Requires numpy, scikit-learn and joblib (already used by moisture_forecast).

The Isolation Forest learns from entirely fault-free training episodes only.
Independent episode groups are split into training, validation and test sets.
Thresholds for both Isolation Forest and the sudden-step baseline are selected
using validation F1. Test results are reported without further tuning. The
synthetic data contains variable drying, watering, sensor noise, quantization,
and four injected fault types (spike, stuck, drift, excess noise). A positive
label means the observed window overlaps an injected fault or its first
recovery transition; it does not mean a real sensor is defective. Adjacent
windows overlap and are not independent observations. Metrics are window-level.

Input contract: 12 chronological samples at 5-second intervals (55 seconds
from first to last), each `[zone1_index, zone2_index, rain_index, pump_0_or_1]`.
The caller must validate timestamps and freshness, and must not feed missing
or invalid readings or mix hardware and synthetic data. No resampling or
live integration is implemented in this module. A normalized moisture index
is not calibrated volumetric water content.

Training saves `ml/artifacts/anomaly.joblib` and `anomaly_metrics.json`.
Only load your own locally generated joblib model; untrusted serialized
models can execute code. Do not commit joblib model files. The metrics JSON
may be included in documentation with synthetic-data labeling. Threshold is
an anomaly-score cutoff, not a probability. `NOT_FLAGGED` does not mean
safe; `SUSPECT` is an advisory alert, not a diagnosis or pump command.
Sensor disconnection, stale data and invalid readings need deterministic
checks regardless of model score. Stuck readings can resemble quiet normal
conditions; sudden real watering can resemble faults. Actual field data,
calibration and operational safety validation are still required. The model
must never bypass local firmware protections. No backend or firmware files
are modified by this module.
