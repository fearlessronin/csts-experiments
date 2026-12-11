import json

import pytest

from csts.domains.email import build_authentication_state
from csts.domains.email.adapters import ingest_dataset

START = "2024-01-02T00:00:00Z"
END = "2024-01-03T00:00:00Z"


def fixture(tmp_path, name, headers="", sender="one", date="Tue, 02 Jan 2024 10:00:00 +0000"):
    path = tmp_path / f"{name}.eml"
    path.write_text(f"Message-ID: <{name}@example.test>\nDate: {date}\n"
                    f"From: {sender}@example.test\nTo: reader@example.test\n"
                    f"Return-Path: <bounce@example.test>\n{headers}\n\nFixture body.\n",
                    encoding="ascii")
    return path


@pytest.mark.parametrize("result", ["pass", "fail", "softfail", "none"])
def test_spf_categories_are_reported_not_verified(tmp_path, result):
    path = fixture(tmp_path, "spf", f"Received-SPF: {result}; client-ip=192.0.2.1; envelope-from=bounce@example.test")
    bundle = ingest_dataset(path, dataset="epvme", snapshot="fixture")
    row = next(r for r in bundle.observations if r["observation_type"] == "SPF_RESULT")
    value = json.loads(row["value_json"])
    assert value["result"] == result and value["verification_basis"] == "reported"
    assert value["source_ip_id"] and value["evaluated_domain"] == "example.test"
    state = build_authentication_state(row["subject_id"], START, END, bundle.edges, bundle.observations)
    spf = state.summaries["mechanisms"]["SPF_RESULT"]
    assert spf["result_counts"][result] == 1 and spf["trusted_results"] is None


def test_signature_presence_missing_results_and_window_scope(tmp_path):
    fixture(tmp_path, "signature", "DKIM-Signature: v=1; d=example.test; s=fixture")
    fixture(tmp_path, "other", "Authentication-Results: mx.example.test; spf=fail", sender="two")
    fixture(tmp_path, "future", "Authentication-Results: mx.example.test; spf=fail",
            date="Wed, 03 Jan 2024 10:00:00 +0000")
    fixture(tmp_path, "ambiguous", "Authentication-Results: mx.example.test; spf=fail",
            date="Tue, 02 Jan 2024 10:00:00 -0000")
    bundle = ingest_dataset(tmp_path, dataset="epvme", snapshot="fixture")
    signature = next(r for r in bundle.edges if r["rel_type"] == "SIGNED_BY")
    sender = next(r["dst_id"] for r in bundle.edges if r["src_id"] == signature["src_id"]
                  and r["rel_type"] == "SENT_BY")
    state = build_authentication_state(sender, START, END, bundle.edges, bundle.observations, scope_kind="sender")
    assert state.summaries["eligible_message_count"] == 1
    for mechanism in ("DKIM_RESULT", "SPF_RESULT"):
        summary = state.summaries["mechanisms"][mechanism]
        assert summary["messages_without_reported_results"] == 1
        assert summary["result_proportions"]["fail"] is None


def test_joint_context_conflicts_duplicates_arc_and_trust(tmp_path):
    fixture(tmp_path, "complete", "Authentication-Results: mx.example.test; spf=pass; dkim=pass header.d=example.test header.s=foo; dmarc=pass header.from=example.test")
    fixture(tmp_path, "split", "Authentication-Results: mx.one.test; spf=none\n"
            "Authentication-Results: mx.two.test; dkim=fail; dkim=pass; dmarc=fail\n"
            "ARC-Authentication-Results: i=1; mx.arc.test; arc=pass")
    bundle = ingest_dataset(tmp_path, dataset="epvme", snapshot="fixture")
    auth = [r for r in bundle.observations if r["observation_type"].endswith("_RESULT")]
    assert len({row["observation_id"] for row in auth}) == len(auth)
    state = build_authentication_state(
        "cohort", START, END, bundle.edges, auth + auth, scope_kind="cohort",
        trust_policy=lambda row, data, provenance: data.get("receiver") == "mx.example.test",
        trust_policy_id="fixture-policy",
    )
    summaries = state.summaries
    assert summaries["mechanisms"]["DKIM_RESULT"]["reported_result_count"] == 3
    assert summaries["mechanisms"]["DKIM_RESULT"]["conflicting_or_ambiguous_messages"] == 1
    assert summaries["mechanisms"]["ARC_RESULT"]["result_counts"]["pass"] == 1
    assert summaries["mechanisms"]["DMARC_RESULT"]["result_counts"]["fail"] == 1
    assert summaries["mechanisms"]["SPF_RESULT"]["trusted_results"] == 1
    assert summaries["joint"]["spf_dkim"]["messages_with_complete_tuple"] == 1
    assert summaries["joint"]["spf_dkim"]["messages_without_complete_tuple"] == 1
    assert summaries["joint"]["dkim_alignment"]["complete_tuple_count"] == 0


def test_sender_domain_excludes_recipient_domain_and_tracks_alignment():
    def edge(source, kind, target):
        return dict(src_id=source, dst_id=target, rel_type=kind, event_time=START)

    edges = [edge("one", "SENT_BY", "a"), edge("two", "SENT_BY", "b"),
             edge("two", "SENT_TO", "a"), edge("a", "USES_DOMAIN", "example")]
    observation = dict(subject_id="one", observation_type="DKIM_RESULT", observation_id="dkim",
                       event_time=START, observability="OBSERVED",
                       value_json=json.dumps({"result": "pass", "alignment_state": "aligned",
                                              "authentication_context": "header:0", "receiver": "mx"}))
    state = build_authentication_state("example", START, END, edges, [observation],
                                       scope_kind="sender_domain")
    assert state.summaries["message_ids"] == ["one"]
    assert state.summaries["joint"]["dkim_alignment"]["complete_tuple_count"] == 1
    assert state.summaries["mechanisms"]["DKIM_RESULT"]["alignment_counts"] == {"aligned": 1}
