from datetime import datetime, timedelta, timezone
from pathlib import Path
import json

import pytest

from csts.domains.email.adapters import ingest_dataset
from csts.learning import build_interaction_state, build_subgraph_state
from csts.temporal import TemporalPolicy, audit_records, backward_asof_join, diagnostics, entity_history, temporal_join, tumbling_windows
from csts.core.timestamp_quality import TimestampQuality

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
END = START + 2.5 * HOUR


def point(key, stamp, **fields):
    return {"observation_id": key, "subject_id": "a", "event_time": stamp, **fields}


def test_recording_bounds_order_ties_and_partial_tail():
    rows = [point("right", END.isoformat()), point("b", "2023-12-31T19:00:00-05:00"),
            point("before", (START-HOUR).isoformat()), point("a", START.isoformat()),
            point("next", (START+HOUR).isoformat())]
    options = dict(length=HOUR, start=START, end=END)
    windows = tumbling_windows(rows, **options)
    assert [[r["observation_id"] for r in w.records] for w in windows] == [["a", "b"], ["next"], []]
    assert windows[-1].end == END and not windows[-1].observed_zero
    assert tumbling_windows(rows, **options, coverage_available=True)[-1].observed_zero
    assert len(tumbling_windows(rows, **options, include_empty=False)) == 2
    assert len(tumbling_windows(rows, **options, include_partial=False)) == 2
    assert len(tumbling_windows([], **options)) == 3
    with pytest.raises(ValueError, match="limit"):
        tumbling_windows(rows, **options, max_windows=2)


@pytest.mark.parametrize(("stamp", "quality"), [
    (None, "MISSING"), ("invalid", "MALFORMED"),
    ("1900-01-01T00:00:00Z", "IMPLAUSIBLE"), ("2024-01-01T00:00:00", "AMBIGUOUS"),
])
def test_quality_and_ingestion_time_are_independent(stamp, quality):
    row = point("bad", stamp, ingestion_time=START.isoformat())
    decision, = audit_records([row], start=START, end=END, policy=TemporalPolicy.audit())
    assert not decision.eligible and decision.quality == quality and decision.record is row
    assert entity_history("a", [row], start=START, end=END, time_field="ingestion_time") == [row]
    if quality == "AMBIGUOUS":
        policy = TemporalPolicy.permissive(TimestampQuality.AMBIGUOUS)
        assert entity_history("a", [row], start=START, end=END, policy=policy) == [row]
    assert row["event_time"] == stamp


def test_validity_overlap_and_chronological_history():
    early = point("b", "2023-12-31T20:00:00-05:00")
    late = point("a", "2024-01-01T00:00:00-02:00")
    assert entity_history("a", [late, early], start=START, end=END) == [early, late]
    valid = point("valid", None, valid_from=(START-HOUR).isoformat(), valid_to=END.isoformat())
    assert entity_history("a", [dict(valid, valid_to=START.isoformat()), valid],
                          start=START, end=END, time_field="validity") == [valid]
    interval = dict(valid, observation_start=START.isoformat(), observation_end=END.isoformat())
    assert entity_history("a", [interval], start=START, end=END,
                          time_field="observation_interval") == [interval]


def test_join_preserves_symmetric_api_and_adds_causal_selection():
    left = point("left", (START+HOUR).isoformat())
    past, future = point("past", START.isoformat()), point("future", (START+2*HOUR).isoformat())
    assert backward_asof_join([left], [future, past], tolerance=HOUR) == [(left, past)]
    assert temporal_join([left], [future, past], tolerance=HOUR) == [(left, past), (left, future)]
    assert backward_asof_join([dict(left, subject_id=None)], [dict(past, subject_id=None)], tolerance=HOUR) == []


def test_interaction_and_subgraph_exclude_future_and_limit_nodes():
    edge = {"relation_id": "r", "src_id": "a", "dst_id": "b", "rel_type": "link",
            "event_time": START.isoformat(), "provenance_id": "current"}
    future = dict(edge, relation_id="future", dst_id="d", event_time=END.isoformat(), provenance_id="future")
    capped = dict(edge, relation_id="cap", dst_id="c", provenance_id="excluded")
    observations = [point("current", START.isoformat()), point("future", END.isoformat(), provenance_id="future")]
    state = build_interaction_state("a", "b", "link", START, END, [edge], observations)
    assert state.summaries["associated_observation_count"] == 1
    assert state.provenance_references == ("current",)
    entities = [{"entity_id": x} for x in "abcd"]
    graph = build_subgraph_state("a", START, END, entities, [future, capped, edge], max_nodes=2)
    assert graph.entity_ids == ("a", "b") and graph.relation_ids == ("r",)
    assert graph.provenance_references == ("current",)
    assert "future" not in build_subgraph_state("a", START, END, entities, [future, edge]).relation_ids


def test_adapter_propagates_message_time_quality():
    root = Path(__file__).resolve().parents[1]
    bundle = ingest_dataset(root / "data/fixtures/email/simple_auth.eml", dataset="epvme", snapshot="fixture")
    assert bundle.edges and bundle.observations
    for row in bundle.edges + bundle.observations:
        payload = row.get("attrs_json") or row.get("value_json")
        assert '"timestamp_basis": "message_date_header"' in payload
        assert '"timestamp_quality"' in payload


def test_checked_in_diagnostics_match_email_fixtures():
    root = Path(__file__).resolve().parents[1]
    source = "data/fixtures/email"
    bundle = ingest_dataset(root / source, dataset="epvme", snapshot="fixture")
    rows = [row for row in bundle.entities if row["entity_type"] == "EmailMessage"]
    start = datetime(2024, 1, 2, 10, tzinfo=timezone.utc)
    end = start + 3 * HOUR
    interval = {"start": start, "end": end}
    windows = tumbling_windows(rows, length=HOUR, **interval)
    report = diagnostics(audit_records(rows, **interval), windows, **interval)
    path = root / "results/cyberdynamics_handoff/temporal_fixture_diagnostics.json"
    assert {"source": source, **report} == json.loads(path.read_text(encoding="utf-8"))
