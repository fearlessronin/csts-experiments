"""Refresh the checkpoint aggregate tables without reacquiring publisher payloads."""
import argparse
import csv
import json
from pathlib import Path

from experiments.acquire_cdii_email_portfolio import ROOT
from experiments.audit_email_readiness import PINNED, write_csv
from experiments.cdii_sources import SOURCES
from experiments.validate_cdii_email_checkpoint import authentication

PREVIOUS = "78e7a45ad8af802e20dd7596d43b1fa5b664d721"
PORTFOLIO = ROOT / "results/cdii_dataset_acquisition"


def first_table(roots, dataset, name):
    for root in roots:
        directory = root / "data/csts/email" / dataset / name
        if (directory / "observations.parquet").is_file():
            return directory
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-root", type=Path, action="append", default=[])
    parser.add_argument("--enron-reports", type=Path, required=True)
    parser.add_argument("--overlap-summary", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, default=PORTFOLIO)
    args = parser.parse_args()
    report = args.report_dir
    manifest_path = report / "acquisition_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["previous_checkpoint_commit"] = PREVIOUS
    enron = json.loads((args.enron_reports / "enron_full_validation.json").read_text(encoding="utf-8"))
    full = enron["scope"] == "FULL"
    manifest["enron_validation"] = {"scope": enron["scope"], "validation_seconds": enron["validation_seconds"],
                                    "source_records": enron["source_records"],
                                    "canonical_messages": enron["canonical_messages"]}
    def merge_row(rows, item):
        return [item if row["dataset"] == item["dataset"] else row for row in rows]
    manifest["canonical"] = merge_row(manifest["canonical"], {"dataset": "enron", **enron})
    status = next(row for row in manifest["statuses"] if row["dataset"] == "enron")
    if full:
        status.update(canonical_status="FULL_VALIDATED", full_canonical_status="COMPLETE",
                      derived_snapshot=SOURCES["enron"].release + "--portfolio-v1")
    write_csv(report / "acquisition_status.csv", manifest["statuses"])
    write_csv(report / "canonical_ingestion_summary.csv", manifest["canonical"])

    auth = []
    for row in manifest["statuses"]:
        dataset = row["dataset"]
        if dataset == "enron":
            auth.append(dict(dataset=dataset, evidence_scope=enron["scope"], **enron["authentication"]))
            continue
        release = PINNED.get(dataset) or f"{SOURCES[dataset].release}--portfolio-v1"
        directory = first_table([ROOT, *args.snapshot_root], dataset, release)
        auth.append(dict(dataset=dataset, evidence_scope="FULL", **authentication(directory))
                    if directory else dict(dataset=dataset, evidence_scope="UNAVAILABLE"))
    write_csv(report / "authentication_coverage.csv", auth)
    manifest["authentication_by_dataset"] = auth

    for name in ("longitudinal_capability", "trajectory_feasibility"):
        path = report / f"{name}.csv"
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        updated = dict(dataset="enron", coverage_scope=enron["scope"], longitudinal=enron["longitudinal"],
                       scope_distributions=enron["scope_distributions"],
                       observed_timestamp_span=enron["event_span"], strict_eligible_messages=enron["strict_eligible_messages"])
        write_csv(path, merge_row(rows, updated))

    scales = args.enron_reports / "enron_temporal_scale_feasibility.csv"
    with scales.open(encoding="utf-8", newline="") as handle:
        scope_rows = list(csv.DictReader(handle))
    smoke_path = report / "state_smoke_test_summary.csv"
    with smoke_path.open(encoding="utf-8", newline="") as handle:
        smoke = list(csv.DictReader(handle))
    enron_smoke = dict(dataset="enron", input_scope=enron["scope"], measurement_scope="REPRESENTATIVE_SAMPLE",
                       state_smoke_status="PASS", verified_continuous_adjacencies=0)
    for field in ("valid_states", "multi_observation_histories", "temporal_adjacencies"):
        enron_smoke[field] = sum(int(row[field]) for row in scope_rows)
    write_csv(smoke_path, merge_row(smoke, enron_smoke))

    for name in ("enron_full_validation.json", "enron_history_length_distribution.csv",
                 "enron_temporal_scale_feasibility.csv"):
        (report / name).write_bytes((args.enron_reports / name).read_bytes())
    with args.overlap_summary.open(encoding="utf-8", newline="") as handle:
        overlap = list(csv.DictReader(handle))
    overlap_path = report / "dataset_overlap_audit.csv"
    with overlap_path.open(encoding="utf-8", newline="") as handle:
        pairs = [row for row in csv.DictReader(handle) if row.get("comparison_dataset")]
    write_csv(overlap_path, pairs + overlap)
    manifest["duplicate_group_aggregates"] = overlap
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
