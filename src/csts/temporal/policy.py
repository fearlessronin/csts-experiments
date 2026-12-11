"""Explicit timestamp eligibility and half-open temporal selection."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
import json
from typing import Mapping

from csts.core.time import parse_time
from csts.core.timestamp_quality import TimestampQuality, assess_timestamp


@dataclass(frozen=True)
class TemporalPolicy:
    identifier: str = "strict"
    allowed: frozenset[TimestampQuality] = frozenset({TimestampQuality.PLAUSIBLE})
    version: str = "1"

    @classmethod
    def permissive(cls, *qualities: TimestampQuality):
        return cls("permissive", frozenset(qualities) | {TimestampQuality.PLAUSIBLE})

    @classmethod
    def audit(cls):
        return cls("audit")


STRICT = TemporalPolicy()


@dataclass(frozen=True)
class Eligibility:
    record: Mapping
    timestamp: datetime | None
    quality: TimestampQuality
    reason: str | None

    @property
    def eligible(self):
        return self.reason is None


def assess_record(record, time_field="event_time", policy=STRICT):
    value = record.get(time_field)
    source = value.isoformat() if isinstance(value, datetime) else value
    quality = assess_timestamp(source, source).quality
    declared_value = record.get("timestamp_quality")
    if time_field == "event_time" and declared_value is None:
        payload = record.get("attrs_json") or record.get("value_json")
        if payload:
            decoded = json.loads(payload)
            if isinstance(decoded, dict):
                declared_value = decoded.get("timestamp_quality")
    if time_field == "event_time" and declared_value is not None:
        declared = TimestampQuality(declared_value)
        if quality == TimestampQuality.PLAUSIBLE or declared != TimestampQuality.PLAUSIBLE:
            quality = declared
    try:
        stamp = parse_time(value)
    except (ValueError, OverflowError, TypeError, AttributeError):
        stamp = None
    reason = None
    if stamp is None or quality not in policy.allowed:
        reason = quality.value if quality != TimestampQuality.PLAUSIBLE else "UNPARSEABLE"
    return Eligibility(record, stamp, quality, reason)


def bounds(start, end):
    left, right = parse_time(start), parse_time(end)
    if left is None or right is None or left >= right:
        raise ValueError("temporal bounds require start < end")
    return left, right


def audit_records(records, *, start, end, time_field="event_time", policy=STRICT):
    """Return one decision per input record, retaining the original evidence."""
    left, right = bounds(start, end)
    decisions = []
    for record in records:
        decision = assess_record(record, time_field, policy)
        if decision.eligible and not left <= decision.timestamp < right:
            decision = Eligibility(record, decision.timestamp, decision.quality, "OUTSIDE_INTERVAL")
        decisions.append(decision)
    return decisions


def diagnostics(decisions, windows, *, start, end, policy=STRICT):
    left, right = bounds(start, end)
    return {
        "input_record_count": len(decisions),
        "temporally_eligible_count": sum(d.eligible for d in decisions),
        "excluded_by_reason": dict(Counter(d.reason for d in decisions if not d.eligible)),
        "timestamp_quality_distribution": dict(Counter(d.quality for d in decisions)),
        "number_of_windows": len(windows),
        "number_of_empty_windows": sum(not w.records for w in windows),
        "recording_interval": [left.isoformat(), right.isoformat()],
        "temporal_policy_identifier": policy.identifier,
        "temporal_policy_version": policy.version,
    }


def record_key(record):
    return str(record.get("observation_id") or record.get("relation_id") or record.get("entity_id") or "")
