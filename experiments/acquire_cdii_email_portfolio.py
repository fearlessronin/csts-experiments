"""Probe, freeze and optionally ingest the CD-II email portfolio."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
from contextlib import contextmanager
import shutil
import subprocess
import tarfile
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4
import zipfile
from polars.exceptions import PolarsError

from csts.domains.email.catalog import DATASETS
from csts.domains.email.snapshot import SnapshotManifest, sha256_file, verify_snapshot, write_snapshot_manifest
from experiments.audit_email_readiness import PINNED, raw_schema, write_csv
from experiments.cdii_archive import extract_data
from experiments.cdii_ingestion import ingest_batches, profile, state_smoke, text_overlap
from experiments.cdii_sources import SOURCES

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "data/staged/cdii-acquisition"
DEFAULT_REPORT = ROOT / "results/cdii_dataset_acquisition"


@contextmanager
def acquisition_lock(dataset):
    locks = STAGE / "locks"
    locks.mkdir(parents=True, exist_ok=True)
    path = locks / f"{dataset}.lock"
    with path.open("x", encoding="utf-8") as handle:
        import os
        handle.write(str(os.getpid()))
    try:
        yield
    finally:
        path.unlink()


def probe(dataset, source):
    item = dict(dataset=dataset, publisher=source.publisher, endpoint=source.endpoint,
                release=source.release, license=source.license, published_md5=source.md5,
                probe_timestamp=datetime.now(timezone.utc).isoformat(), access_restriction=source.gate)
    for method in ("HEAD", "GET"):
        try:
            headers = {"Range": "bytes=0-511"} if method == "GET" else {}
            with urlopen(Request(source.endpoint, method=method, headers=headers), timeout=12) as response:
                if method == "GET":
                    response.read(512)
                item.update(http_status=response.status, method=method,
                            redirect_destination=response.url.split("?")[0],
                            content_type=response.headers.get("Content-Type"),
                            content_length=response.headers.get("Content-Length"),
                            content_range=response.headers.get("Content-Range"),
                            authentication_required=source.gate == "AUTHORIZATION_REQUIRED",
                            status=source.gate or "AVAILABLE_PUBLIC")
                return item
        except HTTPError as exc:
            item.update(http_status=exc.code, reason=f"HTTP {exc.code}", method=method,
                        authentication_required=exc.code == 401 or source.gate == "AUTHORIZATION_REQUIRED",
                        status=source.gate or ("AUTHORIZATION_REQUIRED" if exc.code == 401 else "ENDPOINT_UNAVAILABLE"))
        except (URLError, TimeoutError, OSError) as exc:
            item.update(reason=type(exc).__name__, method=method, status=source.gate or "NETWORK_BLOCKED")
    return item


def verify_download(path, source):
    if source.size and path.stat().st_size != source.size:
        raise ValueError("partial download or publisher size mismatch")
    if source.md5:
        digest = hashlib.md5(usedforsecurity=False)
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != source.md5:
            raise ValueError("published MD5 mismatch")
    with path.open("rb") as handle:
        prefix = handle.read(512)
    if source.filename.endswith(".zip") and not zipfile.is_zipfile(path):
        raise ValueError("invalid ZIP")
    if source.filename.endswith(".tar.gz") and not prefix.startswith(b"\x1f\x8b"):
        raise ValueError("invalid gzip archive")
    if source.filename.endswith(".csv") and (not prefix or prefix.lstrip().startswith(b"<")):
        raise ValueError("invalid CSV payload")


def download(source, directory, resume):
    directory.mkdir(parents=True, exist_ok=True)
    final = directory / source.filename
    partial = final.with_suffix(final.suffix + ".part")
    if final.exists():
        verify_download(final, source)
        return final, 0
    if shutil.disk_usage(directory).free < max(1024**3, source.size * 4):
        raise OSError("insufficient disk space")
    before = partial.stat().st_size if partial.exists() else 0
    try:
        verify_download(partial, source)
        if not source.size and not source.md5:
            raise ValueError("no publisher size or digest for partial file")
        transferred = 0
    except (OSError, ValueError):
        command = ["curl.exe" if shutil.which("curl.exe") else "curl", "--fail", "--location",
                   "--proto", "=https", "--proto-redir", "=https", "--silent", "--show-error",
                   "--retry", "2", "--retry-max-time", "300", "--connect-timeout", "20",
                   "--max-time", "1200", "--output", str(partial)]
        options = ["--continue-at", "-"] if resume and before else []
        completed = subprocess.run(command + options + [source.endpoint], capture_output=True)
        if completed.returncode == 33 and options:
            completed = subprocess.run(command + [source.endpoint], capture_output=True)
            options = []
        if completed.returncode:
            raise OSError(f"download failed (curl exit {completed.returncode}); partial retained")
        verify_download(partial, source)
        transferred = partial.stat().st_size - (before if options else 0)
    partial.rename(final)
    return final, transferred


def freeze(dataset, source, artifact):
    target = ROOT / "data/raw" / dataset / source.release
    if target.exists():
        return verify_snapshot(target, dataset, source.release)
    temporary = STAGE / f"freeze-{uuid4().hex}"
    temporary.mkdir(parents=True)
    local = temporary / artifact.name
    shutil.copyfile(artifact, local)
    manifest = SnapshotManifest(dataset, DATASETS[dataset]["display_name"], source.publisher,
                                source.release, source.release, datetime.now(timezone.utc).isoformat(),
                                source.license, source.publisher, None,
                                [{"filename": local.name, "sha256": sha256_file(local)}],
                                f"{dataset}_adapter", "2", "2", "CD-II portfolio source artifact.")
    write_snapshot_manifest(temporary / "snapshot.json", manifest)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary.rename(target)
    return manifest


def inspect_schema(dataset, staging):
    if dataset == "enron" and staging.is_file():
        from experiments.cdii_ingestion import records
        from itertools import islice
        sample = list(islice(records(dataset, staging), 64))
        fields = set()
        from experiments.validate_email_schemas import _header_names
        for _, raw, _, _ in sample:
            fields.update(name for name in _header_names(raw)
                          if name and len(name) <= 64 and all(c.isascii() and (c.isalnum() or c == "-") for c in name))
        return {"format": "Maildir tar.gz", "sample_records": len(sample), "header_fields": sorted(fields)}
    fields = {}
    for path in sorted(staging.rglob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            fields[path.name] = next(csv.reader(handle), [])
    eml_count = sum(1 for _ in staging.rglob("*.eml"))
    schema = {"csv_fields": fields, "eml_files": eml_count}
    if dataset == "llm_phishing_2026":
        source_files = [key for key in fields if key.endswith("_corpus_sampled.csv")]
        schema["message_csv_supported"] = bool(source_files) and all(
            {"body", "label"} <= set(fields[key]) for key in source_files)
    return schema


def run_dataset(dataset, args, endpoint):
    source = SOURCES[dataset]
    status = dict(dataset=dataset, release=source.release, status=endpoint["status"], downloaded_bytes=0)
    inventory, schema, canonical = {}, {}, {}
    if dataset in PINNED:
        for root in [ROOT, *args.snapshot_root]:
            raw = root / "data/raw" / dataset / PINNED[dataset]
            if raw.exists():
                manifest = verify_snapshot(raw, dataset, PINNED[dataset])
                directory = root / "data/csts/email" / dataset / PINNED[dataset]
                from csts.storage import TABLE_COLUMNS
                available = all((directory / f"{name}.parquet").is_file() for name in TABLE_COLUMNS)
                status["status"] = "ALREADY_ACQUIRED"
                inventory = {"artifacts": manifest.artifacts, "canonical_tables_present": available}
                schema = raw_schema(raw, manifest)
                if args.profile and available:
                    canonical = profile(directory)
                    canonical["source_records"] = canonical["canonical_messages"]
                    status["canonical_status"] = "REUSED_VALIDATED"
                    if not (args.probe_only or args.dry_run):
                        status.update(state_smoke(directory, dataset, PINNED[dataset],
                                                  export_root=STAGE / "state-smoke"))
                return status, inventory, schema, canonical
        status["status"] = "LOCAL_SNAPSHOT_REQUIRED"
        return status, inventory, schema, canonical
    if args.probe_only or args.dry_run:
        return status, inventory, schema, canonical
    if source.gate and not (dataset == "phishing_pot" and args.confirm_noncommercial):
        if args.local_export and args.dataset == dataset and args.authorized_export:
            # Inventory the contract without granting canonical ingestion to restricted formats.
            status["status"] = "AUTHORIZED_EXPORT_SCHEMA_UNVERIFIED"
            schema = inspect_schema(dataset, args.local_export)
        return status, inventory, schema, canonical
    frozen = ROOT / "data/raw" / dataset / source.release
    if (not frozen.exists() and not args.local_export
            and endpoint["status"] in {"NETWORK_BLOCKED", "ENDPOINT_UNAVAILABLE"}):
        return status, inventory, schema, canonical
    if frozen.exists():
        manifest = verify_snapshot(frozen, dataset, source.release)
        artifact = frozen / manifest.artifacts[0]["filename"]
        verify_download(artifact, source)
        status["status"] = "ALREADY_ACQUIRED"
    elif args.local_export:
        if not args.local_export.is_file():
            raise ValueError("public local export must be the original publisher file")
        artifact = args.local_export
        verify_download(artifact, source)
    else:
        artifact, status["downloaded_bytes"] = download(source, STAGE / "downloads", args.resume)
    staging = STAGE / "extract" / f"{dataset}-{source.release}"
    if dataset == "enron":
        if endpoint.get("content_type") == "text/html":
            raise ValueError("unexpected HTML content type for the Enron archive")
        if not frozen.exists():
            import gzip
            from experiments.cdii_archive import MAX_EXPANSION
            expanded = 0
            with gzip.open(artifact, "rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    expanded += len(block)
                    if expanded > MAX_EXPANSION:
                        raise ValueError("gzip expansion limit exceeded")
        staging = artifact
    elif source.filename.endswith(".csv"):
        staging = artifact.parent
        if artifact.name != "Merged_Dataset.csv":
            raise ValueError("local merged CSV must use publisher filename")
    elif not staging.exists():
        if shutil.disk_usage(STAGE).free < 13 * 1024**3:
            raise OSError("insufficient disk space for bounded archive extraction")
        partial = staging.with_name(staging.name + f"-partial-{uuid4().hex}")
        extract_data(artifact, partial, dataset)
        partial.rename(staging)
    schema = inspect_schema(dataset, staging)
    if dataset == "phishing_pot":
        import hashlib
        license_text = next(staging.rglob("LICENSE")).read_bytes()
        if b"Attribution-NonCommercial 4.0 International" not in license_text:
            raise ValueError("pinned license does not match confirmed terms")
        schema["license_sha256"] = hashlib.sha256(license_text).hexdigest()
    if dataset == "phishing_pot":
        staging = artifact
    manifest = freeze(dataset, source, artifact)
    inventory = {"artifacts": manifest.artifacts, "bytes": artifact.stat().st_size,
                 "published_md5_verified": bool(source.md5)}
    if status["status"] != "ALREADY_ACQUIRED":
        status["status"] = "FROZEN"
    if dataset == "llm_phishing_2026" and not schema["message_csv_supported"]:
        status["status"] = "FEATURE_ONLY_BENCHMARK"
        return status, inventory, schema, canonical
    mapping_version = "portfolio-v2" if dataset == "phishing_pot" else "portfolio-v1"
    derived_version = f"{mapping_version}-sample-{args.limit}" if args.limit else mapping_version
    output = ROOT / "data/csts/email" / dataset / f"{source.release}--{derived_version}"
    if args.ingest and not output.exists():
        smoke = STAGE / "smoke" / f"{dataset}-{uuid4().hex}"
        smoke_stats = ingest_batches(dataset, source.release, staging, smoke, limit=64)
        profile(smoke)
        status["smoke_records"] = smoke_stats["parsed_messages"]
        print(f"{dataset}: bounded ingestion and referential checks passed", flush=True)
        partial = STAGE / "canonical" / f"{dataset}-partial-{uuid4().hex}"
        ingest_batches(dataset, source.release, staging, partial, limit=args.limit)
        profile(partial)
        output.parent.mkdir(parents=True, exist_ok=True)
        partial.rename(output)
    bounded = args.limit is not None
    if dataset == "enron" and args.profile and not args.ingest and not output.exists() and not bounded:
        samples = [path for path in output.parent.glob(f"{source.release}--portfolio-v1-sample-*")
                   if (path / "ingestion.json").is_file() and path.name.rsplit("-", 1)[-1].isdigit()]
        if samples:
            output = max(samples, key=lambda path: int(path.name.rsplit("-", 1)[-1]))
            bounded = True
    if output.exists() and (args.profile or args.ingest):
        canonical = profile(output)
        canonical.update(json.loads((output / "ingestion.json").read_text(encoding="utf-8")))
        status["canonical_status"] = "BOUNDED_VALIDATED" if bounded else "FULL_VALIDATED"
        status["derived_snapshot"] = output.name
        status.update(state_smoke(output, dataset, source.release))
    return status, inventory, schema, canonical


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--dataset", choices=sorted(DATASETS))
    selection.add_argument("--all-public", action="store_true")
    for flag in ("probe-only", "resume", "dry-run", "ingest", "profile", "confirm-noncommercial", "authorized-export"):
        parser.add_argument("--" + flag, action="store_true")
    parser.add_argument("--snapshot-root", type=Path, action="append", default=[])
    parser.add_argument("--local-export", type=Path)
    parser.add_argument("--limit", type=int, help="Create a separately versioned bounded materialization")
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    if args.local_export and not args.dataset:
        parser.error("--local-export requires --dataset")
    if args.limit is not None and (args.limit < 1 or not args.dataset):
        parser.error("--limit must be positive and requires --dataset")
    if args.local_export and not args.local_export.exists():
        parser.error("--local-export does not exist")
    datasets = [args.dataset] if args.dataset else list(SOURCES)
    with ThreadPoolExecutor(max_workers=6) as executor:
        endpoints = list(executor.map(lambda dataset: probe(dataset, SOURCES[dataset]), datasets))
    statuses, inventory, schemas, canonical = [], [], {}, []
    args.report_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.report_dir / "endpoint_probe_results.csv", endpoints)
    for endpoint in endpoints:
        dataset = endpoint["dataset"]
        start = perf_counter()
        try:
            enron_frozen = dataset == "enron" and (
                ROOT / "data/raw/enron" / SOURCES["enron"].release / "snapshot.json").is_file()
            if args.probe_only or args.dry_run or (enron_frozen and args.profile and not args.ingest):
                status, frozen, schema, counts = run_dataset(dataset, args, endpoint)
            else:
                with acquisition_lock(dataset):
                    status, frozen, schema, counts = run_dataset(dataset, args, endpoint)
        except (ValueError, OSError, csv.Error, PolarsError, zipfile.BadZipFile, tarfile.TarError) as exc:
            # Exception messages can contain a local path or source data.
            reason = str(exc).splitlines()[0] if type(exc) is ValueError else type(exc).__name__
            if any(token in reason for token in ("\\", "/", "@")):
                reason = type(exc).__name__
            status = dict(dataset=dataset, release=SOURCES[dataset].release,
                          status="PROCESSING_FAILED", reason=reason)
            frozen, schema, counts = {}, {}, {}
        status["seconds"] = round(perf_counter() - start, 3)
        status["publisher_payload_bytes"] = frozen.get("bytes")
        status["cached_payload_bytes"] = (
            frozen["bytes"] - status.get("downloaded_bytes", 0) if frozen.get("bytes") else None)
        print(f"{dataset}: {status['status']}", flush=True)
        statuses.append(status)
        inventory.append(dict(dataset=dataset, **frozen))
        schemas[dataset] = schema
        canonical.append(dict(dataset=dataset, **counts))
        write_csv(args.report_dir / "acquisition_status.csv", statuses)
        write_csv(args.report_dir / "snapshot_inventory.csv", inventory)
        write_csv(args.report_dir / "canonical_ingestion_summary.csv", canonical)
        (args.report_dir / "source_schema_inventory.json").write_text(
            json.dumps(schemas, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest = {"schema_version": 1, "datasets": datasets, "statuses": statuses,
                "inventory": inventory, "canonical": canonical, "raw_payloads": "ignored local storage"}
    manifest["reproduce"] = ("python -m experiments.acquire_cdii_email_portfolio "
                             "--all-public --resume --ingest --profile --snapshot-root <prior-checkout>")
    manifest["derived_version"] = "portfolio-v1"
    manifest["execution"] = {"python": platform.python_version(),
                             "free_disk_bytes": shutil.disk_usage(ROOT).free,
                             "archive_utilities": ["Python tarfile", "Python zipfile", "curl"],
                             "input_scope": "publisher releases and verified frozen snapshots"}
    (args.report_dir / "acquisition_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for report, fields in {
        "authentication_coverage": ("authentication_observations", "strict_authentication_reports",
                                    "strict_compatible_spf_dkim_messages", "auth_header_messages"),
        "longitudinal_capability": ("strict_eligible_messages", "event_span", "longitudinal"),
        "trajectory_feasibility": ("longitudinal",),
        "state_smoke_test_summary": ("smoke_records", "state_smoke_status", "state_objects", "traces",
                                     "adjacency", "continuous_adjacency", "multi_observation_traces"),
        "dataset_overlap_audit": ("exact_duplicates", "distinct_body_or_message_hashes"),
    }.items():
        rows = [dict(dataset=row["dataset"], **{key: row.get(key) for key in fields})
                for row in (statuses if report == "state_smoke_test_summary" else canonical)]
        write_csv(args.report_dir / f"{report}.csv", rows)
    if args.profile and args.all_public and not (args.dry_run or args.probe_only):
        csv_sets = {}
        for root in [ROOT, *args.snapshot_root]:
            major = root / "data/raw/major" / PINNED["major"] / "Phishing_Email.csv"
            if major.is_file():
                csv_sets["major"] = [major]
                break
        merged = ROOT / "data/raw/phishing_merged_2025" / SOURCES["phishing_merged_2025"].release / "Merged_Dataset.csv"
        if merged.is_file():
            csv_sets["phishing_merged_2025"] = [merged]
        llm = STAGE / "extract" / f"llm_phishing_2026-{SOURCES['llm_phishing_2026'].release}"
        llm_csvs = sorted(llm.rglob("*_corpus_sampled.csv"))
        if llm_csvs:
            csv_sets["llm_phishing_2026"] = llm_csvs
        overlap = text_overlap(csv_sets)
        if overlap:
            write_csv(args.report_dir / "dataset_overlap_audit.csv", overlap)


if __name__ == "__main__":
    main()
