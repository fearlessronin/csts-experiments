"""Create private duplicate-group manifests and public aggregate coverage."""
import argparse
import csv
from email import policy
from email.parser import BytesParser
from collections import defaultdict
import hashlib
import re
from pathlib import Path

import polars as pl

from csts.domains.email.snapshot import verify_snapshot
from experiments.audit_email_readiness import PINNED, write_csv
from experiments.acquire_cdii_email_portfolio import ROOT, STAGE
from experiments.cdii_ingestion import records
from experiments.cdii_sources import SOURCES

SUBSTITUTIONS = re.compile(r"https?://\S+|\b[\w.+-]{1,64}@[\w.-]{1,253}\b|\b\d+\b")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def fingerprints(text):
    normalized = " ".join(text.casefold().split())
    skeleton = " ".join(SUBSTITUTIONS.sub(" <value> ", normalized).split())
    return digest(normalized.encode()) if normalized else None, (
        digest(skeleton.encode()) if skeleton.count(" ") >= 12 else None)


def eml_fingerprints(raw):
    message = BytesParser(policy=policy.default).parsebytes(raw)
    parts = []
    for part in message.walk():
        if part.get_content_type() not in {"text/plain", "text/html"} or part.is_multipart():
            continue
        if part.get_content_disposition() == "attachment" or part.get_filename():
            continue
        payload = part.get_payload(decode=True) or b""
        try:
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except LookupError:
            text = payload.decode("utf-8", errors="replace")
        parts.append(text)
    return fingerprints("\n".join(parts))


def build_index(index, prior_checkout, *, include_enron):
    columns = ["dataset", "source_file", "record_ordinal", "exact", "normalized", "template"]
    with index.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        inputs = defaultdict(list)
        for root in (ROOT, prior_checkout):
            path = root / "data/raw/major" / PINNED["major"] / "Phishing_Email.csv"
            if path.is_file():
                verify_snapshot(path.parent, "major", PINNED["major"])
                inputs["major"].append(path)
                break
        if not inputs["major"]:
            raise ValueError("verified MeAJOR snapshot required for overlap")
        merged = SOURCES["phishing_merged_2025"]
        inputs["phishing_merged_2025"].append(ROOT / "data/raw/phishing_merged_2025" / merged.release / merged.filename)
        llm = SOURCES["llm_phishing_2026"]
        inputs["llm_phishing_2026"].extend(sorted(
            (STAGE / "extract" / f"llm_phishing_2026-{llm.release}").rglob("*_corpus_sampled.csv")))
        if not inputs["llm_phishing_2026"]:
            raise ValueError("stage the verified LLM archive before overlap")
        for dataset, paths in inputs.items():
            for path in paths:
                with path.open(encoding="utf-8-sig", newline="") as source:
                    for ordinal, row in enumerate(csv.DictReader(source)):
                        body = row.get("body") or row.get("Email Text") or ""
                        normalized, template = fingerprints(body)
                        writer.writerow([dataset, path.name, ordinal, digest(body.encode()), normalized, template])
        if include_enron:
            enron = SOURCES["enron"]
            source = ROOT / "data/raw/enron" / enron.release / enron.filename
            for ordinal, (_, raw, _, _) in enumerate(records("enron", source)):
                writer.writerow(["enron", enron.filename, ordinal, digest(raw), *eml_fingerprints(raw)])
        import zipfile
        snapshot = next((root / "data/raw/epvme" / PINNED["epvme"] for root in (ROOT, prior_checkout)
                         if (root / "data/raw/epvme" / PINNED["epvme"]).exists()), None)
        if snapshot:
            verify_snapshot(snapshot, "epvme", PINNED["epvme"])
            for path in sorted(snapshot.glob("*.zip")):
                with zipfile.ZipFile(path) as archive:
                    members = (member for member in archive.infolist()
                               if not member.is_dir() and member.filename.lower().endswith(".eml"))
                    for ordinal, member in enumerate(members):
                        raw = archive.read(member)
                        writer.writerow(["epvme", path.name, ordinal, digest(raw), *eml_fingerprints(raw)])


