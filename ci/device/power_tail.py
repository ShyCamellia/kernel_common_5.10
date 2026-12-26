#!/usr/bin/env python3
"""Opt-in read-only 10s baseline / 5s gesture / 20s recovery sampler.

Run on the device with Python 3. CSV goes to stdout, phase cues to stderr.
Pass --units only after checking both battery node units for this device.
Residency is not CPU busy time; battery power is not CPU power.
"""
import argparse
import csv
import os
from pathlib import Path
import statistics
import sys
import time


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def number(path):
    try:
        return int(read(path))
    except ValueError:
        return None


def states(policy):
    try:
        return {int(k): int(v) for k, v in
                (line.split() for line in read(policy / 'stats/time_in_state').splitlines())}
    except ValueError:
        return {}


def interval(old, new):
    if not old or old.keys() != new.keys():
        return None, None
    diff = {k: new[k] - old[k] for k in old}
    total = sum(diff.values())
    if min(diff.values()) < 0 or not total:
        return None, None
    return (round(sum(k*v for k, v in diff.items()) / total),
            round(100*diff[max(diff)] / total, 2))


def watts(status, current, voltage, units):
    if status != 'Discharging' or current is None or not voltage or not units:
        return None
    ma, mv = (current, voltage) if units == 'mA-mV' else (current/1000, voltage/1000)
    if not 2000 <= mv <= 10000 or abs(ma) > 30000:
        return None
    return round(abs(ma)*mv/1e6, 4)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--units', choices=['mA-mV', 'uA-uV'])
    args = cli.parse_args()
    bat = Path('/sys/class/power_supply/battery')
    policies = sorted(Path('/sys/devices/system/cpu/cpufreq').glob('policy[0-9]*'))
    writer = csv.writer(sys.stdout)
    fields = [f'{p.name}_{k}' for p in policies for k in ('mean_khz', 'top_pct')]
    writer.writerow(['kernel', 'elapsed_s', 'phase', 'status', 'current_raw',
                     'voltage_raw', 'temp_raw', 'battery_w', *fields])
    old = [{} for p in policies]
    start = time.monotonic()
    phase = None
    groups = {}
    while True:
        elapsed = time.monotonic() - start
        label = 'baseline' if elapsed < 10 else 'swipe' if elapsed < 15 else 'recovery'
        if label != phase:
            print(label, file=sys.stderr, flush=True)
            phase = label
        status = read(bat/'status')
        current, voltage, temp = [number(bat/k) for k in ('current_now','voltage_now','temp')]
        power = watts(status, current, voltage, args.units)
        if power is not None:
            window = label if elapsed < 15 else ('first_5s' if elapsed < 20 else 'last_15s')
            groups.setdefault(window, []).append(power)
        new = [states(p) for p in policies]
        values = [v for a,b in zip(old,new) for v in interval(a,b)]
        writer.writerow([os.uname().release, round(elapsed,3), label, status,
                         current, voltage, temp, power, *values])
        old = new
        if elapsed >= 35:
            break
        time.sleep(max(0, start + (int(elapsed*2)+1)/2 - time.monotonic()))
    for label, samples in groups.items():
        print(label, 'battery W median:', statistics.median(samples), 'n:', len(samples), file=sys.stderr)
    if not groups:
        print('Battery power unavailable; do not infer watts from frequency.', file=sys.stderr)


if __name__ == '__main__':
    main()
