from datetime import datetime, timedelta, timezone
import unittest
from analytics.water_resources import WaterConfig, analyze_water, demo_records


def row(seconds, pump=False, level=80):
    stamp = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=seconds)
    return dict(timestamp=stamp.isoformat(), pump=pump, tank_level=level)


class WaterResourceTests(unittest.TestCase):
    def test_demo_accounting(self):
        r = analyze_water(demo_records(), WaterConfig(3, 10))
        self.assertEqual(r['observed_span_seconds'], 65)
        self.assertEqual(r['estimated_pump_on_seconds'], 10)
        self.assertEqual(r['estimated_pump_off_seconds'], 10)
        self.assertEqual(r['unknown_transition_seconds'], 10)
        self.assertEqual(r['unknown_gap_seconds'], 35)
        self.assertAlmostEqual(r['classified_coverage_fraction'], 20/65)
        self.assertAlmostEqual(r['estimated_liters_from_classified_intervals'], .5)

    def test_no_calibration_no_volume(self):
        r = analyze_water([row(0, True), row(5, True)])
        self.assertEqual(r['estimated_pump_on_seconds'], 5)
        self.assertIsNone(r['estimated_liters_from_classified_intervals'])
        self.assertIsNone(r['estimated_tank_liters'])

    def test_empty_history(self):
        r = analyze_water([], WaterConfig(3, 10))
        self.assertEqual(r['sample_count'], 0)
        self.assertIsNone(r['estimated_liters_from_classified_intervals'])
        self.assertIsNone(r['classified_coverage_fraction'])
        self.assertIsNone(r['estimated_tank_liters'])

    def test_single_sample(self):
        r = analyze_water([row(0, True)], WaterConfig(3, 10))
        self.assertIsNone(r['estimated_liters_from_classified_intervals'])
        self.assertAlmostEqual(r['estimated_tank_liters'], 8)

    def test_transition_unknown(self):
        r = analyze_water([row(0), row(5, True)], WaterConfig(3))
        self.assertEqual(r['unknown_transition_seconds'], 5)
        self.assertIsNone(r['estimated_liters_from_classified_intervals'])

    def test_gap_boundary(self):
        r = analyze_water([row(0, True), row(15, True)], WaterConfig(3))
        self.assertEqual(r['unknown_gap_seconds'], 15)
        self.assertEqual(r['estimated_pump_on_seconds'], 0)
        self.assertIsNone(r['estimated_liters_from_classified_intervals'])

    def test_same_state_off(self):
        r = analyze_water([row(0), row(5)], WaterConfig(3))
        self.assertEqual(r['estimated_liters_from_classified_intervals'], 0)
        self.assertEqual(r['classified_coverage_fraction'], 1)

    def test_tank_error_last_sample(self):
        r = analyze_water([row(0), row(5, level=-1)], WaterConfig(3, 10))
        self.assertIsNone(r['last_reported_tank_percent'])
        self.assertIsNone(r['estimated_tank_liters'])
        self.assertIsNone(r['continuous_pump_minutes_to_reserve_at_last_sample'])

    def test_reserve(self):
        r = analyze_water([row(0, level=80)], WaterConfig(3, 10))
        self.assertAlmostEqual(r['estimated_liters_above_reserve'], 6)
        self.assertAlmostEqual(r['continuous_pump_minutes_to_reserve_at_last_sample'], 2)

    def test_below_reserve(self):
        r = analyze_water([row(0, level=10)], WaterConfig(3, 10))
        self.assertEqual(r['estimated_liters_above_reserve'], 0)
        self.assertEqual(r['continuous_pump_minutes_to_reserve_at_last_sample'], 0)

    def test_no_flow_no_depletion_time(self):
        r = analyze_water([row(0)], WaterConfig(capacity_liters=10))
        self.assertAlmostEqual(r['estimated_tank_liters'], 8)
        self.assertIsNone(r['continuous_pump_minutes_to_reserve_at_last_sample'])

    def test_net_tank_change_not_consumption(self):
        r = analyze_water([row(0, level=40), row(5, level=80)], WaterConfig(3, 10))
        self.assertEqual(r['net_tank_change_index_points'], 40)
        self.assertEqual(r['estimated_liters_from_classified_intervals'], 0)

    def test_duplicate_and_reverse_rejected(self):
        for rows in ([row(0), row(0)], [row(5), row(0)]):
            with self.assertRaises(ValueError):
                analyze_water(rows)

    def test_naive_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            analyze_water([dict(row(0), timestamp='2026-01-01T00:00:00')])

    def test_invalid_values(self):
        for level in [-2, -.5, 101, float('nan'), float('inf'), True, '80']:
            with self.subTest(level=level), self.assertRaises(ValueError):
                analyze_water([row(0, level=level)])
        for pump in [0, 1, None, 'false']:
            with self.subTest(pump=pump), self.assertRaises(ValueError):
                analyze_water([row(0, pump=pump)])

    def test_config_validation(self):
        for kwargs in [dict(flow_lpm=0), dict(capacity_liters=-1), dict(reserve_percent=101),
                       dict(max_gap_seconds=0), dict(flow_lpm=float('nan')), dict(flow_lpm=True)]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                WaterConfig(**kwargs)

    def test_timezone_normalization(self):
        rows = [row(0), dict(row(5), timestamp='2026-01-01T05:30:05+05:30')]
        self.assertEqual(analyze_water(rows)['estimated_pump_off_seconds'], 5)

    def test_advisory_only(self):
        r = analyze_water(demo_records())
        self.assertTrue(r['advisory_only'])
        self.assertEqual(r['measurement_type'], 'MODEL_BASED_ESTIMATE_NOT_MEASURED')
        self.assertNotIn('request_pump', r)


if __name__ == '__main__':
    unittest.main()
