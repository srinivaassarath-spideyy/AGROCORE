import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from backend.v2 import create_app

class BackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'test.sqlite3'
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.client = self.make_client()
        self.addCleanup(self.client.close)
        self.headers = {'X-Agrocore-Token':'local-test-only'}
        self.sample = dict(zone1_moisture=25, zone2_moisture=40, rain=0,
                           temperature=28, humidity=60, tank_level=80,
                           tank_distance=4, pump=False)

    def make_client(self, token='local-test-only'):
        return TestClient(create_app(self.db, token, lambda: self.now))

    def post(self, **changes):
        return self.client.post('/api/telemetry', json={**self.sample, **changes}, headers=self.headers)

    def test_waiting(self):
        self.assertEqual(self.client.get('/api/health').json()['telemetry_status'],'WAITING')
        self.assertEqual(self.client.get('/api/telemetry').status_code,404)

    def test_authenticated_ingestion(self):
        self.assertEqual(self.post().status_code,200)
        self.assertEqual(self.client.get('/api/telemetry').json()['zone1_moisture'],25)

    def test_missing_token(self):
        self.assertEqual(self.client.post('/api/telemetry',json=self.sample).status_code,401)
        self.assertEqual(self.client.get('/api/history').json()['count'],0)

    def test_wrong_token(self):
        self.assertEqual(self.client.post('/api/telemetry',json=self.sample,headers={'X-Agrocore-Token':'wrong'}).status_code,401)

    def test_unconfigured_ingestion(self):
        with self.make_client('') as c:
            self.assertEqual(c.post('/api/telemetry',json=self.sample,headers=self.headers).status_code,503)

    def test_ranges(self):
        for changes in ({'zone1_moisture':101},{'zone2_moisture':-1},{'humidity':101},{'rain':-2},{'tank_level':101},{'temperature':86},{'tank_distance':0}):
            with self.subTest(changes=changes):
                self.assertEqual(self.post(**changes).status_code,422)
        self.assertEqual(self.client.get('/api/history').json()['count'],0)

    def test_strict_types(self):
        self.assertEqual(self.post(pump='false').status_code,422)
        self.assertEqual(self.post(zone1_moisture='25').status_code,422)

    def test_tank_error_sentinel(self):
        self.assertEqual(self.post(tank_level=-1,tank_distance=-1).status_code,200)
        self.assertEqual(self.post(tank_level=-1,tank_distance=4).status_code,422)
        self.assertEqual(self.post(tank_level=-0.5,tank_distance=4).status_code,422)

    def test_nonfinite_rejected(self):
        self.assertEqual(self.post(zone1_moisture='NaN').status_code,422)

    def test_stale_data(self):
        self.post()
        self.assertEqual(self.client.get('/api/health').json()['telemetry_status'],'RECENT')
        self.now += timedelta(seconds=15)
        self.assertEqual(self.client.get('/api/health').json()['telemetry_status'],'STALE')
        self.post()
        self.assertEqual(self.client.get('/api/health').json()['telemetry_status'],'RECENT')

    def test_clock_error(self):
        self.post()
        self.now -= timedelta(seconds=1)
        self.assertEqual(self.client.get('/api/health').json()['telemetry_status'],'CLOCK_ERROR')

    def test_event_deduplication(self):
        for pump in (False,False,True,True,False):
            self.assertEqual(self.post(pump=pump).status_code,200)
        events=self.client.get('/api/events').json()['events']
        self.assertEqual([e['type'] for e in events],['SYSTEM INITIALIZED','IRRIGATION STARTED','IRRIGATION STOPPED'])
        self.assertEqual([e['pump'] for e in events],[False,True,False])

    def test_restart_persistence(self):
        self.post(pump=True)
        with self.make_client() as c:
            self.assertTrue(c.get('/api/telemetry').json()['pump'])
            self.assertEqual(c.get('/api/history').json()['count'],1)
            self.assertEqual(c.post('/api/telemetry',json={**self.sample,'pump':True},headers=self.headers).status_code,200)
            self.assertEqual(c.get('/api/events').json()['count'],1)

    def test_bounded_history(self):
        for n in range(5): self.post(zone1_moisture=n)
        records=self.client.get('/api/history?limit=2').json()['data']
        self.assertEqual([r['zone1_moisture'] for r in records],[3,4])
        self.assertEqual(self.client.get('/api/history?limit=1001').status_code,422)

    def test_read_only_control(self):
        self.assertEqual(self.client.post('/api/control/start').status_code,404)

if __name__ == '__main__':
    unittest.main(verbosity=2)
