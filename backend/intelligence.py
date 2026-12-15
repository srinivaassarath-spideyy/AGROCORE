"""Unified local monitoring API. No physical actuator endpoints.

Use uvicorn backend.intelligence:create_intelligence_app --factory on loopback.
Only load model artifacts generated locally by this project's training scripts.
"""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import csv
import json
import math
import os
import sqlite3

import joblib
from fastapi import HTTPException
from backend.v2 import create_app, DEFAULT_DB, STALE_SECONDS
from analytics.water_resources import WaterConfig, analyze_water
from ml import moisture_forecast as forecast, sensor_anomaly as anomaly
from simulation.irrigation_benchmark import STRING_FIELDS, INTEGER_FIELDS, benchmark

ROOT = Path(__file__).resolve().parents[1]


def unavailable(reason):
    return {'status': 'UNAVAILABLE', 'reason': reason}


def stamp(row):
    t = datetime.fromisoformat(row['timestamp'])
    if t.utcoffset() is None:
        raise ValueError('Timestamp lacks timezone')
    return t.timestamp()


def select_window(rows, count, step, tolerance, max_gap, dry=False):
    """Select near-grid samples without interpolation. Check all observed gaps.

    Receipt times are proxies; hidden device state changes cannot be excluded.
    Reject uncertain cadence rather than silently treating samples as uniform.
    """
    if len(rows) < count:
        raise ValueError('Insufficient observation history')
    times = [stamp(r) for r in rows]
    if any(b <= a for a,b in zip(times,times[1:])):
        raise ValueError('Non-increasing receipt timestamps')
    end = times[-1]
    start = end - (count-1)*step
    if times[0] > start + tolerance:
        raise ValueError('Insufficient time coverage')
    indices = [min(range(len(times)), key=lambda i: abs(times[i]-(start+k*step))) for k in range(count)]
    if len(set(indices)) != count or any(abs(times[i]-(start+k*step)) > tolerance for k,i in enumerate(indices)):
        raise ValueError('Required sampling cadence not available')
    lo = indices[0]
    if any(times[i+1]-times[i] >= max_gap for i in range(lo,len(times)-1)):
        raise ValueError('Telemetry gap in observation window')
    if dry and any(r['pump'] or r['rain'] > 20 for r in rows[lo:]):
        raise ValueError('Dry-down model requires no observed irrigation or rain in history')
    return [rows[i] for i in indices]


def forecast_window(bundle, rows):
    result = {}
    for key in ('zone1_moisture','zone2_moisture'):
        x = forecast.make_features([r[key] for r in rows], [r['temperature'] for r in rows], [r['humidity'] for r in rows]).reshape(1,-1)
        values = forecast.predictions(bundle['model'], x)
        result[key] = {'current_index': float(x[0,0]), 'predicted_index': float(values[bundle['selected']][0]),
                       'persistence_index':float(values['persistence'][0]), 'linear_trend_index':float(values['linear_trend'][0])}
    return {'status':'AVAILABLE','model':bundle['selected'],'source':bundle['source'],
            'experimentally_validated':False,'horizon_minutes':30,
            'condition':'No rain or irrigation during forecast; synthetic dry-down model', 'zones':result}


def anomaly_window(bundle, rows):
    return anomaly.assess_window(bundle['model'],bundle['threshold'],
               [[r['zone1_moisture'],r['zone2_moisture'],r['rain'],int(r['pump'])] for r in rows])


def read_report(path, source):
    if not path.is_file():
        return unavailable('Run the corresponding local training or simulation command')
    try:
        report = json.loads(path.read_text(), parse_constant=lambda s: (_ for _ in ()).throw(ValueError(s)))
        if report.get('source') != source or report.get('experimentally_validated') is not False:
            raise ValueError('Unexpected provenance')
        return {'status':'AVAILABLE','report':report}
    except (OSError, ValueError, AttributeError):
        return unavailable('Invalid local report; regenerate it')


