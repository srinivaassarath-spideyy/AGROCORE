# AGROCORE V2 - Water resource intelligence

This standard-library-only module consumes the existing V2 telemetry history schema (`timestamp`, `pump`, `tank_level`). It does not read hardware, write to the database, change the firmware or issue pump commands. Pass ordered records from a single device/session. It works with a saved `/api/history` response, or a list of telemetry records.

## Estimation and uncertainty

- Adjacent samples less than 15 seconds apart with matching reported pump states contribute estimated on/off durations. Hidden switching is possible even between matching observations.
- State-changing intervals have uncertain transition timing. Intervals of 15 seconds or more are excluded as gaps. Coverage is the share of the sample span classified as on/off, not the confidence in measured water usage.
- Water-use estimate = nominal calibrated flow (L/min) x estimated on-time (s) / 60. This covers classified intervals only, not the complete observation period. Without calibration, or without a classified interval, volume is unavailable (`null`).
- Reservoir estimates require the capacity in liters and a validated linear level-to-volume mapping. Last valid tank reading must be the latest sample; a -1 sentinel means unavailable. Net change is not consumption, especially when refilling or leaking.
- Conditional continuous-pumping time to the reserve = estimated liters above reserve / nominal flow. It is based on the last sample, assumes no inflow, and is not a live prediction or an allowable pump runtime. Firmware safety limits always take precedence.
- The backend timestamps receipt, not necessarily acquisition; this module does not certify freshness or physical relay state. The original system has no flow meter, so no measured liters or water savings can be claimed.

## Run

```
.venv/bin/python -m unittest discover -s tests -p test_water_resources.py -v
.venv/bin/python -m analytics.water_resources
```

The demo uses illustrative 3 L/min flow and 10 L capacity, not hardware measurements. It reports 10 estimated on-seconds, 10 estimated off-seconds, 10 seconds of unknown transitions, 35 seconds of gaps, 30.77% classified coverage, and 0.5 estimated liters in classified intervals.

For a saved history export (replace the filename and only supply calibration if measured):

```
.venv/bin/python -m analytics.water_resources --history-json history.json
```

Optional flags `--flow-lpm` and `--capacity-liters` enable calibrated estimates. The Python interface is `analyze_water(records, WaterConfig(...))`. No additional dependencies required. Backend integration, calibration, session/source tagging, and physical validation remain future work.
