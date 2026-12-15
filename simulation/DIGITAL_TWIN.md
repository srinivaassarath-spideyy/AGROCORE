# AGROCORE shared-pump bench digital twin

A deterministic, synthetic, software-only stress test. No ESP32, relay, pump,
network, sensor, or ML model is accessed. The plant is illustrative, not a
validated agricultural or hydraulic model. The comparison is not evidence of
field water savings, crop outcomes, or electrical safety.

## Reproduce

From project root, with the previously installed irrigation_policy.h and C++11
compiler:

```sh
.venv/bin/python -m unittest discover -s tests -p test_irrigation_benchmark.py -v
.venv/bin/python -m simulation.irrigation_benchmark
```

No additional Python packages. The module compiles a temporary executable using
`c++`; the executable is deleted when the simulation finishes. Outputs:

- `simulation/results/controller_benchmark.json`: assumptions, aggregate and per-run metrics.
- `simulation/results/controller_comparison.csv`: one record per controller/scenario.
- `simulation/results/irrigation_trace.csv`: full 6,600-row trace; true synthetic
  states, reported readings, request/reason and next states are separate columns.

Running the benchmark replaces these generated result files only.

## Controllers and plant

V1 reproduces the original firmware's decision comparisons: invalid tank,
tank < 20%, rain > 20%, then either soil index < 30%. The remaining branches
all request OFF. It ignores stale samples and invalid soil flags, unlike V2.
The simulation does not reproduce V1 network blocking, actual GPIO timing or
sensor electronics. V1 reason strings are normalized for reporting.
V2 directly calls IrrigationPolicy::update from the existing C++ header using
its default limits (dry 30, wet 50, rain 20, tank reserve 20%, maximum request
10 seconds, cooldown 30 seconds, sample age 3 seconds). Runtime lockout is never
acknowledged in a run. This is intentional, to show the consequences of leaving
a fault uninvestigated; it is not a suggestion to bypass the lockout.

Each of 11 scenarios is run independently for both controllers for 300 seconds
with a 1-second discrete step. There is no randomized noise. Both begin with the
same state, environment and injected fault schedule, but trajectories differ as
requests change. The one shared pump delivers up to 0.05 L per second from an
assumed 10 L tank (3 L/min nominal). Both soil indices receive water whenever
water is delivered; coefficients differ by zone and scenario. The illustrative
plant decreases zone indices by 0.014 and 0.019 each second, increases them by
scenario gains scaled by delivered flow, and adds 0.24 and 0.27 per second in
rain. All indices are clipped to [0,100]. These coefficients are invented for
fast-response bench demonstrations, not fitted agronomic quantities. Tank
volume falls by actual simulated delivery, with no refill. Sensor failure can
replace the reported state or freeze it while the true modeled state evolves.

Scenarios: balanced dry, uneven zones, already-wet zone, rain arrival, low
reservoir, tank failure, stale sample, stuck-dry sensor, invalid soil sensor,
slow infiltration and healthy idle. See `irrigation_twin.cpp` for complete
parameters. The stress suite includes many fault cases by design and is not a
statistical sample of typical farm operation.

## Metrics and caveats

A row describes a decision at the start of a one-second interval. `pump_requested`
is a software request, not confirmed flow. Water is counted only when modeled
water is delivered. `unsafe_request_seconds` counts requested ON intervals
where the true modeled rain index is >=20, tank is <=20% capacity, a sensor is
invalid, or the sample is >=3 seconds old. `wet_zone_request_seconds` counts ON
intervals starting with either true index >=50. These are explicit benchmark
conditions, not universal definitions of agronomic or physical danger. Metrics
can overlap. `dry_zone_seconds` sums the number of zones below index 30 at the
start of each interval (both dry for 1 second counts as 2 zone-seconds).
`timeout_latched_seconds` counts intervals reporting the timeout latch.
`longest_request_seconds` is the longest uninterrupted ON sequence within one
run, not across runs. The final states are at t=300 seconds. Aggregate water is
summed across independent resets, not the usage of one physical tank.

Reference local results: V1/V2 respectively 433/0 unsafe request seconds,
508/0 wet-zone request seconds, 54/14 starts, 300/10 maximum request seconds,
29.8/2.9 modeled liters, and 1462/3664 dry-zone seconds. The latter shows a real
trade-off within the model: conservative protection can leave soil underserved.
The model is not intended to prove that the V2 policy is globally optimal. No
ML model participates in control. Future work requires calibration, field
measurements, better water distribution, sensor validation and independent
physical protection. Passing software tests does not certify hardware safety.
