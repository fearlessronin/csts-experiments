from __future__ import annotations
from .policy import STRICT, assess_record, bounds
from .windows import _ordered

def select_records(records, *, start, end, time_field="event_time", policy=STRICT):
    """Select points, or overlaps of explicit half-open validity intervals."""
    left, right = bounds(start, end)
    interval_fields = {"validity": ("valid_from", "valid_to"),
                       "observation_interval": ("observation_start", "observation_end")}
    if time_field in interval_fields:
        start_field, end_field = interval_fields[time_field]
        selected = []
        for stamp, row in _ordered(records, start_field, policy):
            end_decision = assess_record(row, end_field, policy)
            open_end = time_field == "validity" and end_decision.quality == "MISSING"
            if stamp < right and (open_end or
                                  (end_decision.eligible and end_decision.timestamp > max(stamp, left))):
                selected.append(row)
        return selected
    return [row for stamp, row in _ordered(records, time_field, policy) if left <= stamp < right]


def entity_history(entity_id, records, *, start, end, time_field="event_time", policy=STRICT):
    relevant = (r for r in records if entity_id in
                {r.get("entity_id"), r.get("subject_id"), r.get("src_id"), r.get("dst_id")})
    return select_records(relevant, start=start, end=end, time_field=time_field, policy=policy)


def interaction_history(src_id, dst_id, relation_type, relations, *, start, end,
                        time_field="event_time", policy=STRICT):
    relevant = (r for r in relations if r.get("src_id") == src_id
                and r.get("dst_id") == dst_id and r.get("rel_type") == relation_type)
    return select_records(relevant, start=start, end=end, time_field=time_field, policy=policy)
