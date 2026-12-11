"""Deterministic scopes and temporal adjacency over learning objects."""
from dataclasses import asdict
from collections import defaultdict
import math
import json

from csts.ids import canonical_id
from csts.temporal.policy import bounds
from .objects import InteractionState, MotifState, SubgraphState, validate_behavior_metadata


def support(obj):
    return bounds(obj.temporal_support.start_time, obj.temporal_support.end_time)


def scope_key(obj):
    meta = obj.trace_metadata
    validate_behavior_metadata(obj.summaries)
    dataset = obj.summaries.get("dataset")
    snapshot = obj.summaries.get("snapshot")
    if ((meta.dataset and dataset and meta.dataset != dataset)
            or (meta.snapshot and snapshot and meta.snapshot != snapshot)):
        raise ValueError("trace metadata conflicts with canonical state scope")
    if meta.mode not in {"fixed_grid", "irregular"}:
        raise ValueError("unknown trace mode")
    if meta.coverage not in {"unknown", "observed", "observed_empty"}:
        raise ValueError("unknown observation coverage")
    for value in (meta.window_seconds, meta.stride_seconds):
        if value is not None and (not math.isfinite(value) or value <= 0):
            raise ValueError("window length and stride must be finite and positive")
    if meta.mode == "fixed_grid":
        if meta.stride_seconds is None or meta.window_seconds is None:
            raise ValueError("fixed-grid traces require a window length and stride")
        start, end = support(obj)
        if (end - start).total_seconds() > meta.window_seconds:
            raise ValueError("state support exceeds the fixed-grid window length")
    elif meta.stride_seconds is not None:
        raise ValueError("stride requires fixed-grid mode")
    detail = ()
    if isinstance(obj, InteractionState):
        detail = (obj.src_id, obj.dst_id, obj.relation_type)
    elif isinstance(obj, MotifState):
        detail = (obj.motif_type, obj.summaries.get("mechanism"), obj.summaries.get("recipient_id"),
                  obj.summaries.get("other_domain_relations"))
    elif isinstance(obj, SubgraphState):
        detail = (obj.hop_depth,)
    return {
        "dataset": meta.dataset or dataset, "snapshot": meta.snapshot or snapshot,
        "focal_id": obj.focal_id, "object_type": type(obj).__name__,
        "object_detail": detail, "construction_policy": obj.construction_policy,
        "construction_version": obj.construction_version,
        "mode": meta.mode, "window_seconds": meta.window_seconds,
        "stride_seconds": meta.stride_seconds,
        "recording_segment": meta.recording_segment or obj.summaries.get("recording_segment"),
        "temporal_policy": meta.temporal_policy or obj.summaries.get("temporal_policy"),
        "trust_policy_id": obj.summaries.get("trust_policy_id"),
        "organization_mailboxes": obj.summaries.get("organization_mailboxes"),
    }


def state_record(obj):
    validate_behavior_metadata(obj.summaries)
    return {"object_type": type(obj).__name__, **asdict(obj)}


def _quality(obj):
    return {"coverage": obj.trace_metadata.coverage, "observability": dict(obj.observability_summary),
            "timestamp_quality": obj.summaries.get("timestamp_quality")}


def _trace(scope, objects):
    ordered = sorted(objects, key=lambda obj: (*support(obj), obj.object_id))
    states = [state_record(obj) for obj in ordered]
    adjacency = []
    for left, right in zip(ordered, ordered[1:]):
        start, end = support(left)
        next_start, next_end = support(right)
        elapsed = (next_start - start).total_seconds()
        gap = max(0, (next_start - end).total_seconds())
        overlap = max(0, (min(end, next_end) - next_start).total_seconds())
        stride = scope["stride_seconds"]
        off_grid = stride is not None and not math.isclose(elapsed, stride, abs_tol=1e-6, rel_tol=0)
        known = all(obj.trace_metadata.coverage != "unknown" for obj in (left, right))
        simultaneous = elapsed == 0
        status = ("simultaneous" if simultaneous else "gap" if gap else
                  "stride_discontinuity" if off_grid else "overlap" if overlap
                  else "contiguous" if known else "coverage_unknown")
        adjacency.append({
            "from": left.object_id, "to": right.object_id, "scope": scope,
            "source_support": [start.isoformat(), end.isoformat()],
            "target_support": [next_start.isoformat(), next_end.isoformat()],
            "elapsed_seconds": elapsed, "expected_stride_seconds": stride,
            "gap_seconds": gap, "overlap_seconds": overlap, "continuity": status,
            "stride_discontinuity": off_grid,
            "eligible_for_contiguous_analysis": known and not gap and not off_grid and not simultaneous,
            "recording_segment": scope["recording_segment"],
            "source_quality": _quality(left), "target_quality": _quality(right),
        })
    trace_id = canonical_id("temporal_trace", schema="1", scope_token=_token(scope),
                            state_token=_token([state["object_id"] for state in states]))
    return {"schema_version": "1", "trace_id": trace_id, "scope": scope,
            "length": len(states), "states": states, "adjacency": adjacency,
            "transitions": [item for item in adjacency if item["eligible_for_contiguous_analysis"]]}


def _token(value):
    from hashlib import sha256

    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def to_temporal_traces(objects):
    groups = defaultdict(list)
    scopes = {}
    identities = {}
    for obj in objects:
        scope = scope_key(obj)
        key = _token(scope)
        identity = (key, obj.object_id)
        if identity in identities:
            if identities[identity] != obj:
                raise ValueError(f"conflicting duplicate state {obj.object_id}")
            continue
        identities[identity] = obj
        scopes[key] = scope
        groups[key].append(obj)
    return [_trace(scopes[key], groups[key]) for key in sorted(groups)]


def to_temporal_trace(objects):
    traces = to_temporal_traces(objects)
    if len(traces) > 1:
        raise ValueError("incompatible trajectory scopes; use to_temporal_traces")
    return traces[0] if traces else _trace({}, ())
