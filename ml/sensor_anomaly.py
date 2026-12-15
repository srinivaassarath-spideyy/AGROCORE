"""Reproducible synthetic soil-sensor anomaly experiment. Advisory, not control."""
from pathlib import Path
import json
import numpy as np
import joblib
from sklearn.ensemble import IsolationForest
from sklearn.metrics import precision_recall_fscore_support, confusion_matrix

STEP_SECONDS = 5
WINDOW = 12
FEATURES = ('zone1_step','zone2_step','zone1_max_step','zone2_max_step',
            'zone1_noise','zone2_noise','zone1_range','zone2_range',
            'zone1_net_change','zone2_net_change','zone1_flat_fraction',
            'zone2_flat_fraction','change_disagreement','wet_fraction','pump_fraction')
FAULTS = ('spike','stuck','drift','noise')


def make_features(rows):
    """12 chronological, equally spaced rows: z1,z2,rain index,pump (0/1).

    Caller must validate timestamps/cadence and sensor health. No missing
    or invalid values are accepted. Features describe the window ending now.
    """
    a = np.asarray(rows, dtype=float)
    if a.shape != (WINDOW, 4) or not np.isfinite(a).all():
        raise ValueError('Expected 12 finite rows of four values')
    if np.any((a[:,:3] < 0) | (a[:,:3] > 100)) or not np.isin(a[:,3],[0,1]).all():
        raise ValueError('Invalid sensor range or pump state')
    d = np.diff(a[:,:2],axis=0)
    return np.r_[np.abs(d[-1]), np.max(np.abs(d),axis=0), np.std(d,axis=0),
                 np.ptp(a[:,:2],axis=0), a[-1,:2]-a[0,:2],
                 np.mean(np.abs(d)<.025,axis=0),
                 abs((a[-1,0]-a[0,0])-(a[-1,1]-a[0,1])),
                 np.mean(a[:,2]>20), np.mean(a[:,3])]


def synthetic_data(seed=42, episodes=180):
    """Generate independent simulated episodes, including benign wetting events.

    Fault labels mean a window overlaps an injected fault, not a diagnosed
    hardware defect. Fault severity, zone, onset and normal dynamics vary.
    """
    rng = np.random.default_rng(seed)
    x,y,g,kinds = [],[],[],[]
    n = 84
    for group in range(episodes):
        kind = ('normal','normal',*FAULTS)[group % 6]
        rain = np.clip(rng.normal(4,2,n),0,100)
        pump = np.zeros(n)
        # Simulated rain or shared-pump watering; varied zone response.
        for _ in range(rng.integers(0,3)):
            start = int(rng.integers(5,n-13)); stop = min(n,start+int(rng.integers(5,16)))
            if rng.random()<.5: rain[start:stop] = rng.uniform(30,90)
            else: pump[start:stop] = 1
        m = np.empty((n,2)); m[0] = rng.uniform(18,78,2)
        gain = rng.uniform(.08,.65,2); dry = rng.uniform(.003,.055,2)
        for i in range(1,n):
            wet = (rain[i]>20) or bool(pump[i])
            m[i] = np.clip(m[i-1]-dry+wet*gain+rng.normal(0,.07,2),0,100)
        noise = rng.uniform(.10,.70,2)
        m = np.clip(m + rng.normal(0,noise,(n,2)),0,100)
        # Some benign quantized/slow sensors have repeated values.
        if rng.random()<.22: m = np.round(m*2)/2
        bad = np.zeros(n,dtype=bool)
        z = int(rng.integers(0,2)); start = int(rng.integers(20,45)); end = min(n,start+int(rng.integers(12,30)))
        if kind == 'spike':
            for j in rng.choice(np.arange(start,end),size=3,replace=False):
                m[j,z] += rng.choice([-1,1])*rng.uniform(2,14); bad[j]=True
        elif kind == 'stuck':
            m[start:end,z]=m[start-1,z]; bad[start:end]=True
        elif kind == 'drift':
            m[start:end,z] += rng.choice([-1,1])*rng.uniform(.12,.75)*np.arange(1,end-start+1); bad[start:end]=True
        elif kind == 'noise':
            m[start:end,z] += rng.normal(0,rng.uniform(.8,4.0),end-start); bad[start:end]=True
        m = np.clip(m,0,100)
        # Recovery transition can also be suspicious; label its first reading.
        if kind in ('stuck','drift','noise') and end<n: bad[end]=True
        rows=np.column_stack([m,rain,pump])
        for i in range(WINDOW-1,n,2):
            lo=i-WINDOW+1; label=int(bad[lo:i+1].any())
            x.append(make_features(rows[lo:i+1])); y.append(label); g.append(group)
            kinds.append(kind if label else 'normal')
    return np.asarray(x),np.asarray(y),np.asarray(g),np.asarray(kinds)


