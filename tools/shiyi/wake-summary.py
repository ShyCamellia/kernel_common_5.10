#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Summarize a single-TID wake-trace.sh recording from stdin."""
import collections
import math
import re
import sys
from decimal import Decimal

paths = {1: 'rvh_select', 2: 'rvh_eas', 3: 'eas', 4: 'idle_sibling', 5: 'idlest'}
events = re.compile(r'\[(\d+)\].*?\s(\d+\.\d+): (sched_wakeup_select|sched_wakeup|sched_switch): (.*)')
counts = collections.Counter()
latencies = collections.defaultdict(list)
changed = collections.Counter()
choice = wake = tid = None
for line in sys.stdin:
    size = re.search(r'entries-in-buffer/entries-written:\s*(\d+)/(\d+)', line)
    if size and int(size[1]) != int(size[2]):
        sys.exit('Trace overflow: discard and record a shorter sample')
    match = events.search(line)
    if not match:
        continue
    cpu, stamp, event, data = match.groups()
    fields = dict(re.findall(r'\b(\w+)=(-?\d+)', data))
    pid = fields['next_pid' if event == 'sched_switch' else 'pid']
    if tid is not None and tid != pid:
        sys.exit('Expected a single filtered TID')
    tid = pid
    if event == 'sched_wakeup_select':
        choice = paths[int(fields['path'])], int(fields['target_cpu'])
        counts[choice[0]] += 1
        wake = None
    elif event == 'sched_wakeup':
        wake = Decimal(stamp) if choice else None
    else:
        if wake is not None:
            path, target = choice
            elapsed = int((Decimal(stamp) - wake) * 1000000)
            if elapsed < 0:
                sys.exit('Non-monotonic trace clock')
            latencies[path].append(elapsed)
            changed[path] += int(cpu) != target
        choice = wake = None
if not counts:
    sys.exit('No fair wakeup selections observed; check event, workload and TID')
print('tid path choices share paired target_mismatch p50_us p95_us p99_us')
for path, count in counts.most_common():
    times = sorted(latencies[path])
    pct = [times[math.ceil(len(times) * q / 100) - 1] if times else '-' for q in (50, 95, 99)]
    print(tid, path, count, f'{count/sum(counts.values()):.1%}', len(times), changed[path], *pct)