def load_bundle(path, kind, enabled):
    if not enabled:
        return None, 'Local model loading disabled'
    if not path.is_file():
        return None, 'Train the local model first'
    try:
        # joblib is pickle-based. Never load artifacts from untrusted sources.
        b = joblib.load(path)
        if kind == 'forecast':
            if tuple(b['features']) != forecast.FEATURE_NAMES or b['source'] != 'SYNTHETIC_DRY_DOWN' or b['horizon_minutes'] != 30 or b['selected'] not in ('persistence','linear_trend','random_forest'):
                raise ValueError('Unexpected forecast artifact metadata')
        else:
            if tuple(b['features']) != anomaly.FEATURES or b['source'] != 'SYNTHETIC_SENSOR_EXPERIMENT' or b['step_seconds'] != 5 or b['window_samples'] != 12 or not math.isfinite(float(b['threshold'])):
                raise ValueError('Unexpected anomaly artifact metadata')
        return b, None
    except Exception:
        return None, 'Local artifact could not be loaded; retrain with current dependencies'


def read_traces(path):
    if not path.is_file():
        return {}, unavailable('Run the digital twin benchmark first')
    try:
        groups = defaultdict(list)
        all_rows = []
        with path.open(newline='') as f:
            for raw in csv.DictReader(f):
                if len(all_rows) >= 100000:
                    raise ValueError('Too many trace rows')
                row = {k: v if k in STRING_FIELDS else int(v) if k in INTEGER_FIELDS else float(v) for k,v in raw.items()}
                if any(isinstance(v,float) and not math.isfinite(v) for v in row.values()):
                    raise ValueError('Nonfinite trace')
                groups[(row['scenario'],row['controller'])].append(row)
                all_rows.append(row)
        if not all_rows:
            raise ValueError('Empty trace')
        # Recalculate benchmark from the same trace served to clients.
        return dict(groups), {'status':'AVAILABLE','report':benchmark(all_rows)}
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError):
        return {}, unavailable('Invalid simulation trace; regenerate it')


