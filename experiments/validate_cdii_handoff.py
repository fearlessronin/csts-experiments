"""Build and round-trip a deterministic bounded sample from frozen Parquet."""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
from time import perf_counter

import polars as pl

from csts.domains.email import (
    build_authentication_state, build_domain_state, build_email_motif_state,
    build_mailbox_state, build_message_state, build_recipient_state,
    build_sender_recipient_state, build_sender_state,
)
from csts.learning import TraceMetadata, build_subgraph_state, to_graph, to_sequence, to_tabular, to_temporal_traces
from csts.learning.serialization import decode, encode
from csts.storage import read_learning_objects, write_learning_objects
from csts.temporal import tumbling_windows
from csts.temporal.policy import assess_record
from csts.temporal.history import select_records
from experiments.audit_email_readiness import PINNED, distribution, write_csv

ROLES = ("message", "sender", "recipient", "mailbox", "sender_recipient", "domain",
         "subgraph", "authentication", "sender_fan_out", "repeated_sender_recipient",
         "domain_many_mailboxes", "repeated_url_domain", "authentication_instability",
         "repeated_message_domain", "authentication_cohort")


def run(dataset, snapshot, source, output, limit):
    counts, traces, motifs, auth, validation, performance = [], [], [], [], [], []
    def measure(operation, call):
        start = perf_counter()
        result = call()
        performance.append(dict(dataset=dataset, operation=operation, seconds=round(perf_counter()-start, 6),
                                peak_memory_bytes=None))
        return result

    def load():
        return {name: pl.read_parquet(source / f"{name}.parquet").to_dicts()
                for name in ("entities", "edges", "observations", "provenance")}

    tables = measure("canonical_load", load)
    provenance = {row["provenance_id"]: row for row in tables["provenance"]}
    quality = {row["subject_id"]: json.loads(row["value_json"])["quality"]
               for row in tables["observations"] if row["observation_type"] == "TIMESTAMP_QUALITY"}
    messages = {}
    entities = {}
    timestamps = {}
    for row in tables["entities"]:
        entities.setdefault(row["entity_id"], row)
        if row["entity_type"] == "EmailMessage":
            messages[row["entity_id"]] = row
            decision = assess_record(dict(row, timestamp_quality=quality.get(row["entity_id"])))
            if decision.eligible:
                timestamps[row["entity_id"]] = decision.timestamp
    performance[0].update(message_rows=len(messages), canonical_rows=sum(map(len, tables.values())))
    if not timestamps:
        for role in ROLES:
            counts.append(dict(dataset=dataset, snapshot=snapshot, scope=role, generated=0, validated=0,
                               status="BLOCKED_BY_DATA", reason="No strict eligible event time",
                               excluded_candidate_messages=len(messages)))
        traces.append(dict(dataset=dataset, scope="all", trace_count=0, reason="No strict eligible event time"))
        return counts, traces, motifs, auth, validation, performance

    adjacency = defaultdict(list)
    for row in tables["edges"]:
        adjacency[row["src_id"]].append(row)
    observations = defaultdict(list)
    for row in tables["observations"]:
        if row["subject_id"] in timestamps:
            observations[row["subject_id"]].append(row)
    selected = sorted(timestamps, key=lambda m: (not any(r["observation_type"].endswith("_RESULT")
                                                         for r in observations[m]), timestamps[m], m))[:limit]
    windows = measure("window_generation", lambda: tumbling_windows(
        [messages[m] for m in selected], length=timedelta(days=1),
        start=min(timestamps[m] for m in selected), end=max(timestamps[m] for m in selected)+timedelta(microseconds=1),
        include_empty=False))
    states = defaultdict(list)

    def make(role, focal, start, end, edges, obs, members, builder):
        scope = dict(dataset=dataset, snapshot=snapshot, entities=members)
        obj = measure(role + "_construction", lambda: builder(scope))
        refs = tuple(sorted({provenance[p]["raw_artifact_ref"] for p in obj.provenance_references
                             if p in provenance and provenance[p].get("raw_artifact_ref")}))
        meta = TraceMetadata(dataset, snapshot, f"collection:{dataset}:{snapshot}",
                             temporal_policy="strict/1", source_artifact_refs=refs)
        return replace(obj, trace_metadata=meta)

    # The frozen graphs have no repeated eligible mailbox IDs. Keep every
    # sampled message in an independent recording segment.
    for message in selected:
        stamp = timestamps[message]
        start, end = stamp, stamp+timedelta(microseconds=1)
        edges = select_records(adjacency[message], start=start, end=end)
        nodes = {message} | {row["dst_id"] for row in edges}
        for node in sorted(nodes):
            edges.extend(row for row in select_records(adjacency[node], start=start, end=end)
                         if row["rel_type"] in {"USES_DOMAIN", "ANNOUNCED_BY"})
        allowed = {message} | {row["dst_id"] for row in edges}
        members = [entities[node] for node in sorted(allowed) if node in entities]
        obs = select_records(observations[message], start=start, end=end)
        senders = sorted({row["dst_id"] for row in edges if row["rel_type"] == "SENT_BY"})
        recipients = sorted({row["dst_id"] for row in edges if row["rel_type"] == "SENT_TO"})
        domains = sorted({row["dst_id"] for row in edges if row["rel_type"] == "USES_DOMAIN"})
        url_domains = {row["dst_id"] for row in edges if row["rel_type"] == "USES_DOMAIN"
                       and row["src_id"] in {r["dst_id"] for r in edges if r["rel_type"] == "CONTAINS_URL"}}

        def add(role, focal, builder):
            obj = make(role, focal, start, end, edges, obs, members, builder)
            obj = replace(obj, trace_metadata=replace(obj.trace_metadata, recording_segment=f"message:{message}"))
            states[role].append(obj)
            attach_summary(role, obj)

        def attach_summary(role, obj):
            if role in {"authentication", "authentication_cohort"}:
                auth.append(dict(dataset=dataset, scope=role, summary=obj.summaries["mechanisms"]))
            if type(obj).__name__ == "MotifState":
                motifs.append(dict(dataset=dataset, motif=role,
                                   occurrences=obj.summaries["occurrence_count"],
                                   coverage=obj.summaries["observation_coverage"],
                                   comparable_pairs=obj.summaries.get("compatible_pair_count")))

        add("message", message, lambda s: build_message_state(
            message, start, end, edges, obs, dataset=dataset, snapshot=snapshot))
        add("subgraph", message, lambda s: build_subgraph_state(message, start, end, members, edges, hop_depth=2))
        if any(row["observation_type"].endswith("_RESULT") for row in obs):
            add("authentication", message, lambda s: build_authentication_state(message, start, end, edges, obs, **s))
        for role, ids, builder in (("sender", senders, build_sender_state),
                                   ("recipient", recipients, build_recipient_state),
                                   ("mailbox", sorted(set(senders+recipients)), build_mailbox_state),
                                   ("domain", domains, build_domain_state)):
            if ids:
                focal = ids[0]
                add(role, focal, lambda s: builder(focal, start, end, edges, obs, **s))
        if senders and recipients:
            sender, recipient = senders[0], recipients[0]
            add("sender_recipient", sender, lambda s: build_sender_recipient_state(
                sender, recipient, start, end, edges, obs, **s))
            add("repeated_sender_recipient", sender, lambda s: build_email_motif_state(
                "repeated_sender_recipient", sender, start, end, edges, obs, recipient_id=recipient, **s))
        motif_scopes = {
            "sender_fan_out": senders, "authentication_instability": senders if any(
                r["observation_type"] == "SPF_RESULT" for r in obs) else [],
            "domain_many_mailboxes": domains, "repeated_message_domain": domains,
            "repeated_url_domain": sorted(url_domains),
        }
        for role, ids in motif_scopes.items():
            if ids:
                focal = ids[0]
                add(role, focal, lambda s: build_email_motif_state(role, focal, start, end, edges, obs, **s))

    start, end = min(timestamps.values()), max(timestamps.values())+timedelta(microseconds=1)
    cohort = make("authentication_cohort", dataset, start, end, (), (), (),
                  lambda s: build_authentication_state(
                      dataset, start, end, (), (row for rows in observations.values() for row in rows),
                      **dict(s, entities=[messages[m] for m in timestamps]), scope_kind="cohort",
                      provenance=tables["provenance"]))
    states["authentication_cohort"].append(cohort)
    aggregate_keys = ("eligible_message_count", "mechanisms", "joint", "infrastructure", "alignment_outcomes")
    auth.append(dict(dataset=dataset, scope="authentication_cohort",
                     summary={key: cohort.summaries[key] for key in aggregate_keys}))
    all_states = [obj for group in states.values() for obj in group]
    package = output / dataset / "states_and_traces.json"
    measure("state_serialization", lambda: write_learning_objects(package, all_states))
    reloaded, loaded_traces = measure("state_reload", lambda: read_learning_objects(package))
    originals = {obj.object_id: obj for obj in all_states}
    assert len(originals) == len(all_states)
    assert {obj.object_id: obj for obj in reloaded} == originals
    built_traces = measure("trace_construction", lambda: to_temporal_traces(reversed(all_states)))
    assert built_traces == loaded_traces
    canonical_edges = {}
    for row in tables["edges"]:
        canonical_edges.setdefault(row["relation_id"], row)
    views = {
        "tabular": to_tabular(all_states), "sequence": to_sequence(all_states),
        "graph": to_graph(all_states, relations=(canonical_edges[key] for key in sorted(
            {key for obj in all_states for key in obj.relation_ids}))),
        "trace": built_traces,
        "authentication": [obj.summaries for obj in states["authentication"] + [cohort]],
        "motif": to_sequence(obj for obj in all_states if type(obj).__name__ == "MotifState"),
    }
    graph_edges = {edge["id"]: edge for edge in views["graph"]["edges"]}
    for key, edge in graph_edges.items():
        assert (edge["src_id"], edge["dst_id"], edge["rel_type"], edge["provenance_id"]) == tuple(
            canonical_edges[key][field] for field in ("src_id", "dst_id", "rel_type", "provenance_id"))
    for obj in all_states:
        assert set(obj.entity_ids) <= entities.keys() | {dataset}
        assert set(obj.relation_ids) <= canonical_edges.keys()
        assert set(obj.provenance_references) <= provenance.keys()
        assert obj.provenance_references and obj.observability_summary
    assert all(not trace["transitions"] for trace in built_traces)
    for name, view in views.items():
        path = package.parent / f"{name}.json"
        path.write_text(json.dumps(encode(view), sort_keys=True, allow_nan=False), encoding="utf-8")
        assert decode(json.loads(path.read_text(encoding="utf-8"))) == view
        validation.append(dict(dataset=dataset, view=name, status="PASS", records=len(view),
                               artifact=f"{dataset}/{name}.json"))

    for role in ROLES:
        group = states[role]
        output_traces = to_temporal_traces(group)
        pairs = [record for trace in output_traces for record in trace["adjacency"]]
        counts.append(dict(dataset=dataset, snapshot=snapshot, scope=role, generated=len(group),
                           validated=len(group), provenance_objects=sum(bool(obj.provenance_references) for obj in group),
                           temporal_objects=len(group), observability_objects=sum(bool(obj.observability_summary) for obj in group),
                           excluded_candidate_messages=len(messages)-len(timestamps),
                           sample_messages=len(selected), status="PASS" if group else "BLOCKED_BY_DATA",
                           reason="" if group else "No supporting canonical links in selected sample"))
        traces.append(dict(dataset=dataset, scope=role, trace_count=len(output_traces),
                           states=len(group), adjacency_count=len(pairs), trace_lengths=distribution(
                               trace["length"] for trace in output_traces),
                           elapsed_seconds=distribution(pair["elapsed_seconds"] for pair in pairs),
                           observation_span_seconds=distribution(
                               (assess_record({"event_time": trace["states"][-1]["temporal_support"]["end_time"]}).timestamp
                                - assess_record({"event_time": trace["states"][0]["temporal_support"]["start_time"]}).timestamp
                                ).total_seconds() for trace in output_traces),
                           continuity_breaks=sum(pair["continuity"] in {"gap", "stride_discontinuity"} for pair in pairs),
                           overlaps=sum(pair["overlap_seconds"] > 0 for pair in pairs),
                           excluded_transitions=sum(not pair["eligible_for_contiguous_analysis"] for pair in pairs),
                           timestamp_quality=dict(Counter(quality.values())),
                           sampled_nonempty_windows=len(windows)))
    traces.append(dict(dataset=dataset, scope="organization", trace_count=0,
                       reason="No verified organizational identity or recording coverage"))
    return counts, traces, motifs, auth, validation, performance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-root", type=Path, required=True)
    parser.add_argument("--summary-dir", type=Path, required=True)
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=24)
    args = parser.parse_args()
    if not 1 <= args.limit <= 500:
        parser.error("--limit must be between 1 and 500")
    names = ("state_generation_summary", "temporal_trace_summary", "motif_generation_summary",
             "authentication_state_summary", "export_roundtrip_validation", "performance_summary")
    reports = defaultdict(list)
    for dataset, snapshot in PINNED.items():
        source = args.snapshot_root / "data/csts/email" / dataset / snapshot
        for name, rows in zip(names, run(dataset, snapshot, source, args.artifact_dir, args.limit)):
            reports[name].extend(rows)
    args.summary_dir.mkdir(parents=True, exist_ok=True)
    for name in names:
        write_csv(args.summary_dir / f"{name}.csv", reports[name])
    write_csv(args.summary_dir / "learning_object_validation.csv", reports["state_generation_summary"])


if __name__ == "__main__":
    main()
