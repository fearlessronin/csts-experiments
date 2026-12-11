import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from csts.learning import (EntityState, MotifState, TemporalSupport, TraceMetadata, to_graph,
                           to_sequence, to_tabular, to_temporal_trace, to_temporal_traces)
from csts.learning.serialization import decode
from csts.storage import read_learning_objects, write_learning_objects

START = datetime(2024, 1, 1, tzinfo=timezone.utc)


def state(identifier, hour=0, *, focal="sender", dataset="email", snapshot="v1", segment="a",
          policy="sender", coverage="observed", length=1, stride=None, cls=EntityState):
    start = START + timedelta(hours=hour)
    return cls(identifier, focal, ("node",), ("edge",),
               TemporalSupport(start.isoformat(), (start + timedelta(hours=length)).isoformat()),
               {"timestamp_quality": {"PLAUSIBLE": 1}}, ("p",), {"OBSERVED": 1}, policy,
               trace_metadata=TraceMetadata(dataset, snapshot, segment,
                                            "fixed_grid" if stride else "irregular",
                                            length*3600, stride*3600 if stride else None,
                                            coverage, "strict/1", ("artifact:1",)))


def test_trace_grouping_prevents_incompatible_adjacency():
    rows = [state("B", 1), state("C", focal="other"), state("A"),
            state("D", snapshot="v2"), state("E", policy="other"),
            state("F", segment="disconnected"), state("G", cls=MotifState)]
    with pytest.raises(ValueError, match="incompatible"):
        to_temporal_trace(rows)
    traces = to_temporal_traces(rows)
    assert len(traces) == 6
    assert [item["length"] for item in traces].count(2) == 1
    assert [(a["from"], a["to"]) for t in traces for a in t["adjacency"]] == [("A", "B")]
    assert traces == to_temporal_traces(reversed(rows))


def test_grid_gap_overlap_unknown_and_observed_empty():
    a, b, c = (state("a", length=2, stride=1),
               state("b", 1, length=2, stride=1, coverage="observed_empty"),
               state("c", 4, length=2, stride=1))
    trace = to_temporal_trace([c, a, b, b])
    first, second = trace["adjacency"]
    assert (first["elapsed_seconds"], first["overlap_seconds"], first["continuity"]) == (3600, 3600, "overlap")
    assert first["target_quality"]["coverage"] == "observed_empty"
    assert (second["gap_seconds"], second["continuity"]) == (3600, "gap")
    assert second["stride_discontinuity"]
    assert trace["transitions"] == [first]
    unknown = to_temporal_trace([state("a"), state("b", 1, coverage="unknown")])
    assert unknown["adjacency"][0]["continuity"] == "coverage_unknown"
    assert not unknown["transitions"]
    with pytest.raises(ValueError, match="duplicate"):
        to_temporal_trace([a, replace(a, entity_ids=("different",))])


def test_utc_sequence_and_irregular_elapsed():
    a = state("a")
    b = state("b", 2.5)
    a = replace(a, temporal_support=TemporalSupport("2023-12-31T19:00:00-05:00",
                                                   "2023-12-31T20:00:00-05:00"))
    assert [row["object_id"] for row in to_sequence([b, a])] == ["a", "b"]
    pair, = to_temporal_trace([b, a])["adjacency"]
    assert pair["elapsed_seconds"] == 9000 and pair["expected_stride_seconds"] is None


def test_graph_resolves_endpoints_and_lineage():
    obj = state("a")
    reference = to_graph([obj])["edges"][0]
    assert reference["canonical_table"] == "edges" and reference["snapshot"] == "v1"
    nodes = [{"entity_id": key, "entity_type": "Mailbox"} for key in ("node", "peer")]
    edges = [{"relation_id": "edge", "src_id": "node", "dst_id": "peer",
              "rel_type": "COMMUNICATES_WITH", "event_time": START.isoformat(), "provenance_id": "p"}]
    graph = to_graph([obj], entities=nodes, relations=edges)
    assert {node["id"] for node in graph["nodes"]} == {"node", "peer"}
    assert graph["edges"][0]["provenance_id"] == "p"
    assert graph["edges"][0]["rel_type"] == "COMMUNICATES_WITH"
    with pytest.raises(ValueError, match="unresolved"):
        to_graph([obj], relations=[])


@pytest.mark.parametrize("field", ["attack-label", "modelOrigin", "phishing_classification", "attack_outcome"])
def test_nested_annotation_exclusion(field):
    with pytest.raises(ValueError, match="evaluation field"):
        replace(state("a"), summaries={"metadata": [{field: "external"}]})


def test_tabular_and_persisted_nested_round_trip(tmp_path):
    a = replace(state("a"), summaries={"mechanisms": {"spf": {"pass": 1}},
                                      "joint": [{"values": ("pass", None), "mask": (True, False)}],
                                      "fanout_histogram": {2: 1}, "scalar": 1})
    b = state("b", 1)
    row, = to_tabular([a])
    assert row["scalar"] == 1
    assert decode(json.loads(row["state_json"]))["summaries"] == a.summaries
    path = write_learning_objects(tmp_path / "states.json", [b, a])
    original = path.read_bytes()
    assert write_learning_objects(path, [a, b]).read_bytes() == original
    loaded, traces = read_learning_objects(path)
    assert loaded == [a, b] and traces == to_temporal_traces([a, b])
    package = json.loads(original)
    package["state_count"] = 9
    path.write_text(json.dumps(package), encoding="utf-8")
    with pytest.raises(ValueError, match="inconsistent"):
        read_learning_objects(path)
