from __future__ import annotations
from dataclasses import dataclass
from bisect import bisect_left
from datetime import datetime,timedelta
from typing import Any,Mapping
from csts.core.time import parse_time
from .policy import STRICT, assess_record, record_key

@dataclass(frozen=True)
class TemporalWindow:
    start: datetime; end: datetime; records: tuple[Mapping[str,Any],...]
    coverage_available: bool = False

    @property
    def observed_zero(self) -> bool:
        return self.coverage_available and not self.records

def _ordered(records, time_field, policy=STRICT):
    decisions = (assess_record(record, time_field, policy) for record in records)
    return sorted(
        ((d.timestamp, d.record) for d in decisions if d.eligible),
        key=lambda item: (item[0], record_key(item[1])),
    )

def sliding_windows(records, *, length, stride, start=None, end=None,
                    time_field="event_time", policy=STRICT, include_empty=True,
                    include_partial=True, coverage_available=False, max_windows=100_000):
    if length <= timedelta(0) or stride <= timedelta(0) or max_windows < 1:
        raise ValueError("length, stride and max_windows must be positive")
    left, right = parse_time(start), parse_time(end)
    if left is not None and right is not None and left >= right:
        raise ValueError("recording start must precede end")
    items = [(stamp, row) for stamp, row in _ordered(records, time_field, policy)
             if (left is None or left <= stamp) and (right is None or stamp < right)]
    if not items and (left is None or right is None):
        return []
    left = left if left is not None else items[0][0]
    right = right if right is not None else items[-1][0] + timedelta(microseconds=1)
    count = (right - left - timedelta(microseconds=1)) // stride + 1
    if count > max_windows:
        raise ValueError(f"recording interval would generate {count} windows (limit {max_windows})")
    stamps = [stamp for stamp, _ in items]
    windows = []
    for index in range(count):
        cursor = left + index * stride
        if not include_partial and right - cursor < length:
            break
        stop = cursor + min(length, right - cursor)
        first, last = bisect_left(stamps, cursor), bisect_left(stamps, stop)
        if include_empty or first != last:
            windows.append(TemporalWindow(cursor, stop, tuple(row for _, row in items[first:last]),
                                          coverage_available))
    return windows

def tumbling_windows(records, *, length, **options):
    return sliding_windows(records, length=length, stride=length, **options)
