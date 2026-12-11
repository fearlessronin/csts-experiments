"""Validate Enron histories and report authentication evidence from frozen CSTS tables."""
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import argparse
import json
from pathlib import Path

import polars as pl

from csts.domains.email import (build_domain_state, build_recipient_state,
                                build_sender_recipient_state, build_sender_state)
from csts.learning import TraceMetadata, to_temporal_traces
from csts.temporal.policy import assess_record
from experiments.audit_email_readiness import distribution, write_csv
from experiments.cdii_ingestion import profile

SCALES = {"event": None, "hour": 3600, "six_hours": 21600, "day": 86400, "week": 604800}
THRESHOLDS = (10, 25, 50, 100, 500)
EPOCH = datetime(1970, 1, 5, tzinfo=timezone.utc)


def authentication(directory):
    observations = pl.scan_parquet(directory / "observations.parquet").filter(
        pl.col("observation_type").is_in(["SPF_RESULT", "DKIM_RESULT", "DMARC_RESULT", "ARC_RESULT"])
        & (pl.col("observability") == "OBSERVED")).collect()
    reports, legacy, strict = Counter(), Counter(), Counter()
    aligned, receivers = set(), set()
    strict_legacy = 0
    messages, trusted = set(), set()
    contexts = defaultdict(lambda: defaultdict(set))
    for row in observations.iter_rows(named=True):
        value = json.loads(row["value_json"])
        if value.get("result") is None:
            continue
        mid = row["subject_id"]
        basis, kind = value.get("verification_basis"), row["observation_type"]
        messages.add(mid)
        receiver, context = value.get("receiver"), value.get("authentication_context")
        if receiver:
            receivers.add(mid)
        if value.get("alignment_state") is not None:
            aligned.add(mid)
        if basis == "independently_validated":
            trusted.add(mid)
        if basis is None:
            legacy[kind] += 1
            strict_legacy += assess_record(row).eligible
        if basis == "reported":
            reports[kind] += 1
            if assess_record(row).eligible:
                strict[mid] += 1
            if receiver and context:
                key = (mid, row["provenance_id"], receiver, context)
                contexts[key][kind].add(value["result"])
    required = {"SPF_RESULT", "DKIM_RESULT", "DMARC_RESULT"}
    conflicts = sum(any(len(outcomes) > 1 for outcomes in kinds.values()) for kinds in contexts.values())
    complete = sum(required <= kinds.keys() and all(len(kinds[kind]) == 1 for kind in required)
                   for kinds in contexts.values())
    repeated = {"sender": 0, "recipient": 0, "pair": 0}
    if strict:
        repeated = repeated_authentication_histories(directory, strict)
    return dict(messages_with_evidence=len(messages), reported_observations=dict(reports),
                legacy_observed_results_unclassified=dict(legacy),
                strict_legacy_results_unclassified=strict_legacy,
                messages_with_receiver=len(receivers), messages_with_alignment=len(aligned),
                complete_spf_dkim_dmarc_contexts=complete, conflicting_contexts=conflicts,
                independently_validated_messages=len(trusted), strict_reported_observations=sum(strict.values()),
                repeated_strict_reported_histories=repeated)


def repeated_authentication_histories(directory, strict):
    repeated = {}
    edges = pl.scan_parquet(directory / "edges.parquet")
    memberships = {}
    for role, relation in {"sender": "SENT_BY", "recipient": "SENT_TO"}.items():
        rows = edges.filter((pl.col("rel_type") == relation)
                            & pl.col("src_id").is_in(list(strict))).select("src_id", "dst_id").unique()
        memberships[role] = rows
        repeated[role] = rows.group_by("dst_id").len().filter(pl.col("len") > 1).select(pl.len()).collect().item()
    pairs = memberships["sender"].join(memberships["recipient"], on="src_id", suffix="_recipient")
    repeated["pair"] = pairs.group_by(["dst_id", "dst_id_recipient"]).len().filter(
        pl.col("len") > 1).select(pl.len()).collect().item()
    return repeated


