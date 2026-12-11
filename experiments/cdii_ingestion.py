"""Chunked canonical ingestion and aggregate-only validation."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
import re

import polars as pl

from csts.domains.email.adapters import DATASET_POLICIES, _map_parsed
from csts.domains.email.bundle import EmailCSTSBundle
from csts.domains.email.identity import normalize_message_id
from csts.domains.email.parser import parse_eml
from csts.core.provenance import EvidenceClass
from csts.storage import TABLE_COLUMNS


def records(dataset, staging):
    if dataset == "enron" and staging.is_file():
        import tarfile
        from experiments.cdii_archive import MAX_EXPANSION, MAX_MEMBER, MAX_MEMBERS, safe_member
        count = size = 0
        with tarfile.open(staging, "r|gz") as archive:
            for member in archive:
                safe_member(member.name if member.isdir() else member.name + ".eml")
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError("archive contains a link or special file")
                count += 1
                size += member.size
                if count > MAX_MEMBERS or size > MAX_EXPANSION or member.size > MAX_MEMBER:
                    raise ValueError("archive limits exceeded")
                if member.name.startswith("maildir/"):
                    with archive.extractfile(member) as handle:
                        yield member.name + ".eml", handle.read(), {}, None
        return
    if dataset == "phishing_pot" and staging.is_file():
        import zipfile
        from experiments.cdii_archive import MAX_MEMBER, safe_member
        with zipfile.ZipFile(staging) as archive:
            for member in sorted(archive.infolist(), key=lambda item: item.filename):
                if member.is_dir() or not member.filename.lower().endswith(".eml"):
                    continue
                safe_member(member.filename)
                if member.file_size > MAX_MEMBER:
                    raise ValueError("archive member size limit exceeded")
                yield member.filename, archive.read(member), {}, None
        return
    if dataset in {"enron", "phishing_pot"}:
        for path in sorted(staging.rglob("*.eml")):
            yield path.relative_to(staging).as_posix(), path.read_bytes(), {}, None
        return
    if dataset not in {"phishing_merged_2025", "llm_phishing_2026"}:
        raise ValueError("no validated adapter for this export")
    paths = ([staging / "Merged_Dataset.csv"] if dataset == "phishing_merged_2025"
             else sorted(staging.rglob("*_corpus_sampled.csv")))
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not {"body", "label"} <= set(reader.fieldnames or ()):
                raise ValueError("unsupported CSV schema: expected body and label")
            for number, row in enumerate(reader):
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("CSV row width differs from declared schema")
                text = row.get("body") or row.get("text") or ""
                labels = {key: row[key] for key in ("label", "source", "model", "category")
                          if row.get(key)}
                # Treat source text as a literal body. CSV contains no authoritative headers.
                raw = b"Content-Type: text/plain; charset=utf-8\n\n" + text.encode("utf-8")
                evidence = (EvidenceClass.SYNTHETIC if dataset == "llm_phishing_2026" and "llm_corpus" in path.name else
                            EvidenceClass.OBSERVED)
                yield f"{path.name}:{number}", raw, labels, evidence


def text_overlap(csv_sets):
    """Count matching text and template fingerprints without exporting identifiers."""
    hashes = {}
    templates = {}
    for dataset, files in csv_sets.items():
        fingerprints = set()
        template_members = defaultdict(set)
        for path in files:
            with path.open(encoding="utf-8-sig", newline="") as handle:
                for row in csv.DictReader(handle):
                    text = row.get("body") or row.get("text") or row.get("Email Text") or ""
                    if text.strip():
                        normalized = re.sub(r"\s+", " ", text.casefold()).strip()
                        fingerprint = hashlib.sha256(normalized.encode()).digest()
                        fingerprints.add(fingerprint)
                        skeleton = re.sub(r"https?://\S+|\b[\w.+-]{1,64}@[\w.-]{1,253}\b|\b\d+\b",
                                          " <value> ", normalized)
                        skeleton = " ".join(skeleton.split())
                        if skeleton.count(" ") >= 12:
                            template_members[hashlib.sha256(skeleton.encode()).digest()].add(fingerprint)
        hashes[dataset] = fingerprints
        templates[dataset] = template_members
    from itertools import combinations
    rows = []
    for left, right in combinations(sorted(hashes), 2):
        common = templates[left].keys() & templates[right].keys()
        candidates = sum(len(templates[left][key] | templates[right][key]) > 1 for key in common)
        rows.append({"dataset": left, "comparison_dataset": right,
                     "exact_normalized_text_overlap": len(hashes[left] & hashes[right]),
                     "distinct_texts_left": len(hashes[left]), "distinct_texts_right": len(hashes[right]),
                     "near_duplicate_template_candidates": candidates,
                     "near_duplicate_status": "TEMPLATE_HEURISTIC"})
    return rows


def _schema(table):
    return {column: (pl.Float64 if column == "confidence" else pl.String)
            for column in TABLE_COLUMNS[table]}


def ingest_batches(dataset, snapshot, staging, destination, *, limit=None, batch_size=2000):
    if batch_size < 1 or (limit is not None and limit < 1):
        raise ValueError("batch size and limit must be positive")
    privacy, default_evidence = DATASET_POLICIES[dataset]
    destination.mkdir(parents=True, exist_ok=False)
    chunks = destination / "_chunks"
    chunks.mkdir()
    seen_ids, seen_bytes = {}, set()
    stats = Counter(exact_duplicates=0, deduplicated_records=0, conflicting_message_ids=0)
    labels = Counter()
    sources = Counter()
    origins = Counter()
    bundle = EmailCSTSBundle()

    def flush():
        index = stats["batches"]
        for table in TABLE_COLUMNS:
            rows = getattr(bundle, table)
            pl.DataFrame(rows, schema=_schema(table), strict=False).write_parquet(
                chunks / f"{table}-{index:06d}.parquet")
        stats["batches"] += 1

    for record, raw, annotations, evidence in records(dataset, staging):
        if limit is not None and stats["source_records"] >= limit:
            break
        stats["source_records"] += 1
        digest = hashlib.sha256(raw).digest()
        if digest in seen_bytes:
            stats["exact_duplicates"] += 1
            if dataset == "enron":
                stats["deduplicated_records"] += 1
                continue
        seen_bytes.add(digest)
        parsed = parse_eml(raw)
        stats["parsed_messages"] += 1
        stats["reply_to_header_messages"] += bool(parsed.reply_to)
        stats["thread_header_messages"] += any(
            line.lower().startswith(("in-reply-to:", "references:"))
            for line in parsed.raw_headers.splitlines())
        stats["auth_header_messages"] += bool(parsed.authentication_results)
        normalized = normalize_message_id(parsed.message_id)
        if normalized and normalized in seen_ids and seen_ids[normalized] != digest:
            stats["conflicting_message_ids"] += 1
            parsed.message_id = None
        if normalized:
            seen_ids.setdefault(normalized, digest)
        if "label" in annotations:
            label = str(annotations["label"]).strip().lower()
            label = {"0.0": "0", "1.0": "1"}.get(label, label)
            labels[label if label in {"0", "1", "safe", "benign", "phishing", "spam"} else "other"] += 1
        if "source" in annotations:
            sources[str(annotations["source"])] += 1
        if "model" in annotations:
            origins[str(annotations["model"])] += 1
        _map_parsed(bundle, parsed, raw, dataset=dataset, snapshot=snapshot, source_record_id=record,
                    privacy=privacy, evidence_class=evidence or default_evidence, labels=annotations)
        if len(bundle.artifacts) >= batch_size:
            flush()
            bundle = EmailCSTSBundle()
    if not stats["parsed_messages"]:
        raise ValueError("no supported source records")
    if bundle.artifacts:
        flush()
    for table in TABLE_COLUMNS:
        files = sorted(chunks.glob(f"{table}-*.parquet"))
        pl.scan_parquet(files).unique(maintain_order=True).sink_parquet(destination / f"{table}.parquet")
        for path in files:
            path.unlink()
    chunks.rmdir()
    result = dict(stats, label_counts=dict(labels), distinct_body_or_message_hashes=len(seen_bytes),
                  distinct_source_categories=len(sources), distinct_model_categories=len(origins))
    (destination / "ingestion.json").write_text(json.dumps(result, sort_keys=True), encoding="utf-8")
    return result


def profile(directory):
    scans = {}
    for table, columns in TABLE_COLUMNS.items():
        scan = pl.scan_parquet(directory / f"{table}.parquet")
        if scan.collect_schema().names() != columns:
            raise ValueError(f"canonical schema mismatch in {table}")
        scans[table] = scan
    counts = {table: scan.select(pl.len()).collect().item() for table, scan in scans.items()}
    ids = scans["entities"].select("entity_id").unique()
    prov = scans["provenance"].select("provenance_id").unique()
    references = [
        (scans["edges"], "src_id", ids, "entity_id"), (scans["edges"], "dst_id", ids, "entity_id"),
        (scans["observations"], "subject_id", ids, "entity_id"),
        (scans["annotations"], "subject_id", ids, "entity_id"),
        (scans["provenance"], "raw_artifact_ref", scans["artifacts"].select("artifact_id"), "artifact_id"),
    ]
    references.extend((scans[table], "provenance_id", prov, "provenance_id")
                      for table in ("entities", "edges", "observations", "annotations", "attribute_history"))
    for scan, field, target, key in references:
        left = scan.select(pl.col(field).cast(pl.String))
        right = target.select(pl.col(key).cast(pl.String))
        if left.join(right, left_on=field, right_on=key, how="anti").select(pl.len()).collect().item():
            raise ValueError(f"unresolved canonical reference: {field}")
    observations = scans["observations"]
    qualities = Counter()
    for value in observations.filter(pl.col("observation_type") == "TIMESTAMP_QUALITY").select("value_json").collect().to_series():
        qualities[json.loads(value)["quality"]] += 1
    mechanism = dict(observations.filter(pl.col("observation_type").str.ends_with("_RESULT")
                                         & (pl.col("observability") == "OBSERVED"))
                     .group_by("observation_type").len().collect().iter_rows())
    from csts.temporal.policy import assess_record
    from experiments.audit_email_readiness import trajectories
    auth_counts = Counter()
    compatible = defaultdict(set)
    has_context = False
    for row in observations.filter(pl.col("observation_type").str.ends_with("_RESULT")
                                   & (pl.col("observability") == "OBSERVED")).collect().iter_rows(named=True):
        payload = json.loads(row["value_json"])
        if payload.get("result") is None:
            continue
        auth_counts[row["subject_id"]] += 1
        if payload.get("receiver") and payload.get("authentication_context"):
            has_context = True
            key = (row["subject_id"], row["provenance_id"], payload["receiver"], payload["authentication_context"])
            compatible[key].add((row["observation_type"], payload["result"]))
    joint = {key[0] for key, outcomes in compatible.items()
             if all(sum(kind == required for kind, _ in outcomes) == 1
                    for required in ("SPF_RESULT", "DKIM_RESULT"))}
    times = {}
    for row in observations.filter(pl.col("observation_type") == "TIMESTAMP_QUALITY").collect().iter_rows(named=True):
        decision = assess_record(row)
        if decision.eligible:
            times[row["subject_id"]] = decision.timestamp
    associations = {"SENT_BY": defaultdict(set), "SENT_TO": defaultdict(set)}
    for source, target, kind in scans["edges"].filter(
        pl.col("rel_type").is_in(list(associations))
    ).select("src_id", "dst_id", "rel_type").collect().iter_rows():
        associations[kind][source].add(target)
    groups = {role: defaultdict(set) for role in ("sender", "recipient", "pair")}
    for message in times:
        for sender in associations["SENT_BY"].get(message, ()):
            groups["sender"][sender].add(message)
            for recipient in associations["SENT_TO"].get(message, ()):
                groups["pair"][sender, recipient].add(message)
        for recipient in associations["SENT_TO"].get(message, ()):
            groups["recipient"][recipient].add(message)
    longitudinal = {role: trajectories(group, times, auth_counts, joint if has_context else None)
                    for role, group in groups.items()}
    return {
        "canonical_counts": counts, "referential_integrity": "PASS",
        "canonical_payload_bytes": sum((directory / f"{table}.parquet").stat().st_size for table in TABLE_COLUMNS),
        "canonical_messages": scans["entities"].filter(pl.col("entity_type") == "EmailMessage")
        .select(pl.col("entity_id").n_unique()).collect().item(),
        "timestamp_quality_observations": dict(qualities), "authentication_observations": mechanism,
        "strict_authentication_reports": sum(auth_counts[message] for message in times),
        "strict_compatible_spf_dkim_messages": len(joint & times.keys()) if has_context else None,
        "unique_senders": len(set().union(*associations["SENT_BY"].values())),
        "unique_recipients": len(set().union(*associations["SENT_TO"].values())),
        "strict_eligible_messages": len(times),
        "event_span": [min(times.values()).isoformat(), max(times.values()).isoformat()] if times else None,
        "longitudinal": longitudinal,
        "reply_edges": scans["edges"].filter(pl.col("rel_type") == "REPLY_TO").select(pl.len()).collect().item(),
        "infrastructure_edges": scans["edges"].filter(pl.col("rel_type").is_in(
            ["SIGNED_BY", "USES_IP", "ANNOUNCED_BY", "RESOLVES_TO"])).select(pl.len()).collect().item(),
        "evidence_classes": dict(scans["provenance"].group_by("evidence_class").len().collect().iter_rows()),
        "verified_continuous_recording": False,
        "independently_annotated_security_episodes": None,
        "verified_pre_episode_coverage": None,
        "verified_post_episode_coverage": None,
    }


def state_smoke(directory, dataset, snapshot, *, export_root=None):
    """Exercise a bounded canonical message neighborhood and persist its views."""
    from datetime import timedelta
    from csts.domains.email import (build_authentication_state, build_domain_state, build_message_state,
                                    build_email_motif_state, build_mailbox_state,
                                    build_recipient_state, build_sender_recipient_state, build_sender_state)
    from csts.learning import TraceMetadata, to_temporal_traces
    from dataclasses import replace
    from csts.storage import read_learning_objects, write_learning_objects
    from csts.temporal.policy import assess_record

    scan = pl.scan_parquet(directory / "entities.parquet")
    candidates = scan.filter(pl.col("entity_type") == "EmailMessage").sort("entity_id").limit(256)
    message = next((row for row in candidates.collect().iter_rows(named=True)
                    if assess_record(row).eligible), None)
    if message is None:
        return {"state_smoke_status": "NO_ELIGIBLE_MESSAGE_IN_SAMPLE"}
    mid = message["entity_id"]
    start = assess_record(message).timestamp
    end = start + timedelta(microseconds=1)
    edge_scan = pl.scan_parquet(directory / "edges.parquet")
    edges = edge_scan.filter(pl.col("src_id") == mid).collect().to_dicts()
    senders = sorted({r["dst_id"] for r in edges if r["rel_type"] == "SENT_BY"})
    recipients = sorted({r["dst_id"] for r in edges if r["rel_type"] == "SENT_TO"})
    domains = edge_scan.filter(pl.col("src_id").is_in(senders + recipients)
                               & (pl.col("rel_type") == "USES_DOMAIN")
                               & (pl.col("provenance_id") == message["provenance_id"])).collect().to_dicts()
    edges.extend(domains)
    observations = pl.scan_parquet(directory / "observations.parquet").filter(
        pl.col("subject_id") == mid).collect().to_dicts()
    args = (start, end, edges, observations)
    scope = dict(dataset=dataset, snapshot=snapshot, entities=[message])
    states = [build_message_state(mid, *args, dataset=dataset, snapshot=snapshot)]
    if senders:
        states.extend([build_sender_state(senders[0], *args, **scope),
                       build_mailbox_state(senders[0], *args, **scope),
                       build_email_motif_state("sender_fan_out", senders[0], *args, **scope)])
    if recipients:
        states.append(build_recipient_state(recipients[0], *args, **scope))
    if senders and recipients:
        states.append(build_sender_recipient_state(senders[0], recipients[0], *args, **scope))
    if domains:
        states.append(build_domain_state(domains[0]["dst_id"], *args, **scope))
    if any(row["observability"] == "OBSERVED" and row["observation_type"].endswith("_RESULT")
           for row in observations):
        states.append(build_authentication_state(mid, *args, **scope))
    if not states:
        return {"state_smoke_status": "NO_SUPPORTED_SCOPE_IN_SAMPLE"}
    repeated = edge_scan.filter(pl.col("rel_type") == "SENT_BY").group_by("dst_id").agg(
        pl.col("event_time").drop_nulls().n_unique().alias("instants")).filter(pl.col("instants") > 1).sort(
        ["instants", "dst_id"], descending=[True, False]).limit(1).collect()
    if repeated.height:
        sender = repeated["dst_id"][0]
        sender_edges = edge_scan.filter((pl.col("rel_type") == "SENT_BY")
                                        & (pl.col("dst_id") == sender)).collect().to_dicts()
        ordered = {}
        for row in sender_edges:
            decision = assess_record(row)
            if decision.eligible:
                previous = ordered.get(decision.timestamp)
                if previous is None or row["src_id"] < previous["src_id"]:
                    ordered[decision.timestamp] = row
        for instant, row in sorted(ordered.items())[:3]:
            state = build_sender_state(sender, instant, instant + timedelta(microseconds=1),
                                       [row], dataset=dataset, snapshot=snapshot)
            states.append(replace(state, trace_metadata=TraceMetadata(
                dataset=dataset, snapshot=snapshot, recording_segment="sampled_sender_history",
                temporal_policy="strict/1")))
    export_root = export_root or directory.parent
    export_root.mkdir(parents=True, exist_ok=True)
    path = export_root / f"{dataset}-{directory.name}--smoke.json"
    write_learning_objects(path, states)
    loaded, traces = read_learning_objects(path)
    if {obj.object_id: obj for obj in loaded} != {obj.object_id: obj for obj in states}:
        raise ValueError("state smoke round-trip mismatch")
    return {"state_smoke_status": "PASS", "state_objects": len(loaded),
            "traces": len(to_temporal_traces(states)),
            "adjacency": sum(len(trace["adjacency"]) for trace in traces),
            "continuous_adjacency": sum(len(trace["transitions"]) for trace in traces),
            "multi_observation_traces": sum(trace["length"] > 1 for trace in traces)}
