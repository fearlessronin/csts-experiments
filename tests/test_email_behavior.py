import json
from datetime import datetime, timedelta, timezone

from csts.domains.email import (EmailWindow, build_domain_state, build_mailbox_state,
                                build_recipient_state, build_sender_recipient_state,
                                build_sender_state)

START = datetime(2024, 1, 2, tzinfo=timezone.utc)
END = START + timedelta(days=1)
PAST = START - timedelta(days=1)


def graph():
    rows = []

    def edge(source, kind, target, stamp, snapshot="v1"):
        key = f"{source}:{kind}:{target}"
        rows.append(dict(src_id=source, dst_id=target, rel_type=kind, relation_id=key,
                         provenance_id=key, dataset_id="email", dataset_version=snapshot,
                         event_time=stamp.isoformat() if isinstance(stamp, datetime) else stamp,
                         observability="OBSERVED"))

    for message, sender, recipient, stamp in (
        ("m1", "a", "x", START), ("m2", "a", "x", START + timedelta(hours=1)),
        ("m3", "b", "x", START), ("m4", "c", "z", START),
        ("past", "a", "x", PAST), ("future", "a", "z", END),
        ("missing", "a", "z", None), ("ambiguous", "a", "z", "2024-01-02T00:00:00"),
    ):
        edge(message, "SENT_BY", sender, stamp)
        edge(message, "SENT_TO", recipient, stamp)
    edge("m2", "SENT_TO", "y", START + timedelta(hours=1))
    edge("m1", "SENT_TO", "x", START)
    edge("x", "USES_DOMAIN", "domain", START)
    edge("m4", "CONTAINS_URL", "url", START)
    edge("url", "USES_DOMAIN", "other-domain", START)
    edge("other-snapshot", "SENT_BY", "a", START, "v2")
    return rows


def test_sender_counts_scope_history_and_generator():
    rows = graph()
    options = dict(dataset="email", snapshot="v1", prior_start=PAST, prior_relations=rows)
    state = build_sender_state("a", START, END, iter(rows), **options)
    assert state == build_sender_state("a", START, END, rows, **options)
    assert state.summaries["message_ids"] == ["m1", "m2"]
    assert state.summaries["message_count"] == 2
    assert state.summaries["recipient_fanout"] == 2
    assert state.summaries["new_recipient_count"] == 1
    assert state.summaries["previously_observed_recipient_count"] == 1
    assert state.summaries["historical_message_ids"] == ["past"]
    assert all(not p.startswith(("m3:", "m4:", "future:")) for p in state.provenance_references)
    assert state.object_id != build_sender_state("a", START, END, rows, dataset="email", snapshot="v2").object_id


def test_domain_recipient_and_interaction():
    rows = graph()
    domain = build_domain_state("domain", START, END, rows)
    assert domain.summaries["message_ids"] == ["m1", "m2", "m3"]
    assert domain.summaries["recipient_ids"] == ["x"]
    assert build_domain_state("other-domain", START, END, rows).summaries["associated_url_ids"] == ["url"]
    recipient = build_recipient_state("x", START, END, rows)
    mailbox = build_mailbox_state("x", START, END, rows)
    assert recipient.summaries["incoming_message_count"] == 3
    assert recipient.summaries["outgoing_message_count"] == 0
    assert recipient.object_id != mailbox.object_id
    interaction = build_sender_recipient_state("a", "x", START, END, rows,
                                              prior_start=PAST, prior_relations=iter(rows))
    assert interaction.summaries["interaction_count"] == 2
    assert interaction.summaries["historical_interaction_count"] == 1
    assert interaction.summaries["first_observed_interaction"] == PAST.isoformat()
    assert interaction.summaries["mean_interarrival_seconds"] == 3600
    assert interaction.summaries["relationship_persistence"] is True
    assert "m3:SENT_BY:b" not in interaction.provenance_references


def test_missing_relationships_and_label_exclusion():
    rows = graph()
    auth = dict(subject_id="m1", observation_type="SPF_RESULT", observation_id="auth",
                event_time=START.isoformat(), provenance_id="auth")
    label = dict(auth, observation_type="label", observation_id="label", provenance_id="label",
                 value_json=json.dumps({"label": "attack"}))
    index = EmailWindow(START, END, rows, [auth, label])
    assert index.pairs("m2") == {("a", "x"), ("a", "y")}
    assert index.authentication("m1") == [auth]
    state = build_sender_state("a", START, END, rows, [auth, label], snapshot="v1")
    assert "auth" in state.provenance_references and "label" not in state.provenance_references
    assert state.summaries["unique_attachment_count"] is None
    assert state.summaries["new_recipient_count"] is None
    empty = build_sender_recipient_state("a", "z", START, END, rows)
    assert empty.summaries["observation_coverage"] == "unavailable"


def test_scope_via_canonical_provenance_with_generator_history():
    rows = graph()
    provenance = [dict(provenance_id=row["provenance_id"], dataset_id=row.pop("dataset_id"),
                       dataset_version=row.pop("dataset_version")) for row in rows]
    options = dict(dataset="email", snapshot="v1", prior_start=PAST, prior_relations=iter(rows))
    state = build_sender_state("a", START, END, iter(rows), provenance=iter(provenance), **options)
    assert state.summaries["message_ids"] == ["m1", "m2"]
    assert state.summaries["historical_message_ids"] == ["past"]


def test_prior_reference_excludes_current_boundary_and_future():
    rows = graph()
    state = build_sender_recipient_state("a", "x", START, END, rows,
                                        prior_start=PAST, prior_relations=rows)
    assert state.summaries["historical_message_ids"] == ["past"]
    assert state.summaries["most_recent_observed_interaction"] == (START + timedelta(hours=1)).isoformat()
