"""Estimate water use from reported pump telemetry; never actuate hardware.

Timestamps are backend receipt times, not necessarily sensor acquisition times.
Only sufficiently close, same-state endpoints are used for duration estimates.
All estimates assume a constant calibrated pump rate, and a linear tank-volume
calibration when capacity is supplied. Neither assumption is field validated.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import argparse
import json
import math
from pathlib import Path


def number(value, name, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{name} must be numeric')
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError(f'{name} must be finite') from exc
    if not math.isfinite(value):
        raise ValueError(f'{name} must be finite')
    if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        raise ValueError(f'{name} outside supported range')
    return value


@dataclass(frozen=True)
class WaterConfig:
    flow_lpm: float | None = None
    capacity_liters: float | None = None
    reserve_percent: float = 20.0
    max_gap_seconds: float = 15.0

    def __post_init__(self):
        for name in ('flow_lpm', 'capacity_liters', 'max_gap_seconds'):
            value = getattr(self, name)
            if value is None and name != 'max_gap_seconds':
                continue
            if number(value, name) <= 0:
                raise ValueError(f'{name} must be positive')
        number(self.reserve_percent, 'reserve_percent', 0, 100)


def parse_record(record):
    if not isinstance(record, dict):
        raise ValueError('Each record must be an object')
    stamp = record.get('timestamp')
    if not isinstance(stamp, str):
        raise ValueError('Timestamp must be an ISO-8601 string with timezone')
    try:
        time = datetime.fromisoformat(stamp)
        if time.utcoffset() is None:
            raise ValueError('Timezone required')
        time = time.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError('Timestamp must be an ISO-8601 string with timezone') from exc
    pump = record.get('pump')
    if type(pump) is not bool:
        raise ValueError('Pump state must be a boolean')
    level = number(record.get('tank_level'), 'tank_level', -1, 100)
    if level < 0 and level != -1:
        raise ValueError('Tank sensor error sentinel must be -1')
    return time, pump, level


def analyze_water(records, config=None):
    """Analyze ordered records from a single device/session, no extrapolation.

    Adjacent samples with different states have unknown switch timing. Long
    gaps are entirely unknown. Even equal endpoints can hide unobserved state
    changes, so the result is an estimate, not a measured total or strict bound.
    """
    config = config if config is not None else WaterConfig()
    if not isinstance(config, WaterConfig):
        raise ValueError('config must be a WaterConfig')
    rows = [parse_record(r) for r in records]
    on = off = transitions = gaps = 0.0
    for a, b in zip(rows, rows[1:]):
        seconds = (b[0] - a[0]).total_seconds()
        if seconds <= 0:
            raise ValueError('Timestamps must be strictly increasing')
        if seconds >= config.max_gap_seconds:
            gaps += seconds
        elif a[1] != b[1]:
            transitions += seconds
        elif a[1]:
            on += seconds
        else:
            off += seconds
    duration = on + off + transitions + gaps
    classified = on + off
    last_level = rows[-1][2] if rows and rows[-1][2] >= 0 else None
    remaining = above_reserve = minutes = None
    if last_level is not None and config.capacity_liters is not None:
        remaining = config.capacity_liters * (last_level / 100.0)
        above_reserve = config.capacity_liters * (max(0.0, last_level - config.reserve_percent) / 100.0)
        if config.flow_lpm is not None:
            minutes = above_reserve / config.flow_lpm
    estimated = None
    # No data or no classified intervals is not evidence of zero use.
    if config.flow_lpm is not None and classified > 0:
        estimated = config.flow_lpm * (on / 60.0)
    result = {
        'advisory_only': True,
        'measurement_type': 'MODEL_BASED_ESTIMATE_NOT_MEASURED',
        'sample_count': len(rows),
        'first_received_at': rows[0][0].isoformat() if rows else None,
        'last_received_at': rows[-1][0].isoformat() if rows else None,
        'observed_span_seconds': duration,
        'estimated_pump_on_seconds': on,
        'estimated_pump_off_seconds': off,
        'unknown_transition_seconds': transitions,
        'unknown_gap_seconds': gaps,
        'classified_coverage_fraction': classified / duration if duration else None,
        'estimated_liters_from_classified_intervals': estimated,
        'flow_lpm_assumption': config.flow_lpm,
        'capacity_liters_assumption': config.capacity_liters,
        'max_gap_seconds_exclusive': config.max_gap_seconds,
        'last_reported_tank_percent': last_level,
        'reserve_percent': config.reserve_percent,
        'estimated_tank_liters': remaining,
        'estimated_liters_above_reserve': above_reserve,
        'continuous_pump_minutes_to_reserve_at_last_sample': minutes,
        'net_tank_change_index_points': (rows[-1][2] - rows[0][2]) if len(rows) >= 2 and rows[-1][2] >= 0 and rows[0][2] >= 0 else None,
        'notes': [
            'Receipt timestamps and reported pump state are not physical flow measurements.',
            'Same-state endpoints assume no hidden switches; transitions and long gaps are excluded.',
            'Volume estimates require calibrated flow; tank volume assumes a linear level-to-volume relationship.',
            'Time to reserve is conditional on continuous nominal pumping, no inflow and the last reported level, not a live countdown or safety command.',
            'Net tank level change is not water consumption; refills, leakage and sensor error can affect it.',
        ],
    }
    # Avoid passing overflowed configuration-derived estimates to JSON clients.
    for key, value in result.items():
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f'{key} is not representable; check calibration')
    return result


def demo_records():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    # Synthetic observations include uncertain transitions and a long gap.
    return [dict(timestamp=(start + timedelta(seconds=seconds)).isoformat(), pump=pump, tank_level=level)
            for seconds, pump, level in [(0, False, 80), (5, False, 80),
                (10, True, 80), (15, True, 79.75), (20, True, 79.5),
                (25, False, 79.5), (60, False, 79.5), (65, False, 79.5)]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--history-json', type=Path, help='Single-session /api/history JSON export; omit for synthetic demo')
    parser.add_argument('--flow-lpm', type=float, help='Calibrated pump flow, liters/minute')
    parser.add_argument('--capacity-liters', type=float, help='Calibrated reservoir capacity, liters, with linear volume assumption')
    args = parser.parse_args()
    if args.history_json:
        payload = json.loads(args.history_json.read_text())
        records = payload['data'] if isinstance(payload, dict) else payload
        config = WaterConfig(args.flow_lpm, args.capacity_liters)
        label = 'USER-SUPPLIED TELEMETRY | estimates only'
    else:
        records = demo_records()
        config = WaterConfig(args.flow_lpm if args.flow_lpm is not None else 3.0,
                             args.capacity_liters if args.capacity_liters is not None else 10.0)
        label = 'SYNTHETIC DEMO | illustrative, uncalibrated assumptions'
    print('AGROCORE | ' + label)
    print(json.dumps(analyze_water(records, config), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
