# AGROCORE V2 backend bench release

The original backend/main.py and the ESP32 firmware are unchanged. This new
module provides the legacy telemetry, history and event response shapes once
samples exist. The old dashboard still requires its own freshness update.

Run from the AGROCORE-COMMAND-CENTER root with Python 3.10+:

    python3 -m venv .venv
    .venv/bin/python -m pip install 'fastapi>=0.115,<1' 'pydantic>=2,<3' 'uvicorn>=0.30,<1' 'httpx>=0.27,<1'
    .venv/bin/python -m unittest discover -s tests -p test_backend_v2.py -v

Tests use temporary databases and invented bench readings. No pump, firmware,
real device, or user data is accessed. The test credential is not a real secret.

Optional local read-only server:

    .venv/bin/python -m uvicorn backend.v2:create_app --factory --host 127.0.0.1 --port 8001

Ingestion is disabled unless AGROCORE_INGEST_TOKEN is set in the server process.
A POST must then carry X-Agrocore-Token. Do not put a real token in Git or a shell
command saved in history. Keep the server loopback-only for now; this is not a
LAN deployment or a replacement for TLS, device identity, replay protection,
request-size limits, or authorization on the read endpoints. The older ESP32
sketch will need a compatible authenticated telemetry transport later.

The default database is backend/data/agrocore_v2.sqlite3. SQLite WAL sidecars
also contain local data and must be ignored in Git. There is no automatic
retention or backup policy yet. Read endpoints have bounded result counts, but
storage grows with incoming samples. Backups and retention are future work.

Freshness is calculated from backend receipt time, with a provisional 15-second
threshold (five times the original 3-second telemetry interval). It does not
prove sensor freshness, physical pump actuation, or device health. The single
stream cannot distinguish multiple ESP32s. Pump events report observed state
transitions, not actual actuation timestamps or verified decision causes.
Tank fault sentinel is -1 for both tank fields. Temperature limits are broad
input sanity bounds, not the sensor accuracy specification. Numeric range
validation cannot detect all sensor faults. Rain is a wetness index, not a
measured rainfall amount. No pump-control endpoint is provided.
