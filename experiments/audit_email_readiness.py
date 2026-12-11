"""Read frozen snapshots and write aggregate-only CD-II readiness reports."""
import argparse
import csv
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median
import zipfile

import polars as pl

from csts.domains.email.catalog import DATASETS
from csts.domains.email.snapshot import verify_snapshot, load_snapshot_manifest
from csts.storage import TABLE_COLUMNS
from csts.temporal.policy import assess_record

ROOT = Path(__file__).resolve().parents[1]
PINNED = {"epvme": "git-f559178d-20260903", "major": "hf-34085a0-20260903"}
STATUS = ROOT / "docs/cyberdynamics_ii_readiness/email_source_status.json"
AUTH = ("SPF", "DKIM", "DMARC", "ARC")


def raw_schema(raw, manifest):
    counts = Counter()
    columns = set()
    for artifact in manifest.artifacts:
        path = raw / artifact["filename"]
        if path.suffix.lower() == ".csv":
            with path.open(encoding="utf-8-sig", newline="") as handle:
                columns.update(next(csv.reader(handle), ()))
        elif path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    if not member.filename.lower().endswith(".eml"):
                        continue
                    counts["eml_records"] += 1
                    with archive.open(member) as handle:
                        # Bounded header inspection avoids reading or rendering active content.
                        headers = set()
                        for _ in range(2000):
                            line = handle.readline(65536)
                            if not line.strip():
                                break
                            if not line[:1].isspace():
                                headers.add(line.partition(b":")[0].lower())
                    for field in (b"from", b"to", b"date", b"authentication-results",
                                  b"received-spf", b"x-spf-result", b"dkim-signature",
                                  b"arc-authentication-results", b"arc-message-signature", b"arc-seal",
                                  b"in-reply-to", b"references"):
                        counts[field.decode()] += field in headers
                    counts["any_report_header"] += bool(headers & {
                        b"authentication-results", b"authentication-results-original",
                        b"arc-authentication-results", b"received-spf", b"x-spf-result"})
    if not counts and not columns:
        raise ValueError("unsupported source schema: expected ZIP of EML or CSV")
    if manifest.dataset_id == "major" and not {"Email Text", "Email Type"} <= columns:
        raise ValueError("unsupported MeAJOR schema: expected Email Text and Email Type")
    return {"header_presence_counts": dict(counts), "csv_columns": sorted(columns)}


def distribution(values):
    values = list(values)
    return {"min": min(values), "median": median(values), "max": max(values)} if values else None


def trajectories(groups, timestamps, auth_per_message, joint_messages):
    repeated = [messages for messages in groups.values() if len(messages) > 1]
    spans, gaps, occupied = [], [], []
    for messages in repeated:
        stamps = sorted(timestamps[message] for message in messages)
        spans.append((stamps[-1] - stamps[0]).total_seconds())
        gaps.extend((right - left).total_seconds() for left, right in zip(stamps, stamps[1:]))
        occupied.append(len({stamp.date() for stamp in stamps}))
    return {
        "identities_with_eligible_messages": len(groups),
        "candidate_repeated_sequences": len(repeated),
        "messages_per_identity": distribution(map(len, groups.values())),
        "eligible_messages_per_repeated_sequence": distribution(map(len, repeated)),
        "span_seconds_per_repeated_sequence": distribution(spans),
        "successive_gap_seconds": distribution(gaps),
        "occupied_utc_days_per_repeated_sequence": distribution(occupied),
        "sequences_with_multiple_occupied_days": sum(count > 1 for count in occupied),
        "authentication_reports_per_repeated_sequence": distribution(
            sum(auth_per_message[m] for m in messages) for messages in repeated),
        "compatible_joint_messages_per_repeated_sequence": (
            distribution(sum(m in joint_messages for m in messages) for messages in repeated)
            if joint_messages is not None else None),
        "continuous_recording_verified": False,
        "independent_trajectories_verified": False,
    }


