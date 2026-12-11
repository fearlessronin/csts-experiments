import json
from datetime import datetime, timedelta, timezone

import pytest

from csts.domains.email import build_email_motif_state

START = datetime(2024, 1, 2, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
END = START + 4 * HOUR


def edge(source, kind, target, hour):
    key = f"{source}:{kind}:{target}:{hour}"
    return dict(src_id=source, dst_id=target, rel_type=kind, relation_id=key,
                provenance_id=key, event_time=(START + hour * HOUR).isoformat(),
                observability="OBSERVED")


def message(name, sender, recipient, hour):
    return [edge(name, "SENT_BY", sender, hour), edge(name, "SENT_TO", recipient, hour)]


def motif(kind, focal, edges, observations=(), **options):
    return build_email_motif_state(kind, focal, START, END, iter(edges), observations, **options)


def test_equal_marginals_distinguish_fanout_and_pair_recurrence():
    grouped = (message("m1", "a", "x", 0) + message("m2", "a", "x", 1)
               + message("m3", "b", "y", 0) + message("m4", "b", "y", 1))
    crossed = (message("m1", "a", "x", 0) + message("m2", "a", "y", 1)
               + message("m3", "b", "y", 0) + message("m4", "b", "x", 1))
    first = motif("sender_fan_out", "a", grouped).summaries
    second = motif("sender_fan_out", "a", crossed + crossed).summaries
    assert first["supporting_message_count"] == second["supporting_message_count"] == 2
    assert first["unique_recipient_count"] == 1 and second["unique_recipient_count"] == 2
    assert second["recipients_per_message_distribution"] == {1: 2}
    assert first["recipient_concentration"] == 1 and second["recipient_concentration"] == .5
    coverage = [(START, START+HOUR), (START+HOUR, START+2*HOUR), (START+3*HOUR, END)]
    extra = message("future", "a", "x", 4) + message("earlier", "a", "x", -1)
    options = dict(recipient_id="x", covered_windows=coverage, prior_start=START-HOUR,
                   prior_relations=grouped+extra)
    pair = motif("repeated_sender_recipient", "a", grouped+extra, **options).summaries
    assert (pair["occurrence_count"], pair["eligible_windows"], pair["occupied_windows"]) == (2, 3, 2)
    assert pair["recurrence_proportion"] == 2/3 and pair["mean_interarrival_seconds"] == 3600
    assert pair["historical_message_count"] == 1 and pair["relationship_persistence"] is True
    assert motif("repeated_sender_recipient", "a", crossed, **options).summaries["occurrence_count"] == 1
    assert motif("repeated_sender_recipient", "a", crossed, recipient_id="x").summaries["recurrence_proportion"] is None
    with pytest.raises(ValueError, match="disjoint"):
        motif("repeated_sender_recipient", "a", grouped, recipient_id="x",
              covered_windows=[(START, END), (START+HOUR, END)])


def test_mailbox_and_domain_roles_and_url_windows():
    edges = message("m1", "a", "x", 0) + message("m2", "b", "y", 2)
    edges += [edge("a", "USES_DOMAIN", "d", 0), edge("y", "USES_DOMAIN", "d", 2),
              edge("m1", "CONTAINS_URL", "url", 0), edge("m2", "CONTAINS_URL", "url", 2),
              edge("url", "USES_DOMAIN", "d", 0)]
    mailbox = motif("domain_many_mailboxes", "d", edges)
    assert mailbox.summaries["mailbox_ids"] == ["a", "y"]
    assert mailbox.summaries["domain_mailbox_relation_count"] == 2
    assert mailbox.summaries["mailbox_concentration"] == .5
    domain = motif("repeated_message_domain", "d", edges)
    assert domain.summaries["domain_roles"]["sender"]["message_ids"] == ["m1"]
    assert domain.summaries["domain_roles"]["recipient"]["message_ids"] == ["m2"]
    assert domain.summaries["domain_roles"]["url"]["message_ids"] == ["m1", "m2"]
    url = motif("repeated_url_domain", "d", edges,
                covered_windows=[(START, START+HOUR), (START+2*HOUR, START+3*HOUR)])
    assert url.summaries["recurrence_proportion"] == 1
    assert url.summaries["distinct_senders"] == 2 and url.summaries["distinct_recipients"] == 2
    assert "url:USES_DOMAIN:d:0" in url.provenance_references


def test_auth_changes_and_missingness_are_separate():
    edges = sum((message(f"m{i}", "a", "x", i) for i in range(5)), [])
    edges += message("unrelated", "b", "x", 1)
    def result(message_id, hour, value, receiver="mx"):
        return dict(subject_id=message_id, observation_type="SPF_RESULT", observation_id=message_id,
                    event_time=(START+hour*HOUR).isoformat(), observability="OBSERVED",
                    provenance_id=message_id,
                    value_json=json.dumps(dict(result=value, receiver=receiver, verification_basis="reported")))
    observations = [result("m0", 0, "pass"), result("m1", 1, "fail"), result("m3", 3, "pass", "other"),
                    result("m4", 4, "fail"), result("unrelated", 1, "pass")]
    observations.append(dict(observations[0], observation_type="label", provenance_id="label"))
    state = motif("authentication_instability", "a", edges, iter(observations))
    assert state.summaries["compatible_pair_count"] == 1
    assert state.summaries["change_counts"]["result"] == 1
    assert state.summaries["change_counts"]["alignment_state"] is None
    assert state.summaries["missing_evidence_transitions"] == {"observed_to_missing": 1, "missing_to_observed": 1}
    assert state.summaries["coverage_counts"] == {"observed": 3, "missing": 1}
    assert not {"label", "unrelated", "m4"} & set(state.provenance_references)
