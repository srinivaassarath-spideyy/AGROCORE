"""Synthetic dry-down forecast experiment; no physical pump control."""
from pathlib import Path
import json
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
import joblib

STEP_MINUTES = 5
HISTORY = 7  # observations at -30, -25, ..., 0 min
HORIZON = 6  # +30 min
FEATURE_NAMES = (
    'current_moisture_index', 'mean_history', 'slope_per_5min',
    'change_15min', 'history_std', 'temperature_c', 'humidity_pct',
    'mean_temperature_c', 'mean_humidity_pct',
)


def make_features(moisture, temperature, humidity):
    """All inputs are chronological, evenly spaced past observations only."""
    m, t, h = [np.asarray(v, dtype=float) for v in (moisture, temperature, humidity)]
    if any(v.shape != (HISTORY,) or not np.isfinite(v).all() for v in (m, t, h)):
        raise ValueError('Need seven finite 5-minute readings for each input')
    if np.any((m < 0) | (m > 100)) or np.any((h < 0) | (h > 100)):
        raise ValueError('Moisture index and humidity must be in [0,100]')
    if np.any((t < -40) | (t > 85)):
        raise ValueError('Temperature outside supported input range')
    slope = float(np.polyfit(np.arange(HISTORY), m, 1)[0])
    return np.array([m[-1], m.mean(), slope, m[-1]-m[-4], m.std(),
                     t[-1], h[-1], t.mean(), h.mean()])


def synthetic_data(seed=42, scenarios=120):
    """Two zones per simulated dry-weather episode. Never empirical data.

    Dimensionless moisture index, arbitrary drying dynamics and sensor noise.
    Each episode has independent environment and soil parameters. No irrigation
    or rain occurs. Features do not contain future observations or scenario ID.
    """
    rng = np.random.default_rng(seed)
    x, y, groups = [], [], []
    n = 61  # five hours, inclusive endpoints
    for group in range(scenarios):
        phase = rng.uniform(0, 2*np.pi)
        temp = np.clip(rng.uniform(23, 38) + 3*np.sin(np.arange(n)/18+phase)
                       + rng.normal(0, .35, n), 15, 48)
        humidity = np.clip(rng.uniform(35, 85) - 1.1*(temp-temp.mean())
                           + rng.normal(0, 1.1, n), 15, 95)
        for _ in range(2):
            moisture = np.empty(n)
            moisture[0] = rng.uniform(24, 83)
            soil_rate = rng.uniform(.65, 1.35)
            for k in range(1, n):
                # Illustrative, not a calibrated physical or agronomic model.
                drying = soil_rate*(.11+.012*max(temp[k-1]-20,0)
                         + .005*(100-humidity[k-1]))
                drying *= .65 + .7*moisture[k-1]/100
                moisture[k] = np.clip(moisture[k-1]-drying+rng.normal(0,.07),0,100)
            measured = np.clip(moisture+rng.normal(0,.55,n),0,100)
            for k in range(HISTORY-1, n-HORIZON, 2):
                start = k-HISTORY+1
                x.append(make_features(measured[start:k+1],temp[start:k+1],humidity[start:k+1]))
                # Predict the future observed sensor index, not latent ground truth.
                y.append(measured[k+HORIZON])
                groups.append(group)
    return np.asarray(x), np.asarray(y), np.asarray(groups)


def grouped_split(groups, seed=123):
    """Entire weather episodes, including both zones, stay in one partition."""
    ids = np.random.default_rng(seed).permutation(np.unique(groups))
    if len(ids) < 10:
        raise ValueError('At least ten independent episodes required')
    a, b = int(.70*len(ids)), int(.85*len(ids))
    return tuple(np.flatnonzero(np.isin(groups, part)) for part in (ids[:a], ids[a:b], ids[b:]))


def predictions(model, x):
    return {
        'persistence': x[:,0].copy(),
        'linear_trend': np.clip(x[:,0]+HORIZON*x[:,2],0,100),
        'random_forest': np.clip(x[:,0]+model.predict(x),0,100),
    }


def metrics(y, pred):
    return {'mae_index_points': float(mean_absolute_error(y,pred)),
            'rmse_index_points': float(np.sqrt(mean_squared_error(y,pred))),
            'bias_index_points': float(np.mean(pred-y))}


def train():
    x, y, groups = synthetic_data()
    tr, va, te = grouped_split(groups)
    # Predict change rather than directly estimating absolute moisture.
    # Model hyperparameters fixed before evaluating validation/test partitions.
    model = RandomForestRegressor(n_estimators=120,max_depth=9,
                                  min_samples_leaf=8,random_state=42,n_jobs=2)
    model.fit(x[tr], y[tr]-x[tr,0])
    report = {'source':'SYNTHETIC_DRY_DOWN', 'experimentally_validated':False,
              'target':'future observed normalized soil moisture index',
              'condition':'no rain or irrigation for forecast horizon',
              'step_minutes':STEP_MINUTES, 'horizon_minutes':STEP_MINUTES*HORIZON,
              'features':list(FEATURE_NAMES), 'partitions':{}}
    for name, idx in [('train',tr),('validation',va),('test',te)]:
        report['partitions'][name] = {'samples':int(len(idx)),
            'independent_episodes':int(len(np.unique(groups[idx]))),
            'metrics':{k:metrics(y[idx],p) for k,p in predictions(model,x[idx]).items()}}
    # Choose the candidate using validation MAE, not test performance.
    val = report['partitions']['validation']['metrics']
    selected = min(val, key=lambda k: val[k]['mae_index_points'])
    report['selected_on_validation_mae'] = selected
    out = Path(__file__).resolve().parent/'artifacts'
    out.mkdir(exist_ok=True)
    joblib.dump({'model':model,'features':FEATURE_NAMES,'selected':selected,
                 'source':report['source'],'horizon_minutes':30},out/'forecast.joblib')
    (out/'forecast_metrics.json').write_text(json.dumps(report,indent=2)+'\n')
    print('AGROCORE | SYNTHETIC dry-down forecasting experiment')
    for name, p in report['partitions'].items():
        print(f"{name}: {p['independent_episodes']} episodes, {p['samples']} samples")
    print('\nHeld-out test results (normalized index points)')
    for name,m in report['partitions']['test']['metrics'].items():
        print(f"{name:16s} MAE={m['mae_index_points']:.4f} RMSE={m['rmse_index_points']:.4f} BIAS={m['bias_index_points']:+.4f}")
    print('Selected using validation MAE:',selected)
    print('Saved metrics and locally trained candidate model to ml/artifacts/')
    print('Not field validated. Advisory only. No physical pump control.')
    return report


if __name__ == '__main__':
    train()
