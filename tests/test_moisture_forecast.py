import unittest
import numpy as np
from ml.moisture_forecast import make_features, synthetic_data, grouped_split, predictions


class ForecastTests(unittest.TestCase):
    def test_feature_shape(self):
        self.assertEqual(make_features([50]*7,[30]*7,[60]*7).shape,(9,))
    def test_chronological_slope(self):
        self.assertAlmostEqual(make_features([56,55,54,53,52,51,50],[30]*7,[60]*7)[2],-1)
    def test_missing_history(self):
        with self.assertRaises(ValueError): make_features([50]*6,[30]*7,[60]*7)
    def test_nonfinite(self):
        with self.assertRaises(ValueError): make_features([float('nan')]*7,[30]*7,[60]*7)
    def test_invalid_moisture(self):
        with self.assertRaises(ValueError): make_features([101]*7,[30]*7,[60]*7)
    def test_invalid_weather(self):
        with self.assertRaises(ValueError): make_features([50]*7,[30]*7,[-1]*7)
    def test_group_split(self):
        _, _, g = synthetic_data(scenarios=12)
        tr,va,te = grouped_split(g)
        sets = [set(g[i]) for i in (tr,va,te)]
        self.assertFalse(sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2])
        self.assertEqual(sum(len(i) for i in (tr,va,te)),len(g))
    def test_reproducibility_and_range(self):
        a = synthetic_data(scenarios=2)
        b = synthetic_data(scenarios=2)
        for x,y in zip(a,b): np.testing.assert_array_equal(x,y)
        self.assertTrue(np.all((a[1]>=0)&(a[1]<=100)))
    def test_baselines_and_bounds(self):
        class Stub:
            def predict(self,x): return np.full(len(x),-200.)
        x=np.array([make_features([56,55,54,53,52,51,50],[30]*7,[60]*7)])
        p=predictions(Stub(),x)
        self.assertAlmostEqual(p['persistence'][0],50)
        self.assertAlmostEqual(p['linear_trend'][0],44)
        self.assertEqual(p['random_forest'][0],0)


if __name__ == '__main__': unittest.main()