def audit_snapshot(root, dataset, snapshot):
    raw = root / "data/raw" / dataset / snapshot
    canonical = root / "data/csts/email" / dataset / snapshot
    manifest = verify_snapshot(raw, dataset, snapshot)
    frozen = ROOT / "results/manifests" / f"snapshot_{dataset}_{snapshot}.json"
    if load_snapshot_manifest(frozen) != manifest:
        raise ValueError("local manifest differs from frozen repository manifest")
    schema = raw_schema(raw, manifest)
    tables = {}
    for slot, columns in TABLE_COLUMNS.items():
        path = canonical / f"{slot}.parquet"
        scan = pl.scan_parquet(path)
        if not set(columns) <= set(scan.collect_schema().names()):
            raise ValueError(f"missing canonical fields in {slot}")
        if slot in {"entities", "edges", "observations", "annotations", "provenance"}:
            if slot == "entities":
                scan = scan.filter(pl.col("entity_type") == "EmailMessage")
            tables[slot] = scan.collect().to_dicts()

    assessments = {}
    auth = defaultdict(Counter)
    auth_messages = defaultdict(set)
    joined = defaultdict(set)
    context_available = False
    alignment = 0
    for row in tables["observations"]:
        subject = row["subject_id"]
        payload = json.loads(row["value_json"])
        kind = row["observation_type"]
        if kind == "TIMESTAMP_QUALITY":
            assessments[subject] = payload["quality"]
        elif kind.removesuffix("_RESULT") in AUTH and row["observability"] == "OBSERVED":
            if payload.get("result") is None:
                continue
            auth[subject][kind] += 1
            auth_messages[kind].add(subject)
            alignment += bool(payload.get("alignment_state"))
            if payload.get("authentication_context") and payload.get("receiver"):
                context_available = True
                joined[subject, row.get("provenance_id"), payload["authentication_context"],
                       payload["receiver"], payload.get("verification_basis", "reported")].add(
                           (kind, payload["result"]))
    joint_messages = {key[0] for key, outcomes in joined.items()
                      if all(sum(kind == required for kind, _ in outcomes) == 1
                             for required in ("SPF_RESULT", "DKIM_RESULT"))}

    quality = Counter()
    timestamps = {}
    timestamp_count = 0
    messages = {row["entity_id"] for row in tables["entities"]}
    for row in tables["entities"]:
        message = row["entity_id"]
        timestamp_count += bool(row["event_time"])
        decision = assess_record(dict(row, timestamp_quality=assessments.get(message)))
        quality[decision.quality] += 1
        if decision.eligible:
            timestamps[message] = decision.timestamp

    senders, recipients = defaultdict(set), defaultdict(set)
    associations = defaultdict(set)
    for row in tables["edges"]:
        if row["src_id"] not in messages:
            continue
        kind, source, target = row["rel_type"], row["src_id"], row["dst_id"]
        associations[kind].add(source)
        if kind == "SENT_BY":
            senders[source].add(target)
        elif kind == "SENT_TO":
            recipients[source].add(target)
    groups = {role: defaultdict(set) for role in ("sender", "recipient", "sender_recipient_pair")}
    for message in timestamps:
        for sender in senders[message]:
            groups["sender"][sender].add(message)
            for recipient in recipients[message]:
                groups["sender_recipient_pair"][sender, recipient].add(message)
        for recipient in recipients[message]:
            groups["recipient"][recipient].add(message)
    auth_per_message = {message: sum(kinds.values()) for message, kinds in auth.items()}
    long = {role: trajectories(group, timestamps, Counter(auth_per_message),
                               joint_messages if context_available else None)
            for role, group in groups.items()}
    label_types = {"label", "email type", "phishing", "attack_scenario"}
    annotations = [row for row in tables["annotations"] if row["subject_id"] in messages
                   and row["annotation_type"].lower() in label_types]
    # Export only known categorical labels. Scenario text can contain source identifiers.
    labels = Counter()
    for row in annotations:
        value = str(json.loads(row["value_json"])).lower()
        label = ("scenario_annotation" if row["annotation_type"].lower() == "attack_scenario"
                 else value if value in {"safe email", "phishing email", "0", "1", "benign", "malicious"}
                 else "other_label")
        labels[label] += 1
    measurements = {
        "messages": len(messages), "labeled_messages": len({r["subject_id"] for r in annotations}),
        "label_distribution": dict(labels), "sender_messages": len(associations["SENT_BY"]),
        "recipient_messages": len(associations["SENT_TO"]), "timestamp_messages": timestamp_count,
        "timestamp_quality": dict(quality), "strict_eligible_messages": len(timestamps),
        "strict_event_time_span": [min(timestamps.values()).isoformat(), max(timestamps.values()).isoformat()] if timestamps else None,
        "url_messages": len(associations["CONTAINS_URL"]), "attachment_messages": len(associations["HAS_ATTACHMENT"]),
        "reply_messages": len(associations["REPLY_TO"]),
        "infrastructure_messages": len(set().union(*(associations[key] for key in ("USES_IP", "SIGNED_BY", "RESOLVES_TO")))),
        "provenance_evidence_classes": dict(Counter(row["evidence_class"] for row in tables["provenance"])),
        "messages_with_repeated_sender_id": len(set().union(*(m for m in groups["sender"].values() if len(m) > 1))),
        "messages_with_repeated_recipient_id": len(set().union(*(m for m in groups["recipient"].values() if len(m) > 1))),
    }
    auth_rows = []
    for mechanism in AUTH:
        kind = mechanism + "_RESULT"
        auth_rows.append({
            "dataset": dataset, "snapshot": snapshot, "mechanism": mechanism,
            "reported_observations": sum(rows[kind] for rows in auth.values()),
            "messages_with_report": len(auth_messages[kind]),
            "strict_eligible_observations": sum(auth[m][kind] for m in timestamps if m in auth),
            "messages_with_any_report_header": schema["header_presence_counts"].get("any_report_header"),
            "arc_seal_header_messages": schema["header_presence_counts"].get("arc-seal"),
            "alignment_observations_all_mechanisms": alignment,
            "trusted_observations": None,
        })
    return {
        "dataset": dataset, "snapshot": snapshot, "source": manifest.source_uri,
        "license": manifest.license_name, "license_text_verified": bool(manifest.license_text_hash),
        "adapter_version": manifest.adapter_version, "mapping_profile_version": manifest.mapping_profile_version,
        "artifact_checksums_verified": len(manifest.artifacts), "canonical_tables": sorted(TABLE_COLUMNS),
        "canonical_basis": "historical frozen materialization",
        "source_schema": schema, "measurements": measurements,
    }, long, auth_rows


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows({key: json.dumps(value, sort_keys=True) if isinstance(value, (dict, list))
                          else value for key, value in row.items()} for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=ROOT / "results/cyberdynamics_handoff")
    args = parser.parse_args()
    sources = json.loads(STATUS.read_text(encoding="utf-8"))
    audits, longitudinal, authentication = [], [], []
    for dataset in DATASETS:
        metadata = sources[dataset]
        if dataset not in PINNED:
            audits.append({"dataset": dataset, "status": metadata["status"],
                           "source": metadata["source"], "usage": metadata["usage"], "measurements": None,
                           "capabilities": {"local_snapshot": "UNAVAILABLE",
                                            "longitudinal_continuity": metadata["status"]
                                            if dataset.startswith("cambridge_") else "UNKNOWN"}})
            continue
        try:
            audit, groups, auth = audit_snapshot(args.snapshot_root, dataset, PINNED[dataset])
        except (ValueError, OSError, zipfile.BadZipFile, pl.exceptions.PolarsError) as exc:
            parser.error(f"{dataset}/{PINNED[dataset]} audit failed: {exc}")
        audit.update(status=metadata["status"], usage=metadata["usage"])
        m = audit["measurements"]
        audit["capabilities"] = {
            name: ("PARTIALLY_OBSERVED" if m[name] else "UNAVAILABLE")
            for name in ("sender_messages", "recipient_messages", "timestamp_messages",
                         "messages_with_repeated_sender_id", "messages_with_repeated_recipient_id",
                         "url_messages", "attachment_messages", "reply_messages", "infrastructure_messages")
        }
        audit["capabilities"]["labels"] = "SUPPORTED_AND_VALIDATED" if m["labeled_messages"] else "UNAVAILABLE"
        audit["capabilities"]["longitudinal_continuity"] = "UNKNOWN" if m["strict_eligible_messages"] else "UNAVAILABLE"
        audit["capabilities"].update({
            f"{row['mechanism'].lower()}_reports": "PARTIALLY_OBSERVED" if row["reported_observations"] else "UNAVAILABLE"
            for row in auth
        })
        audits.append(audit)
        longitudinal.extend({"dataset": dataset, "snapshot": PINNED[dataset], "scope": key, **value}
                            for key, value in groups.items())
        authentication.extend(auth)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "email_dataset_capability_audit.json").write_text(
        json.dumps(audits, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    write_csv(args.output / "email_dataset_capability_audit.csv", audits)
    write_csv(args.output / "email_longitudinal_readiness.csv", longitudinal)
    write_csv(args.output / "email_authentication_coverage.csv", authentication)
    write_csv(args.output / "email_acquisition_status.csv",
              [{"dataset": dataset, **sources[dataset]} for dataset in DATASETS])


if __name__ == "__main__":
    main()