def create_intelligence_app(db_path=None, ingest_token=None, clock=None, artifact_dir=None, results_dir=None, load_models=None, water_config=None):
    path = Path(db_path or os.environ.get('AGROCORE_DB_PATH', DEFAULT_DB)).resolve()
    clock = clock or (lambda: datetime.now(timezone.utc))
    app = create_app(path, ingest_token, clock)
    app.title = 'AGROCORE Unified Intelligence API'
    app.version = '2.1.0'
    artifacts = Path(artifact_dir or ROOT/'ml/artifacts')
    results = Path(results_dir or ROOT/'simulation/results')
    enabled = load_models if load_models is not None else os.environ.get('AGROCORE_LOAD_LOCAL_MODELS') == '1'
    config = water_config if water_config is not None else WaterConfig()
    fb, fr = load_bundle(artifacts/'forecast.joblib','forecast',enabled)
    ab, ar = load_bundle(artifacts/'anomaly.joblib','anomaly',enabled)
    traces, sim_report = read_traces(results/'irrigation_trace.csv')
    reports = {'forecast': read_report(artifacts/'forecast_metrics.json','SYNTHETIC_DRY_DOWN'),
               'anomaly': read_report(artifacts/'anomaly_metrics.json','SYNTHETIC_SENSOR_EXPERIMENT'),
               'simulation': sim_report}

    def snapshot():
        # Separate read connection to original V2 DB; no synthetic insertions.
        with closing(sqlite3.connect(path,timeout=5)) as conn:
            conn.row_factory = sqlite3.Row
            rows = [dict(r) for r in reversed(conn.execute('SELECT * FROM telemetry ORDER BY id DESC LIMIT 5000').fetchall())]
        for r in rows:
            r['pump'] = bool(r['pump'])
        return rows

    @app.get('/api/intelligence/status')
    def status():
        return {'version':'2.1.0','advisory_only':True,'hardware_control':False,
                'forecast_model':{'loaded':fb is not None,'reason':fr},
                'anomaly_model':{'loaded':ab is not None,'reason':ar},
                'reports':{k:v['status'] for k,v in reports.items()},
                'water_calibration':{'flow_lpm':config.flow_lpm,'capacity_liters':config.capacity_liters},
                'note':'Live receipt data, synthetic experiments and simulation traces are distinct sources.'}

    @app.get('/api/intelligence/benchmarks')
    def benchmarks():
        return {'advisory_only':True,'experimentally_validated':False, **reports}

    @app.get('/api/intelligence/live')
    def live():
        rows = snapshot()
        age = None if not rows else (clock().timestamp()-stamp(rows[-1]))
        freshness = 'WAITING' if age is None else 'CLOCK_ERROR' if age < 0 else 'STALE' if age >= STALE_SECONDS else 'RECENT'
        out = {'source':'RECEIVED_TELEMETRY','advisory_only':True,'hardware_control':False,
               'freshness':freshness,'age_seconds':round(age,2) if age is not None else None,
               'latest':rows[-1] if rows else None,'sample_count':len(rows),
               'note':'Receipt freshness does not verify sensor accuracy or physical pump state.'}
        try:
            out['water'] = {'status':'AVAILABLE' if rows else 'WAITING','analysis':analyze_water(rows,config)}
        except ValueError as exc:
            out['water'] = unavailable(str(exc))
        for kind,bundle,reason in [('forecast',fb,fr),('anomaly',ab,ar)]:
            if freshness != 'RECENT':
                out[kind] = unavailable('No recent telemetry')
            elif bundle is None:
                out[kind] = unavailable(reason)
            else:
                try:
                    if kind == 'forecast':
                        window = select_window(rows,7,300,5,15,dry=True)
                        out[kind] = forecast_window(bundle,window)
                    else:
                        window = select_window(rows,12,5,2,8)
                        out[kind] = anomaly_window(bundle,window)
                except ValueError as exc:
                    out[kind] = unavailable(str(exc))
        return out

    @app.get('/api/intelligence/demo')
    def demo():
        # Explicit illustrative inputs, never ingested into the live database.
        dry = [dict(zone1_moisture=32.4-.45*i,zone2_moisture=43-.38*i,temperature=31,humidity=52) for i in range(7)]
        noisy = [dict(zone1_moisture=35+(.15 if i%2 else -.15),zone2_moisture=45-.04*i,rain=0,pump=False) for i in range(12)]
        noisy[-1]['zone1_moisture'] = 49
        from analytics.water_resources import demo_records
        return {'source':'ILLUSTRATIVE_SYNTHETIC_INPUTS','advisory_only':True,'experimentally_validated':False,
                'forecast':forecast_window(fb,dry) if fb is not None else unavailable(fr),
                'anomaly':anomaly_window(ab,noisy) if ab is not None else unavailable(ar),
                'water':analyze_water(demo_records(),WaterConfig(3,10)),
                'note':'Separate illustrative inputs; not live readings or a new test benchmark.'}

    @app.get('/api/simulation/scenarios')
    def scenarios():
        return {'source':'SYNTHETIC_BENCH_SIMULATION','status':sim_report['status'],
                'scenarios':sorted({s for s,c in traces}), 'controllers':sorted({c for s,c in traces}),
                'experimentally_validated':False}

    @app.get('/api/simulation/trace')
    def trace(scenario:str,controller:str):
        if not traces:
            raise HTTPException(503,'Simulation unavailable; regenerate local trace')
        if (scenario,controller) not in traces:
            raise HTTPException(404,'Unknown scenario/controller pair')
        return {'source':'SYNTHETIC_BENCH_SIMULATION','experimentally_validated':False,
                'scenario':scenario,'controller':controller,'count':len(traces[scenario,controller]),
                'data':traces[scenario,controller]}
    return app
