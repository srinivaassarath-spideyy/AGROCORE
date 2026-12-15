"""AGROCORE V2 monitoring backend. No hardware control endpoints."""
import hmac
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, model_validator

Percent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
STALE_SECONDS = 15
DEFAULT_DB = Path(__file__).resolve().parent / 'data' / 'agrocore_v2.sqlite3'


class Telemetry(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    zone1_moisture: Percent
    zone2_moisture: Percent
    rain: Percent
    temperature: Annotated[float, Field(ge=-40, le=85, allow_inf_nan=False)]
    humidity: Percent
    tank_level: Annotated[float, Field(ge=-1, le=100, allow_inf_nan=False)]
    tank_distance: Annotated[float, Field(ge=-1, le=600, allow_inf_nan=False)]
    pump: bool

    @model_validator(mode='after')
    def tank_consistency(self):
        if self.tank_level == -1 and self.tank_distance == -1:
            return self
        if self.tank_level < 0 or self.tank_distance <= 0:
            raise ValueError('Tank must have valid level and distance, or both -1')
        return self


def observation_reason(data):
    # These are interpretations of received readings, not device decision codes.
    if data.tank_level == -1:
        return 'Tank sensor unavailable; pump state reported by device'
    if data.tank_level < 20:
        return 'Low reservoir; pump state reported by device'
    if data.rain > 20:
        return 'Rain sensor indicates wetness; pump state reported by device'
    return 'Pump state observed in telemetry; exact device reason not provided'


def create_app(db_path=None, ingest_token=None, clock=None):
    path = Path(db_path or os.environ.get('AGROCORE_DB_PATH', DEFAULT_DB))
    token = ingest_token if ingest_token is not None else os.environ.get('AGROCORE_INGEST_TOKEN', '')
    clock = clock or (lambda: datetime.now(timezone.utc))
    path.parent.mkdir(parents=True, exist_ok=True)

    def connect():
        conn = sqlite3.connect(path, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    with closing(connect()) as conn, conn:
        conn.execute('PRAGMA journal_mode=WAL')
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS telemetry (
            id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL,
            zone1_moisture REAL NOT NULL, zone2_moisture REAL NOT NULL,
            rain REAL NOT NULL, temperature REAL NOT NULL,
            humidity REAL NOT NULL, tank_level REAL NOT NULL,
            tank_distance REAL NOT NULL, pump INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pump_events (
            id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL,
            type TEXT NOT NULL, pump INTEGER NOT NULL, reason TEXT NOT NULL,
            zone1_moisture REAL NOT NULL, zone2_moisture REAL NOT NULL,
            tank_level REAL NOT NULL
        );
        ''')

    app = FastAPI(title='AGROCORE V2 Monitoring API', version='2.0.0')
    app.add_middleware(CORSMiddleware,
        allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173',
                       'http://localhost:4173', 'http://127.0.0.1:4173'],
        allow_credentials=False, allow_methods=['GET'], allow_headers=[])

    def as_dict(row):
        record = dict(row)
        record['pump'] = bool(record['pump'])
        return record

    def latest():
        with closing(connect()) as conn:
            row = conn.execute('SELECT * FROM telemetry ORDER BY id DESC LIMIT 1').fetchone()
        return as_dict(row) if row else None

    @app.get('/')
    def root():
        return {'system': 'AGROCORE', 'status': 'ONLINE', 'version': '2.0.0'}

    @app.post('/api/telemetry')
    def ingest(data: Telemetry, x_agrocore_token: Annotated[str | None, Header()] = None):
        if not token:
            raise HTTPException(503, 'Telemetry ingestion not configured')
        if not hmac.compare_digest((x_agrocore_token or '').encode(), token.encode()):
            raise HTTPException(401, 'Invalid device credential')
        values = data.model_dump()
        with closing(connect()) as conn, conn:
            # Serialize state-transition detection and insertion in one transaction.
            conn.execute('BEGIN IMMEDIATE')
            stamp = clock().astimezone(timezone.utc).isoformat()
            previous = conn.execute('SELECT pump FROM telemetry ORDER BY id DESC LIMIT 1').fetchone()
            conn.execute('''INSERT INTO telemetry(timestamp,zone1_moisture,zone2_moisture,rain,
                         temperature,humidity,tank_level,tank_distance,pump)
                         VALUES (:timestamp,:zone1_moisture,:zone2_moisture,:rain,
                         :temperature,:humidity,:tank_level,:tank_distance,:pump)''',
                         {**values, 'timestamp': stamp})
            if previous is None or bool(previous['pump']) != data.pump:
                kind = ('IRRIGATION ACTIVE' if data.pump else 'SYSTEM INITIALIZED') if previous is None else ('IRRIGATION STARTED' if data.pump else 'IRRIGATION STOPPED')
                conn.execute('''INSERT INTO pump_events(timestamp,type,pump,reason,
                             zone1_moisture,zone2_moisture,tank_level) VALUES (?,?,?,?,?,?,?)''',
                             (stamp,kind,data.pump,observation_reason(data),data.zone1_moisture,data.zone2_moisture,data.tank_level))
        return {'status':'received','data':{**values,'timestamp':stamp}}

    @app.get('/api/telemetry')
    def get_telemetry():
        row = latest()
        if row is None:
            raise HTTPException(404, 'No telemetry received')
        return row

    @app.get('/api/history')
    def history(limit: Annotated[int, Query(ge=1, le=1000)] = 120):
        with closing(connect()) as conn:
            rows = conn.execute('SELECT * FROM telemetry ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
        records = [as_dict(r) for r in reversed(rows)]
        return {'count': len(records), 'data': records}

    @app.get('/api/events')
    def events(limit: Annotated[int, Query(ge=1, le=1000)] = 50):
        with closing(connect()) as conn:
            rows = conn.execute('SELECT * FROM pump_events ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
        records = [as_dict(r) for r in reversed(rows)]
        return {'count': len(records), 'events': records}

    @app.get('/api/health')
    def health():
        row = latest()
        age = None if row is None else (clock().astimezone(timezone.utc) - datetime.fromisoformat(row['timestamp'])).total_seconds()
        state = 'WAITING' if age is None else ('CLOCK_ERROR' if age < 0 else ('STALE' if age >= STALE_SECONDS else 'RECENT'))
        return {'api_status':'ONLINE','telemetry_status':state,
                'last_received_at':row['timestamp'] if row else None,
                'age_seconds':round(age,2) if age is not None else None,
                'stale_after_seconds':STALE_SECONDS,
                'ingestion_configured':bool(token),
                'note':'Receipt freshness only; does not verify sensor health or physical pump state.'}

    return app
