"""Aggregate Phishing Pot source and canonical evidence without publishing identifiers."""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import combinations
import json
from pathlib import Path
from time import perf_counter

import polars as pl

from csts.temporal.policy import assess_record
from experiments.audit_email_readiness import distribution, write_csv
from experiments.cdii_ingestion import records, state_smoke
from experiments.validate_cdii_email_checkpoint import (
    SCALES, authentication, sample_states, scope_events, summarize_events,
)
from experiments.validate_email_schemas import _header_names

HEADERS = ("authentication-results", "received-spf", "dkim-signature", "arc-authentication-results",
           "arc-seal", "arc-message-signature", "from", "return-path", "received", "reply-to",
           "message-id", "in-reply-to", "references")
MECHANISMS = ("SPF_RESULT", "DKIM_RESULT", "DMARC_RESULT", "ARC_RESULT")
CONTEXT_FIELDS = ("evaluated_identity", "evaluated_domain", "receiver", "source_ip_id",
                  "selector_id", "alignment_state")


def source_inventory(staging):
    counts = Counter(dict.fromkeys(HEADERS, 0))
    exact = Counter()
    for _, raw, _, _ in records("phishing_pot", staging):
        headers = {name.lower() for name in _header_names(raw)}
        counts.update(headers.intersection(HEADERS))
        exact[hashlib.sha256(raw).digest()] += 1
    return {"header_message_counts": dict(counts), "raw_messages": sum(exact.values()),
            "exact_byte_duplicates": sum(count - 1 for count in exact.values()),
            "exact_byte_duplicate_groups": sum(count > 1 for count in exact.values())}


def auth_details(directory, message_count):
    scan = pl.scan_parquet(directory / "observations.parquet")
    rows = scan.filter((pl.col("observability") == "OBSERVED")
                       & pl.col("observation_type").is_in(MECHANISMS)).collect()
    outcomes = defaultdict(Counter)
    masks = defaultdict(set)
    contexts = defaultdict(lambda: defaultdict(set))
    fields = defaultdict(set)
    per_message = Counter()
    eligible = defaultdict(list)
    strict_contexts = set()
    for row in rows.iter_rows(named=True):
        value = json.loads(row["value_json"])
        result = value.get("result")
        if value.get("verification_basis") != "reported" or result is None:
            continue
        kind, message = row["observation_type"], row["subject_id"]
        outcomes[kind][result] += 1
        masks[message].add(kind)
        per_message[message] += 1
        for field in CONTEXT_FIELDS:
            if value.get(field):
                fields[field].add(message)
        if value.get("receiver") and value.get("authentication_context"):
            key = (message, row["provenance_id"], value["receiver"], value["authentication_context"])
            contexts[key][kind].add(result)
            if assess_record(row).eligible:
                strict_contexts.add(key)
        if assess_record(row).eligible:
            eligible[message].append((kind, value))

    results = authentication(directory)
    results.update(
        compatible_tuple_contexts={
            "+".join(kinds): (sum(all(len(context.get(kind, ())) == 1 for kind in kinds)
                                  for context in contexts.values()) if contexts else None)
            for width in (2, 3) for kinds in combinations(MECHANISMS[:3], width)
        },
        contexts_with_receiver_and_header=len(contexts),
        context_field_message_counts={field: len(fields[field]) for field in CONTEXT_FIELDS},
        observation_masks=dict(Counter("+".join(sorted(mask)) for mask in masks.values())),
        messages_with_multiple_reports=sum(count > 1 for count in per_message.values()),
        messages_without_report=message_count - len(per_message),
        strict_messages_with_report=len(eligible),
        trusted_receiver_status="NO_TRUST_POLICY_APPLIED",
    )
    strict_joint_messages = {key[0] for key in strict_contexts
                             if sum(len(contexts[key].get(kind, ())) == 1 for kind in MECHANISMS[:3]) >= 2}
    results["strict_messages_with_compatible_pair"] = len(strict_joint_messages) if contexts else None
    return results, [{"mechanism": kind, "observations": sum(outcomes[kind].values()),
                      "messages": sum(kind in mask for mask in masks.values()),
                      "outcome_counts": dict(outcomes[kind])} for kind in MECHANISMS], eligible, strict_joint_messages if contexts else None


