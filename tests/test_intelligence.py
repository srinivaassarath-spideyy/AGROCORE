"""Integration tests using locally generated synthetic artifacts, no hardware."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from fastapi.testclient import TestClient
from backend.intelligence import create_intelligence_app, select_window

ROOT = Path(__file__).resolve().parents[1]


class IntelligenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        required = ['ml/artifacts/forecast.joblib','ml/artifacts/anomaly.joblib',
                    'ml/artifacts/forecast_metrics.json','ml/artifacts/anomaly_metrics.json',
                    'simulation/results/irrigation_trace.csv']
        for name in required:
            if not (ROOT/name).is_file():
                raise RuntimeError('Generate local training and simulation artifacts first: '+name)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.now = datetime(2026,1,1,tzinfo=timezone.utc)
        self.headers = {'X-Agrocore-Token':'test-only'}
        self.sample = dict(zone1_moisture=32,zone2_moisture=42,rain=0,temperature=30,humidity=55,tank_level=80,tank_distance=4,pump=False)
        self.client = self.client_for(load_models=True)

    def client_for(self, **kw):
        c = TestClient(create_intelligence_app(self.path/'test.sqlite3', 'test-only', lambda:self.now, **kw))
        self.addCleanup(c.close)
        return c

    def post(self, **kw):
        r = self.client.post('/api/telemetry',json={**self.sample,**kw},headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)

    def seed(self, count=12, interval=5, **kw):
        for i in range(count):
            if i:
                self.now += timedelta(seconds=interval)
            self.post(**kw)

    def live(self):
        r = self.client.get('/api/intelligence/live')
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def test_models_and_reports(self):
        s = self.client.get('/api/intelligence/status').json()
        self.assertTrue(s['forecast_model']['loaded'],s)
        self.assertTrue(s['anomaly_model']['loaded'],s)
        self.assertTrue(all(v=='AVAILABLE' for v in s['reports'].values()))
        self.assertFalse(s['hardware_control'])

    def test_empty_database(self):
        r = self.live()
        self.assertEqual(r['freshness'],'WAITING')
        self.assertIsNone(r['latest'])
        self.assertEqual(r['forecast']['status'],'UNAVAILABLE')
        self.assertEqual(r['anomaly']['status'],'UNAVAILABLE')

    def test_demo_isolation(self):
        r = self.client.get('/api/intelligence/demo').json()
        self.assertEqual(r['source'],'ILLUSTRATIVE_SYNTHETIC_INPUTS')
        self.assertEqual(r['forecast']['status'],'AVAILABLE')
        self.assertIn(r['anomaly']['status'],('SUSPECT','NOT_FLAGGED'))
        self.assertAlmostEqual(r['water']['estimated_liters_from_classified_intervals'],.5)
        self.assertEqual(self.client.get('/api/history').json()['count'],0)

    def test_missing_artifacts(self):
        c = self.client_for(artifact_dir=self.path/'missing',results_dir=self.path/'missing',load_models=True)
        s = c.get('/api/intelligence/status').json()
        self.assertFalse(s['forecast_model']['loaded'])
        self.assertEqual(s['reports']['simulation'],'UNAVAILABLE')
        self.assertEqual(c.get('/api/simulation/trace',params={'scenario':'balanced_dry','controller':'v1_rule'}).status_code,503)
        self.assertEqual(c.get('/api/intelligence/demo').json()['forecast']['status'],'UNAVAILABLE')

    def test_model_loading_opt_out(self):
        c = self.client_for(load_models=False)
        self.assertFalse(c.get('/api/intelligence/status').json()['anomaly_model']['loaded'])
        self.assertEqual(c.get('/api/intelligence/benchmarks').json()['forecast']['status'],'AVAILABLE')

    def test_auth_still_required(self):
        self.assertEqual(self.client.post('/api/telemetry',json=self.sample).status_code,401)
        self.post()
        self.assertEqual(self.live()['sample_count'],1)

    def test_no_control_endpoint(self):
        self.assertEqual(self.client.post('/api/control/start').status_code,404)
        self.assertEqual(self.client.post('/api/simulation/trace').status_code,405)

    def test_recent_single_sample(self):
        self.post()
        r = self.live()
        self.assertEqual(r['freshness'],'RECENT')
        self.assertEqual(r['forecast']['status'],'UNAVAILABLE')
        self.assertEqual(r['anomaly']['status'],'UNAVAILABLE')
        self.assertIsNone(r['water']['analysis']['estimated_tank_liters'])

    def test_anomaly_cadence(self):
        self.seed()
        r = self.live()
        self.assertIn(r['anomaly']['status'],('SUSPECT','NOT_FLAGGED'))
        self.assertEqual(r['forecast']['status'],'UNAVAILABLE')

    def test_anomaly_gap(self):
        self.seed(20,10)
        self.assertEqual(self.live()['anomaly']['status'],'UNAVAILABLE')

    def test_forecast_history(self):
        self.seed(181,10)
        r = self.live()['forecast']
        self.assertEqual(r['status'],'AVAILABLE',r)
        for v in r['zones'].values():
            self.assertGreaterEqual(v['predicted_index'],0)
            self.assertLessEqual(v['predicted_index'],100)
        self.assertFalse(r['experimentally_validated'])

    def test_forecast_blocks_wet_history(self):
        self.seed(181,10,pump=True)
        r = self.live()['forecast']
        self.assertEqual(r['status'],'UNAVAILABLE')
        self.assertIn('irrigation',r['reason'])

    def test_stale_blocks_inference(self):
        self.seed()
        self.now += timedelta(seconds=15)
        r = self.live()
        self.assertEqual(r['freshness'],'STALE')
        self.assertEqual(r['anomaly']['status'],'UNAVAILABLE')

    def test_clock_error(self):
        self.post()
        self.now -= timedelta(seconds=1)
        self.assertEqual(self.live()['freshness'],'CLOCK_ERROR')

    def test_duplicate_timestamps(self):
        self.post()
        self.post()
        self.assertEqual(self.live()['water']['status'],'UNAVAILABLE')

    def test_simulation_reports_and_trace(self):
        r = self.client.get('/api/intelligence/benchmarks').json()['simulation']['report']
        s = self.client.get('/api/simulation/scenarios').json()
        self.assertEqual(len(s['scenarios']),r['scenario_count'])
        self.assertEqual(len(s['controllers']),2)
        t = self.client.get('/api/simulation/trace',params={'scenario':s['scenarios'][0],'controller':'v2_policy'}).json()
        self.assertEqual(t['source'],'SYNTHETIC_BENCH_SIMULATION')
        self.assertEqual(t['count'],300)
        self.assertEqual(self.client.get('/api/history').json()['count'],0)

    def test_unknown_scenario(self):
        self.assertEqual(self.client.get('/api/simulation/trace',params={'scenario':'not-a-scenario','controller':'v2_policy'}).status_code,404)

    def test_gap_and_dry_window_validation(self):
        rows = [dict(timestamp=(self.now+timedelta(seconds=i*5)).isoformat(),pump=False,rain=0) for i in range(12)]
        self.assertEqual(len(select_window(rows,12,5,2,8)),12)
        rows[4]['rain']=21
        with self.assertRaises(ValueError):
            select_window(rows,12,5,2,8,dry=True)
        with self.assertRaises(ValueError):
            select_window(rows[:4]+rows[5:],11,5,2,8)

if __name__=='__main__':
    unittest.main(verbosity=2)
