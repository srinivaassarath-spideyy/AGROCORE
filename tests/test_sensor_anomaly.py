import unittest
import numpy as np
from sklearn.ensemble import IsolationForest
from ml.sensor_anomaly import (WINDOW,FEATURES,make_features,synthetic_data,split,
                               rule_score,evaluate,choose_threshold,assess_window)


class AnomalyTests(unittest.TestCase):
    def setUp(self):
        self.rows=np.column_stack([np.linspace(45,44,WINDOW),
                                  np.linspace(51,50.5,WINDOW),
                                  np.zeros(WINDOW),np.zeros(WINDOW)])

    def test_feature_shape(self):
        f=make_features(self.rows)
        self.assertEqual(f.shape,(len(FEATURES),))
        self.assertTrue(np.isfinite(f).all())

    def test_chronology(self):
        f=make_features(self.rows); b=make_features(self.rows[::-1])
        np.testing.assert_allclose(f[8:10],-b[8:10])

    def test_invalid_shape(self):
        with self.assertRaises(ValueError): make_features(self.rows[:-1])

    def test_nonfinite(self):
        self.rows[0,0]=np.nan
        with self.assertRaises(ValueError): make_features(self.rows)

    def test_invalid_range(self):
        for col in range(3):
            a=self.rows.copy(); a[0,col]=101
            with self.assertRaises(ValueError): make_features(a)

    def test_invalid_pump(self):
        self.rows[1,3]=.5
        with self.assertRaises(ValueError): make_features(self.rows)

    def test_constant_sensor_features(self):
        self.rows[:,0]=42
        f=make_features(self.rows)
        self.assertEqual(f[10],1)
        self.assertEqual(f[6],0)

    def test_spike_feature(self):
        self.rows[-1,0]+=12
        self.assertGreater(rule_score(make_features(self.rows)[None,:])[0],10)

    def test_reproducible_dataset(self):
        a=synthetic_data(episodes=12); b=synthetic_data(episodes=12)
        for x,y in zip(a,b): np.testing.assert_array_equal(x,y)
        self.assertTrue(np.isfinite(a[0]).all())
        self.assertEqual(set(a[1]),{0,1})
        self.assertFalse(a[1][np.isin(a[2]%6,[0,1])].any())

    def test_episode_split(self):
        _,_,g,_=synthetic_data(episodes=18)
        parts=split(g)
        a,b,c=[set(g[p]) for p in parts]
        self.assertFalse((a&b)|(a&c)|(b&c))
        self.assertEqual(a|b|c,set(g))
        self.assertEqual(sum(map(len,parts)),len(g))

    def test_threshold_and_metrics(self):
        s=np.array([.1,.2,.8,.9]); y=np.array([0,0,1,1])
        t=choose_threshold(s,y)
        self.assertEqual(evaluate(y,s>=t)['f1'],1)
        self.assertEqual(evaluate(y,s>=t)['false_positive_rate'],0)

    def test_advisory_output(self):
        x,y,g,k=synthetic_data(episodes=12)
        model=IsolationForest(n_estimators=8,random_state=42).fit(x[np.isin(g%6,[0,1])])
        result=assess_window(model,.5,self.rows)
        self.assertIn(result['status'],('SUSPECT','NOT_FLAGGED'))
        self.assertFalse(result['experimentally_validated'])
        self.assertTrue(np.isfinite(result['anomaly_score']))


if __name__=='__main__': unittest.main()