def duplicate_groups(index, output):
    data = pl.scan_csv(index)
    results = []
    for kind, keys in {"within_corpus_exact": ["dataset", "exact"],
                       "cross_corpus_normalized": ["normalized"],
                       "cross_corpus_template": ["template"]}.items():
        groups = data.drop_nulls(keys).group_by(keys).agg(
            pl.len().alias("records"), pl.col("dataset").n_unique().alias("corpora"),
            pl.col("normalized").n_unique().alias("distinct_normalized"))
        groups = groups.filter(pl.col("records") > 1 if kind == "within_corpus_exact" else pl.col("corpora") > 1)
        if kind == "cross_corpus_template":
            groups = groups.filter(pl.col("distinct_normalized") > 1)
        groups = groups.collect()
        data.join(groups.lazy().select(keys), on=keys).sort(
            [*keys, "dataset", "source_file", "record_ordinal"] if "dataset" not in keys
            else [*keys, "source_file", "record_ordinal"]).sink_parquet(output / f"{kind}.parquet")
        if "dataset" in keys:
            counts = {dataset: (count, members) for dataset, count, members in groups.group_by("dataset").agg(
                pl.len().alias("groups"), pl.col("records").sum().alias("members")).iter_rows()}
            for dataset in sorted(data.select("dataset").unique().collect()["dataset"]):
                count, members = counts.get(dataset, (0, 0))
                results.append(dict(comparison=kind, dataset=dataset, groups=count, record_memberships=members))
        else:
            results.append(dict(comparison=kind, dataset="indexed_portfolio", groups=groups.height,
                                record_memberships=groups["records"].sum()))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-root", type=Path)
    parser.add_argument("--base-index", type=Path, help="Reuse the private five-corpus fingerprint index")
    parser.add_argument("--phishing-pot", type=Path, help="Verified extracted Phishing Pot directory")
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--include-enron", action="store_true")
    args = parser.parse_args()
    private = STAGE / ("duplicate-groups-six" if args.phishing_pot else "duplicate-groups")
    private.mkdir(parents=True, exist_ok=True)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    from uuid import uuid4
    staging = private / ("pending-" + uuid4().hex)
    staging.mkdir()
    pending = staging / "fingerprints.csv"
    if args.base_index:
        import shutil
        shutil.copyfile(args.base_index, pending)
    elif args.snapshot_root:
        build_index(pending, args.snapshot_root, include_enron=args.include_enron)
    else:
        parser.error("--snapshot-root or --base-index is required")
    if args.phishing_pot:
        with pending.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            for ordinal, (name, raw, _, _) in enumerate(records("phishing_pot", args.phishing_pot)):
                writer.writerow(["phishing_pot", name, ordinal, digest(raw), *eml_fingerprints(raw)])
    results = duplicate_groups(pending, staging)
    if args.phishing_pot:
        data = pl.scan_csv(pending)
        for peer in ("phishing_merged_2025", "llm_phishing_2026"):
            for field in ("normalized", "template"):
                active = data.filter(pl.col("dataset").is_in(["phishing_pot", peer])).drop_nulls(field)
                groups = active.group_by(field).agg(pl.col("dataset").n_unique().alias("datasets"),
                                                    pl.col("normalized").n_unique().alias("texts"))
                shared = groups.filter(pl.col("datasets") == 2)
                if field == "template":
                    shared = shared.filter(pl.col("texts") > 1)
                results.append(dict(comparison="pairwise_" + field, dataset="phishing_pot",
                                    comparison_dataset=peer, groups=shared.select(pl.len()).collect().item()))
    for artifact in staging.iterdir():
        artifact.replace(private / artifact.name)
    staging.rmdir()
    write_csv(args.report_dir / "duplicate_group_summary.csv", results)


if __name__ == "__main__":
    main()