def window_start(stamp, seconds):
    return stamp if seconds is None else EPOCH + timedelta(
        seconds=((stamp - EPOCH) // timedelta(seconds=seconds)) * seconds)


def scope_events(directory):
    edges = pl.scan_parquet(directory / "edges.parquet")
    time = pl.col("event_time").str.to_datetime(time_zone="UTC", strict=False).alias("instant")
    eligible = edges.filter(pl.col("attrs_json").str.json_path_match("$.timestamp_quality") == "PLAUSIBLE")
    def relationship(kind):
        return eligible.filter(pl.col("rel_type") == kind).select(
            pl.col("src_id").alias("message"), pl.col("dst_id").alias("identity"), time).drop_nulls().unique()
    sender, recipient = relationship("SENT_BY"), relationship("SENT_TO")
    pair = sender.join(recipient.select("message", pl.col("identity").alias("peer")), on="message")
    domains = eligible.filter(pl.col("rel_type") == "USES_DOMAIN").select(
        pl.col("src_id").alias("member"), pl.col("dst_id").alias("identity"), time).drop_nulls().unique()
    memberships = pl.concat([sender, recipient, relationship("CONTAINS_URL")]).rename({"identity": "member"})
    domain = memberships.join(domains, on=["member", "instant"]).select("message", "identity", "instant").unique()
    return {"sender": sender, "recipient": recipient, "pair": pair, "domain": domain}


def summarize_events(frame, scope):
    columns = ["identity", "peer"] if scope == "pair" else ["identity"]
    histories = frame.group_by(columns).agg(
        pl.len().alias("length"), pl.col("instant").n_unique().alias("instants"),
        pl.col("instant").dt.date().n_unique().alias("occupied_days"),
        (pl.col("instant").max() - pl.col("instant").min()).dt.total_seconds().alias("span_seconds"))
    history_counts = histories.group_by("length").len().sort("length")
    repeated = histories.filter(pl.col("length") > 1)
    gap = frame.sort([*columns, "instant", "message"]).select(
        pl.col("instant").diff().over(columns).dt.total_seconds().alias("seconds")).drop_nulls()
    gap_seconds = gap["seconds"]
    summary = dict(scope=scope, identities=histories.height, repeated_histories=repeated.height,
                   distinct_time_histories=histories.filter(pl.col("instants") > 1).height,
                   length=distribution(histories["length"]),
                   occupied_days=distribution(repeated["occupied_days"]),
                   span_seconds=distribution(repeated["span_seconds"]),
                   interarrival_seconds=distribution(gap_seconds),
                   zero_time_adjacencies=gap.filter(pl.col("seconds") == 0).height,
                   **{f"at_least_{n}": histories.filter(pl.col("length") >= n).height for n in THRESHOLDS})
    return summary, history_counts


def sample_states(directory, scope, frame, seconds, ranked, *, dataset="enron"):
    keys = ["identity", "peer"] if scope == "pair" else ["identity"]
    edges = pl.scan_parquet(directory / "edges.parquet")
    builders = {"sender": build_sender_state, "recipient": build_recipient_state,
                "pair": build_sender_recipient_state, "domain": build_domain_state}
    lengths, gaps = [], []
    continuity = Counter()
    total = 0
    for candidate in ranked.iter_rows(named=True):
        identity = tuple(candidate[key] for key in keys)
        activity = frame.filter(pl.all_horizontal([pl.col(key) == candidate[key] for key in keys])).sort(
            ["instant", "message"])
        windows = defaultdict(list)
        for message, stamp in activity.select("message", "instant").iter_rows():
            start = window_start(stamp, seconds)
            windows[start].append(message)
        # Sample the first ten occupied windows. Unoccupied windows have unknown coverage.
        selected = sorted(windows)[:10]
        messages = sorted({mid for start in selected for mid in windows[start]})
        neighborhood = edges.filter(pl.col("src_id").is_in(messages)).collect()
        domain_edges = edges.filter((pl.col("rel_type") == "USES_DOMAIN")
            & pl.col("provenance_id").is_in(neighborhood["provenance_id"].unique().implode())).collect()
        rows = pl.concat([neighborhood, domain_edges]).to_dicts()
        valid = []
        for start in selected:
            end = start + (timedelta(seconds=seconds) if seconds else timedelta(microseconds=1))
            state = builders[scope](*identity, start, end, rows, dataset=dataset, snapshot=directory.name)
            if not state.provenance_references or set(state.summaries["message_ids"]) != set(windows[start]):
                raise ValueError(f"invalid sample window for {scope}/{scale}")
            metadata = TraceMetadata(dataset=dataset, snapshot=directory.name, mode="fixed_grid" if seconds else "irregular",
                                     window_seconds=seconds, stride_seconds=seconds,
                                     recording_segment="occupied_window_sample")
            valid.append(replace(state, trace_metadata=metadata))
        traces = to_temporal_traces(valid)
        lengths.extend(trace["length"] for trace in traces)
        total += len(valid)
        for trace in traces:
            if trace["transitions"]:
                raise ValueError("unknown recording coverage produced a continuous transition")
            for edge in trace["adjacency"]:
                gaps.append(edge["elapsed_seconds"])
                continuity[edge["continuity"]] += 1
    return dict(scope=scope, scope_sample_size=len(lengths), valid_states=total,
                multi_observation_histories=sum(length > 1 for length in lengths),
                temporal_adjacencies=len(gaps), elapsed_seconds=distribution(gaps),
                history_length=distribution(lengths), verified_continuous_adjacencies=0,
                continuity_status=dict(continuity), coverage="OCCUPIED_WINDOWS_ONLY_CONTINUITY_UNKNOWN")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--canonical", type=Path, required=True)
    parser.add_argument("--enron", action="store_true")
    parser.add_argument("--ingestion-status", type=Path, help="Optional acquisition status CSV for runtime")
    parser.add_argument("--archive-message-count", type=int, help="Independently verified source mail file count")
    parser.add_argument("--report-dir", type=Path, required=True)
    args = parser.parse_args()
    args.report_dir.mkdir(parents=True, exist_ok=True)
    auth = authentication(args.canonical)
    (args.report_dir / "authentication.json").write_text(json.dumps(auth, indent=2) + "\n", encoding="utf-8")
    if not args.enron:
        return
    from time import perf_counter
    start = perf_counter()
    ingestion = json.loads((args.canonical / "ingestion.json").read_text(encoding="utf-8"))
    results = {**profile(args.canonical), **ingestion, "authentication": auth}
    results["scope"] = "SAMPLED" if "-sample-" in args.canonical.name else "FULL"
    results["parse_failures"] = (ingestion["source_records"] - ingestion["parsed_messages"]
                                 - ingestion.get("deduplicated_records", 0))
    if results["scope"] == "FULL" and args.archive_message_count is not None:
        if args.archive_message_count != ingestion["source_records"]:
            raise ValueError("full Enron materialization does not match verified archive message count")
        results["verified_archive_message_files"] = args.archive_message_count
    if results["scope"] == "FULL" and args.ingestion_status:
        import csv
        with args.ingestion_status.open(encoding="utf-8", newline="") as handle:
            completed = next(row for row in csv.DictReader(handle) if row["dataset"] == "enron")
        if completed["canonical_status"] != "FULL_VALIDATED":
            raise ValueError("Enron acquisition has not reported successful full validation")
        results["acquisition_validation_seconds"] = float(completed["seconds"])
    results["canonical_directory_bytes"] = sum(path.stat().st_size for path in args.canonical.iterdir()
                                               if path.is_file())
    results["conflicting_message_ids"] = ingestion.get("conflicting_message_ids", 0)
    results["exact_duplicates"] = ingestion.get("exact_duplicates", 0)
    timestamp_rows = pl.scan_parquet(args.canonical / "observations.parquet").filter(
        (pl.col("observation_type") == "TIMESTAMP_QUALITY")
        & (pl.col("value_json").str.json_path_match("$.timestamp_quality") == "PLAUSIBLE"))
    timestamp = pl.col("event_time").str.to_datetime(time_zone="UTC", strict=False)
    results["calendar_audit"] = timestamp_rows.select(
        (timestamp.dt.year() < 1997).sum().alias("before_1997"),
        (timestamp.dt.year() > 2005).sum().alias("after_2005"),
        (timestamp.dt.date().cast(pl.String) == "1980-01-01").sum().alias("on_1980_01_01"),
    ).collect().row(0, named=True)
    results["parse_warning_messages"] = pl.scan_parquet(args.canonical / "entities.parquet").filter(
        (pl.col("entity_type") == "EmailMessage")
        & (pl.col("attrs_json").str.json_path_match("$.parse_warnings") != "[]")).select(pl.len()).collect().item()
    results["canonical_message_checksum_distinctness"] = pl.scan_parquet(
        args.canonical / "artifacts.parquet").select(pl.col("checksum").n_unique()).collect().item()
    results["zero_time_interpretation"] = ("Distinct canonical messages within one identity and timestamp. "
                                           "Exact source-byte duplicates are accounted for before mapping.")
    if results["canonical_message_checksum_distinctness"] != results["canonical_messages"]:
        raise ValueError("canonical message count does not reconcile with unique source bytes")
    results["event_scale_policy"] = "Coalesce simultaneous events into one state with all message evidence."
    results["scope_distributions"] = []
    sizes, scales = [], []
    for scope, lazy in scope_events(args.canonical).items():
        frame = lazy.collect()
        summary, lengths = summarize_events(frame, scope)
        results["scope_distributions"].append(summary)
        sizes.extend({"coverage_scope": results["scope"], "scope": scope, "observed_messages": length,
                      "identities": count} for length, count in lengths.iter_rows())
        keys = ["identity", "peer"] if scope == "pair" else ["identity"]
        ranked = frame.group_by(keys).agg(pl.col("instant").n_unique().alias("instants")).sort(
            ["instants", *keys], descending=[True, *([False] * len(keys))]).head(3)
        samples = frame.join(ranked.select(keys), on=keys, how="semi")
        scales.extend({"input_scope": results["scope"], "measurement_scope": "REPRESENTATIVE_SAMPLE",
                       "scale": scale, **sample_states(args.canonical, scope, samples, seconds, ranked)}
                      for scale, seconds in SCALES.items())
    results["validation_seconds"] = round(perf_counter() - start, 3)
    write_csv(args.report_dir / "enron_history_length_distribution.csv", sizes)
    write_csv(args.report_dir / "enron_temporal_scale_feasibility.csv", scales)
    (args.report_dir / "enron_full_validation.json").write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