def history_auth(frame, eligible, joint):
    histories = defaultdict(list)
    for identity, message, instant in frame.select("identity", "message", "instant").iter_rows():
        if message in eligible:
            histories[identity].append((instant, message))
    repeated = [rows for rows in histories.values() if len(rows) > 1]
    changes = Counter()
    for rows in repeated:
        by_time = defaultdict(lambda: defaultdict(set))
        for instant, message in rows:
            for kind, record in eligible[message]:
                for field in ("result", "evaluated_identity", "evaluated_domain", "source_ip_id", "selector_id"):
                    if record.get(field):
                        by_time[instant][kind, field].add(record[field])
        moments = sorted(by_time)
        for left, right in zip(moments, moments[1:]):
            for kind, field in by_time[left].keys() & by_time[right].keys():
                before, after = by_time[left][kind, field], by_time[right][kind, field]
                if len(before) == len(after) == 1 and before != after:
                    changes[f"{kind}:{field}"] += 1
    return dict(repeated_authentication_histories=len(repeated),
                compatible_messages_per_repeated_history=distribution(
                    sum(message in joint for _, message in rows) for rows in repeated) if joint is not None else None,
                reports_per_repeated_history=distribution(
                    sum(len(eligible[message]) for _, message in rows) for rows in repeated),
                distinct_time_single_outcome_changes=dict(changes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--canonical", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--acquisition", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    args = parser.parse_args()
    start = perf_counter()
    acquisition = json.loads((args.acquisition / "acquisition_manifest.json").read_text(encoding="utf-8"))
    status, = acquisition["statuses"]
    if status.get("canonical_status") != "FULL_VALIDATED":
        raise ValueError("full Phishing Pot validation required")
    counts, = acquisition["canonical"]
    artifact, = acquisition["inventory"]
    info = {**counts, **source_inventory(args.staging)}
    if info["raw_messages"] != info["parsed_messages"]:
        raise ValueError("source inventory does not reconcile with canonical parse counts")
    info.update(coverage_scope="FULL", snapshot=args.canonical.name, parser_failures=0,
                archive_bytes=artifact["bytes"], archive_sha256=artifact["artifacts"][0]["sha256"],
                adapter_version="1", mapping_version="portfolio-v2", acquisition_seconds=status["seconds"],
                logical_duplicate_candidates=info.get("conflicting_message_ids", 0),
                parser_warning_messages=pl.scan_parquet(args.canonical / "entities.parquet").filter(
                    (pl.col("entity_type") == "EmailMessage")
                    & (pl.col("attrs_json").str.json_path_match("$.parse_warnings") != "[]")).select(pl.len()).collect().item(),
                collection_timestamp_status="UNAVAILABLE", recording_continuity="UNKNOWN",
                campaign_chronology_status="UNVERIFIED", recipient_identity_status="REDACTED",
                label_semantics="Honeypot corpus membership is source metadata, not a verified message-level label.")
    info["authentication"], mechanisms, eligible, joint = auth_details(args.canonical, info["canonical_messages"])
    sizes, scales, summaries = [], [], []
    for scope, lazy in scope_events(args.canonical).items():
        frame = lazy.collect()
        summary, lengths = summarize_events(frame, scope)
        summaries.append(summary)
        sizes.extend(dict(coverage_scope="FULL", scope=scope, observed_messages=length, identities=count)
                     for length, count in lengths.iter_rows())
        if scope in ("sender", "domain"):
            summary.update(history_auth(frame, eligible, joint))
        if frame.is_empty():
            scales.extend(dict(scope=scope, scale=scale, measurement_scope="UNSUPPORTED") for scale in SCALES)
            continue
        keys = ["identity", "peer"] if scope == "pair" else ["identity"]
        candidates = frame.group_by(keys).agg(pl.col("instant").n_unique().alias("instants")).sort(
            ["instants", *keys], descending=[True, *([False] * len(keys))]).head(3)
        sample = frame.join(candidates.select(keys), on=keys, how="semi")
        scales.extend(dict(scale=scale, measurement_scope="REPRESENTATIVE_SAMPLE",
                           **sample_states(args.canonical, scope, sample, seconds, candidates, dataset="phishing_pot"))
                      for scale, seconds in SCALES.items())
    info["scope_distributions"] = summaries
    info["neighborhood_smoke"] = state_smoke(args.canonical, "phishing_pot", status["release"])
    info["validation_seconds"] = round(perf_counter() - start, 3)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    for suffix, rows in (("authentication_summary", mechanisms), ("history_length_distribution", sizes),
                         ("temporal_scale_feasibility", scales)):
        write_csv(args.report_dir / f"phishing_pot_{suffix}.csv", rows)
    (args.report_dir / "phishing_pot_validation.json").write_text(
        json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
