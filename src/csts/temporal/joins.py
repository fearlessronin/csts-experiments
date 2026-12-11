from __future__ import annotations
from datetime import timedelta
from bisect import bisect_left, bisect_right
from collections import defaultdict
from .policy import STRICT
from .windows import _ordered

def _join(left, right, *, tolerance, left_key, right_key, time_field, policy, backward):
    if tolerance < timedelta(0):
        raise ValueError("join tolerance must be non-negative")
    groups = defaultdict(list)
    for stamp, row in _ordered(right, time_field, policy):
        if row.get(right_key) is not None:
            groups[row[right_key]].append((stamp, row))
    stamps = {key: [stamp for stamp, _ in group] for key, group in groups.items()}
    pairs = []
    for stamp, row in _ordered(left, time_field, policy):
        key = row.get(left_key)
        if key not in groups:
            continue
        times = stamps[key]
        last = bisect_right(times, stamp if backward else stamp + tolerance)
        if backward:
            if last and stamp - times[last - 1] <= tolerance:
                pairs.append((row, groups[key][last - 1][1]))
        else:
            first = bisect_left(times, stamp - tolerance)
            pairs.extend((row, match) for _, match in groups[key][first:last])
    return pairs


def temporal_join(left, right, *, tolerance, left_key="subject_id", right_key="subject_id",
                  time_field="event_time", policy=STRICT):
    return _join(left, right, tolerance=tolerance, left_key=left_key, right_key=right_key,
                 time_field=time_field, policy=policy, backward=False)


def backward_asof_join(left, right, *, tolerance, left_key="subject_id", right_key="subject_id",
                       time_field="event_time", policy=STRICT):
    """Match the latest eligible right point at or before each left point."""
    return _join(left, right, tolerance=tolerance, left_key=left_key, right_key=right_key,
                 time_field=time_field, policy=policy, backward=True)
