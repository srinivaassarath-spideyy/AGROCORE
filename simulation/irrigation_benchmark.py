"""Reproducible comparative bench simulation. No hardware or network access."""
from collections import defaultdict
import csv
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'simulation' / 'results'
CONTROLLERS = ('v1_rule', 'v2_policy')
STRING_FIELDS = {'scenario', 'controller', 'reason'}
INTEGER_FIELDS = {'time_s', 'tank_valid', 'soil_valid', 'pump_requested'}


def simulate():
    """Compile and execute the actual C++ controller with an illustrative plant."""
    compiler = shutil.which('c++')
    if not compiler:
        raise RuntimeError('C++ compiler not found. Install command line developer tools.')
    with tempfile.TemporaryDirectory(prefix='agrocore-twin-') as temp:
        exe = Path(temp) / 'irrigation_twin'
        subprocess.run([compiler, '-std=c++11', '-Wall', '-Wextra', '-Werror', '-O2',
                        str(ROOT / 'simulation/irrigation_twin.cpp'), '-o', str(exe)],
                       check=True, timeout=120)
        result = subprocess.run([str(exe)], check=True, capture_output=True,
                                text=True, timeout=30)
    rows = []
    for row in csv.DictReader(io.StringIO(result.stdout)):
        rows.append({key: value if key in STRING_FIELDS else
                     int(value) if key in INTEGER_FIELDS else float(value)
                     for key, value in row.items()})
    if not rows:
        raise RuntimeError('Empty simulator output')
    return rows


def summarize(rows):
    """Summarize one complete chronological run; time step is one second."""
    if not rows or [r['time_s'] for r in rows] != list(range(len(rows))):
        raise ValueError('Expected nonempty contiguous one-second trace')
    if len({(r['scenario'], r['controller']) for r in rows}) != 1:
        raise ValueError('Mixed runs')
    pump_seconds = starts = streak = longest = wet_seconds = unsafe_seconds = 0
    dry_zone_seconds = timeout_seconds = 0
    water = 0.0
    was_on = False
    for r in rows:
        on = bool(r['pump_requested'])
        if on:
            pump_seconds += 1
            starts += int(not was_on)
            streak += 1
            longest = max(longest, streak)
            wet_seconds += int(max(r['zone1_true'], r['zone2_true']) >= 50)
            unsafe_seconds += int(r['rain_true'] >= 20 or r['tank_liters'] <= 2
                                  or not r['tank_valid'] or not r['soil_valid']
                                  or r['sample_age_seconds'] >= 3)
        else:
            streak = 0
        was_on = on
        dry_zone_seconds += sum(r[k] < 30 for k in ('zone1_true', 'zone2_true'))
        timeout_seconds += int(r['reason'] == 'RUNTIME_LIMIT_LATCHED')
        water += r['simulated_water_liters']
    return dict(scenario=rows[0]['scenario'], controller=rows[0]['controller'],
                observation_seconds=len(rows), pump_request_seconds=pump_seconds,
                pump_starts=starts, longest_request_seconds=longest,
                simulated_water_liters=round(water, 6),
                wet_zone_request_seconds=wet_seconds,
                unsafe_request_seconds=unsafe_seconds,
                dry_zone_seconds=dry_zone_seconds,
                timeout_latched_seconds=timeout_seconds,
                final_zone1_index=rows[-1]['next_zone1_true'],
                final_zone2_index=rows[-1]['next_zone2_true'],
                final_tank_liters=rows[-1]['next_tank_liters'])


def benchmark(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r['scenario'], r['controller'])].append(r)
    runs = [summarize(group) for group in groups.values()]
    scenarios = sorted({r['scenario'] for r in runs})
    if set(groups) != {(s,c) for s in scenarios for c in CONTROLLERS}:
        raise ValueError('Unpaired scenarios')
    for s in scenarios:
        a,b = (groups[(s,c)] for c in CONTROLLERS)
        if len(a) != len(b) or any(a[0][k] != b[0][k] for k in
                                   ('zone1_true','zone2_true','tank_liters')):
            raise ValueError('Unmatched initial conditions')
    aggregate = {}
    for c in CONTROLLERS:
        selected = [r for r in runs if r['controller'] == c]
        aggregate[c] = {k: sum(r[k] for r in selected) for k in
                        ('observation_seconds', 'pump_request_seconds', 'pump_starts',
                         'simulated_water_liters', 'wet_zone_request_seconds',
                         'unsafe_request_seconds', 'dry_zone_seconds', 'timeout_latched_seconds')}
        aggregate[c]['simulated_water_liters'] = round(aggregate[c]['simulated_water_liters'],6)
        aggregate[c]['longest_request_seconds'] = max(r['longest_request_seconds'] for r in selected)
    return {'source':'SYNTHETIC_BENCH_SIMULATION', 'experimentally_validated':False,
            'advisory_only':True, 'sample_interval_seconds':1,
            'tank_capacity_liters_assumed':10, 'pump_flow_lpm_assumed':3,
            'scenario_count':len(scenarios), 'trace_rows':len(rows),
            'v2_timeout_acknowledgement':'none during simulated runs',
            'ml_used_for_control':False,
            'aggregate':aggregate, 'runs':runs,
            'limitations':['Illustrative moisture-index response, not calibrated soil physics.',
                           'Shared pump supplies both zones; no independent zone control.',
                           'Simulated water is not measured savings; reduced watering may increase dry-zone exposure.',
                           'Unsafe requests count specified simulated hazards at step start, not all hardware hazards.',
                           'An ON request is not proof of actual pump flow. Timing/network/electrical faults not fully modeled.',
                           'Scenario mix is a stress-test suite, not a representative farm workload.']}


def write_csv(path, rows):
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    rows = simulate()
    report = benchmark(rows)
    RESULTS.mkdir(parents=True, exist_ok=True)
    write_csv(RESULTS / 'irrigation_trace.csv', rows)
    write_csv(RESULTS / 'controller_comparison.csv', report['runs'])
    (RESULTS / 'controller_benchmark.json').write_text(json.dumps(report, indent=2)+'\n')
    print('AGROCORE | SYNTHETIC shared-pump bench digital twin')
    print(f"{report['scenario_count']} paired scenarios, {len(rows)} one-second trace records")
    for c, metrics in report['aggregate'].items():
        print(c)
        for key, value in metrics.items():
            print(f'  {key}: {value}')
    print('Results saved to simulation/results/')
    print('Not field validated. No hardware accessed. No measured water savings claimed.')


if __name__ == '__main__':
    main()
