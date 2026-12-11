"""Integrate Phishing Pot aggregates while preserving the verified five-corpus checkpoint."""
import argparse
import csv
import json
from pathlib import Path

from experiments.acquire_cdii_email_portfolio import DEFAULT_REPORT
from experiments.audit_email_readiness import write_csv

BASE = "97a9e9dbe573d57ed419cf9c5497e5139725c344"
DATASET = "phishing_pot"


def csv_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def replace_row(rows, replacement):
    return [replacement if row["dataset"] == DATASET else row for row in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acquisition", type=Path, required=True)
    parser.add_argument("--validation", type=Path, required=True)
    parser.add_argument("--overlap", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    output = args.report_dir
    path = output / "acquisition_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    source = json.loads((args.acquisition / path.name).read_text(encoding="utf-8"))
    validation = json.loads((args.validation / "phishing_pot_validation.json").read_text(encoding="utf-8"))
    status, = source["statuses"]
    artifact, = source["inventory"]
    status.update(noncommercial_research_confirmed=True, campaign_transferred_bytes=artifact["bytes"])
    manifest.update(integration_base_commit=BASE, historical_five_corpus_canonical_messages=808362)
    manifest["statuses"] = replace_row(manifest["statuses"], status)
    manifest["inventory"] = replace_row(manifest["inventory"], artifact)
    manifest["canonical"] = replace_row(manifest["canonical"], validation)
    manifest["canonical_message_total"] = sum(row.get("canonical_messages", 0) for row in manifest["canonical"])
    manifest["campaign_transferred_bytes"] = sum(row.get("campaign_transferred_bytes", 0)
                                                 for row in manifest["statuses"])
    auth = dict(dataset=DATASET, evidence_scope="FULL", **validation["authentication"])
    manifest["authentication_by_dataset"] = replace_row(manifest["authentication_by_dataset"], auth)
    for filename, key in (("acquisition_status", "statuses"), ("snapshot_inventory", "inventory"),
                          ("canonical_ingestion_summary", "canonical"),
                          ("authentication_coverage", "authentication_by_dataset")):
        write_csv(output / f"{filename}.csv", manifest[key])

    endpoint = output / "endpoint_probe_results.csv"
    probe, = csv_rows(args.acquisition / endpoint.name)
    probe["status"] = "AVAILABLE_AUTHORIZED"
    write_csv(endpoint, replace_row(csv_rows(endpoint), probe))
    schema_path = output / "source_schema_inventory.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    detected = json.loads((args.acquisition / schema_path.name).read_text(encoding="utf-8"))[DATASET]
    schema[DATASET] = {**detected, "header_message_counts": validation["header_message_counts"]}
    schema_path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    capability = dict(dataset=DATASET, coverage_scope="FULL", scope_distributions=validation["scope_distributions"],
                      strict_eligible_messages=validation["strict_eligible_messages"],
                      observed_timestamp_span=validation["event_span"],
                      recipient_identity_status=validation["recipient_identity_status"])
    for filename in ("longitudinal_capability", "trajectory_feasibility"):
        report_path = output / f"{filename}.csv"
        write_csv(report_path, replace_row(csv_rows(report_path), capability))

    scales = csv_rows(args.validation / "phishing_pot_temporal_scale_feasibility.csv")
    smoke = dict(dataset=DATASET, input_scope="FULL", measurement_scope="REPRESENTATIVE_SAMPLE",
                 state_smoke_status=validation["neighborhood_smoke"]["state_smoke_status"], verified_continuous_adjacencies=0,
                 neighborhood_states=validation["neighborhood_smoke"].get("state_objects", 0))
    for field in ("valid_states", "multi_observation_histories", "temporal_adjacencies"):
        smoke[field] = sum(int(row.get(field) or 0) for row in scales)
    smoke_path = output / "state_smoke_test_summary.csv"
    write_csv(smoke_path, replace_row(csv_rows(smoke_path), smoke))
    overlap_path = output / "dataset_overlap_audit.csv"
    previous = [row for row in csv_rows(overlap_path) if row["dataset"] != DATASET
                and row.get("audit_scope") != "SIX_CORPORA"]
    for row in previous:
        row["audit_scope"] = "HISTORICAL"
    latest = [dict(audit_scope="SIX_CORPORA", **row) for row in csv_rows(args.overlap)]
    write_csv(overlap_path, previous + latest)
    manifest["six_corpus_overlap"] = latest
    for artifact_path in args.validation.glob("phishing_pot_*"):
        (output / artifact_path.name).write_bytes(artifact_path.read_bytes())
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
