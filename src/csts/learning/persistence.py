"""Versioned canonical JSON persistence for learning objects and traces."""
from dataclasses import fields
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .objects import EntityState, InteractionState, MotifState, SubgraphState, TemporalSupport, TraceMetadata
from .trajectories import scope_key, state_record, support, to_temporal_traces
from .serialization import decode, encode

_TYPES = {cls.__name__: cls for cls in (EntityState, InteractionState, MotifState, SubgraphState)}


def _json(value):
    return json.dumps(encode(value), sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + "\n"


def _read_state(record):
    data = dict(record)
    cls = _TYPES.get(data.pop("object_type", None))
    if cls is None or set(data) != {item.name for item in fields(cls)}:
        raise ValueError("invalid persisted learning-object type or fields")
    data["temporal_support"] = TemporalSupport(**data["temporal_support"])
    metadata = dict(data.pop("trace_metadata"))
    metadata["source_artifact_refs"] = tuple(metadata["source_artifact_refs"])
    data["trace_metadata"] = TraceMetadata(**metadata)
    for key in ("entity_ids", "relation_ids", "provenance_references"):
        data[key] = tuple(data[key])
    obj = cls(**data)
    scope_key(obj)
    support(obj)
    return obj


def _package(objects):
    traces = to_temporal_traces(objects)
    states = [state for trace in traces for state in trace["states"]]
    references = sorted({ref for state in states for ref in state["trace_metadata"]["source_artifact_refs"]})
    return {"schema_version": "1", "state_count": len(states), "trace_count": len(traces),
            "source_artifact_refs": references, "traces": traces}


def write_learning_objects(path, objects):
    """Atomically write states and their derived traces in one reproducible package."""
    path = Path(path)
    content = _json(_package(objects))
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                prefix=f".{path.name}.", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return path


def read_learning_objects(path):
    """Load states and validated trace records. Reject stale adjacency or metadata."""
    package = decode(json.loads(Path(path).read_text(encoding="utf-8")))
    if package.get("schema_version") != "1":
        raise ValueError("unsupported learning-object package schema")
    objects = [_read_state(record) for trace in package["traces"] for record in trace["states"]]
    if _json(_package(objects)) != _json(package):
        raise ValueError("persisted states, traces or counts are inconsistent")
    return objects, package["traces"]
