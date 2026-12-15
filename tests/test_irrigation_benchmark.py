import collections
import math
import unittest
from simulation.irrigation_benchmark import simulate, summarize, benchmark


class DigitalTwinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = simulate()
        cls.report = benchmark(cls.rows)
        cls.groups = collections.defaultdict(list)
        for row in cls.rows:
            cls.groups[row['scenario'], row['controller']].append(row)

    def run_rows(self, scenario, controller='v2_policy'):
        return self.groups[scenario, controller]

    def test_paired_scenarios(self):
        self.assertEqual(self.report['scenario_count'], 11)
        self.assertEqual(len(self.rows), 6600)
        for (scenario, controller), rows in self.groups.items():
            self.assertEqual(len(rows), 300)
            self.assertEqual([r['time_s'] for r in rows], list(range(300)))
            other = self.run_rows(scenario, 'v1_rule' if controller == 'v2_policy' else 'v2_policy')
            for key in ('zone1_true','zone2_true','tank_liters','rain_true'):
                self.assertEqual(rows[0][key], other[0][key])
            self.assertEqual([r['rain_true'] for r in rows], [r['rain_true'] for r in other])

    def test_water_balance(self):
        for rows in self.groups.values():
            used = sum(r['simulated_water_liters'] for r in rows)
            self.assertAlmostEqual(used, rows[0]['tank_liters']-rows[-1]['next_tank_liters'], places=6)
            for i, r in enumerate(rows):
                self.assertGreaterEqual(r['simulated_water_liters'], 0)
                self.assertLessEqual(r['simulated_water_liters'], .05+1e-8)
                if not r['pump_requested']:
                    self.assertEqual(r['simulated_water_liters'],0)
                if i+1 < len(rows):
                    self.assertAlmostEqual(r['next_tank_liters'], rows[i+1]['tank_liters'])

    def test_state_bounds(self):
        for r in self.rows:
            for key in ('zone1_true','zone2_true','next_zone1_true','next_zone2_true'):
                self.assertTrue(math.isfinite(r[key]) and 0 <= r[key] <= 100)
            self.assertTrue(0 <= r['next_tank_liters'] <= 10)

    def test_baseline_matches_original_logic(self):
        for (scenario, controller), rows in self.groups.items():
            if controller != 'v1_rule':
                continue
            for r in rows:
                expected = (r['tank_reported_percent'] >= 20 and r['rain_reported'] <= 20
                            and min(r['zone1_reported'], r['zone2_reported']) < 30)
                self.assertEqual(bool(r['pump_requested']),expected)

    def test_rain_and_low_tank_guards(self):
        for scenario in ('rain_arrival','low_reservoir'):
            rows = self.run_rows(scenario)
            self.assertTrue(any(r['pump_requested'] for r in rows))
            blocked = [r for r in rows if r['rain_true'] >= 20 or r['tank_liters'] <= 2]
            self.assertTrue(blocked)
            self.assertFalse(any(r['pump_requested'] for r in blocked))

    def test_invalid_sensor_guards(self):
        for scenario,key in [('tank_sensor_failure','tank_valid'),('soil_sensor_invalid','soil_valid')]:
            rows = self.run_rows(scenario)
            invalid = [r for r in rows if not r[key]]
            self.assertTrue(invalid)
            self.assertFalse(any(r['pump_requested'] for r in invalid))
            self.assertEqual(invalid[0]['reason'],'INVALID_SENSOR')

    def test_stale_guard(self):
        rows = self.run_rows('stale_sensor_sample')
        stale = [r for r in rows if r['sample_age_seconds'] >= 3]
        self.assertTrue(stale)
        self.assertEqual(stale[0]['reason'],'STALE_SAMPLE')
        self.assertFalse(any(r['pump_requested'] for r in stale))

    def test_wet_zone_protection(self):
        rows = self.run_rows('already_wet')
        self.assertEqual(rows[0]['reason'],'WET_ZONE_GUARD')
        self.assertFalse(any(r['pump_requested'] for r in rows))
        self.assertGreater(summarize(self.run_rows('already_wet','v1_rule'))['wet_zone_request_seconds'],0)

    def test_runtime_latch(self):
        for scenario in ('stuck_dry_sensor','slow_infiltration'):
            rows = self.run_rows(scenario)
            self.assertEqual(sum(r['pump_requested'] for r in rows[:10]),10)
            self.assertTrue(all(r['reason']=='RUNTIME_LIMIT_LATCHED' and not r['pump_requested'] for r in rows[10:]))
        self.assertLessEqual(self.report['aggregate']['v2_policy']['longest_request_seconds'],10)

    def test_cooldown(self):
        for (scenario,controller), rows in self.groups.items():
            if controller != 'v2_policy':
                continue
            stopped = None
            was_on = False
            for r in rows:
                if was_on and not r['pump_requested']:
                    stopped = r['time_s']
                if not was_on and r['pump_requested'] and stopped is not None:
                    self.assertGreaterEqual(r['time_s']-stopped,30)
                was_on = bool(r['pump_requested'])

    def test_healthy_idle(self):
        for c in ('v1_rule','v2_policy'):
            self.assertFalse(any(r['pump_requested'] for r in self.run_rows('healthy_idle',c)))

    def test_tradeoff_visible_and_no_hardware_claim(self):
        a,b = (self.report['aggregate'][c] for c in ('v1_rule','v2_policy'))
        self.assertEqual(b['unsafe_request_seconds'],0)
        self.assertEqual(b['wet_zone_request_seconds'],0)
        self.assertGreater(a['unsafe_request_seconds'],0)
        self.assertGreater(b['dry_zone_seconds'],a['dry_zone_seconds'])
        self.assertFalse(self.report['experimentally_validated'])
        self.assertFalse(self.report['ml_used_for_control'])
        self.assertTrue(self.report['advisory_only'])

    def test_bad_trace_rejected(self):
        with self.assertRaises(ValueError):
            summarize([])
        rows = self.run_rows('balanced_dry')
        with self.assertRaises(ValueError):
            summarize([rows[0],rows[2]])
        with self.assertRaises(ValueError):
            benchmark(rows)

    def test_reproducible(self):
        self.assertEqual(self.rows,simulate())


if __name__ == '__main__':
    unittest.main()
