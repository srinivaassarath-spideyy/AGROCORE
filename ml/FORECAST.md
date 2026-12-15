# Experimental moisture forecasting

Run from the AGROCORE root after installing NumPy, scikit-learn and joblib:

    .venv/bin/python -m unittest discover -s tests -p test_moisture_forecast.py -v
    .venv/bin/python -m ml.moisture_forecast

The generator creates 120 independent synthetic five-hour dry-weather episodes,
each with two zones. Every 5 minutes it simulates temperature, humidity and
normalized moisture index with arbitrary drying dynamics and noise. The index is
not calibrated volumetric water content. Seven past readings supply nine
features. The target is the observed moisture index 30 minutes after the most
recent reading, conditional on no rain or irrigation. Future weather is not a
feature. All records from a single episode remain in one split (70/15/15%).
Overlapping windows within an episode are correlated, not independent trials.
Fixed random seeds make the experiment reproducible within a compatible software
environment. A fixed random forest predicts the change in moisture index.
Persistence and recent linear trend are baselines. Candidate selection uses
validation MAE, and held-out test metrics are reported separately. Bias is
prediction minus target. Do not claim field accuracy or water savings from this
experiment. Real-data validation should include separate sites, dates and soil
conditions, and independently verified rain/irrigation intervals; features must
be sampled at five-minute intervals with fresh valid readings. Integration into
the monitoring API is not included. Forecasts never actuate the pump.

The generated metrics JSON and locally trained joblib model are ignored under
ml/artifacts/. Never load a joblib model from an untrusted source. No real
telemetry, credentials, dependency modifications, or existing firmware changes
are included in this bundle.