def split(groups,seed=123):
    ids=np.random.default_rng(seed).permutation(np.unique(groups))
    a,b=int(.70*len(ids)),int(.85*len(ids))
    return tuple(np.flatnonzero(np.isin(groups,p)) for p in (ids[:a],ids[a:b],ids[b:]))


def rule_score(x):
    # Simple interpretable baseline: abrupt step in either soil sensor.
    return np.max(x[:,2:4],axis=1)


def evaluate(y, pred):
    p,r,f,_=precision_recall_fscore_support(y,pred,average='binary',zero_division=0)
    tn,fp,fn,tp=confusion_matrix(y,pred,labels=[0,1]).ravel()
    return dict(precision=float(p), recall=float(r), f1=float(f),
                false_positive_rate=float(fp/max(1,tn+fp)),
                tn=int(tn),fp=int(fp),fn=int(fn),tp=int(tp))


def choose_threshold(scores,labels):
    # Optimize validation F1 only; break ties toward fewer false alarms.
    candidates=np.unique(np.quantile(scores,np.linspace(0,1,101)))
    return float(max(candidates,key=lambda t:(evaluate(labels,scores>=t)['f1'],t)))


def assess_window(model, threshold, rows):
    x=make_features(rows).reshape(1,-1)
    score=float(-model.score_samples(x)[0])
    return {'status':'SUSPECT' if score>=threshold else 'NOT_FLAGGED',
            'anomaly_score':score,'threshold':float(threshold),
            'source':'SYNTHETIC_SENSOR_EXPERIMENT','experimentally_validated':False}


def train(out=None):
    x,y,g,k=synthetic_data(); tr,va,te=split(g)
    # Fit only windows from entirely fault-free TRAIN episodes. No test labels
    # or validation examples enter model fitting.
    clean=tr[np.isin(g[tr]%6,[0,1])]
    model=IsolationForest(n_estimators=160,max_samples=256,random_state=42,n_jobs=2)
    model.fit(x[clean])
    scores={'step_rule':rule_score(x),'isolation_forest':-model.score_samples(x)}
    thresholds={name:choose_threshold(s[va],y[va]) for name,s in scores.items()}
    report={'source':'SYNTHETIC_SENSOR_EXPERIMENT','experimentally_validated':False,
            'scope':'two soil sensors; rain and pump context; window-level injection labels',
            'window_samples':WINDOW,'step_seconds':STEP_SECONDS,'features':list(FEATURES),
            'fit_normal_windows':int(len(clean)), 'thresholds':thresholds,'partitions':{}}
    for part,idx in [('train',tr),('validation',va),('test',te)]:
        p={'episodes':int(len(np.unique(g[idx]))),'windows':int(len(idx)), 'fault_windows':int(y[idx].sum()),'metrics':{}}
        for name,s in scores.items():
            pred=s[idx]>=thresholds[name]; met=evaluate(y[idx],pred)
            met['recall_by_fault']={f:float(pred[k[idx]==f].mean()) if np.any(k[idx]==f) else None for f in FAULTS}
            p['metrics'][name]=met
        report['partitions'][part]=p
    out=Path(out) if out is not None else Path(__file__).resolve().parent/'artifacts'
    out.mkdir(parents=True,exist_ok=True)
    joblib.dump({'model':model,'threshold':thresholds['isolation_forest'],'features':FEATURES,
                 'source':report['source'],'step_seconds':STEP_SECONDS,'window_samples':WINDOW},out/'anomaly.joblib')
    (out/'anomaly_metrics.json').write_text(json.dumps(report,indent=2)+'\n')
    print('AGROCORE | SYNTHETIC soil-sensor anomaly experiment')
    for name,p in report['partitions'].items():
        print(f"{name}: {p['episodes']} episodes, {p['windows']} windows, {p['fault_windows']} fault windows")
    print(f'Fit on {len(clean)} fault-free training windows. Thresholds selected on validation F1.')
    for name,m in report['partitions']['test']['metrics'].items():
        print(f"{name:18} precision={m['precision']:.4f} recall={m['recall']:.4f} F1={m['f1']:.4f} FPR={m['false_positive_rate']:.4f}")
        print('  Recall by fault:', ', '.join(f'{f}={v:.3f}' if v is not None else f'{f}=N/A' for f,v in m['recall_by_fault'].items()))
    print('Saved anomaly.joblib and anomaly_metrics.json. Advisory only; not field validated.')
    return report


if __name__=='__main__':
    train()
