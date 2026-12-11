from __future__ import annotations
import argparse
from pathlib import Path
from csts.domains.email.adapters import CambridgeAdapterContract, DATASET_POLICIES, ingest_dataset
from csts.storage import write_email_materialization
from csts.domains.email.snapshot import verify_snapshot

ROOT=Path(__file__).resolve().parents[1]
def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--dataset",required=True); parser.add_argument("--snapshot",required=True); parser.add_argument("--input",type=Path); parser.add_argument("--derived-version"); args=parser.parse_args()
    if args.dataset.startswith("cambridge_"): parser.error("Cambridge corpus is restricted and requires authorized data")
    if args.dataset not in DATASET_POLICIES: parser.error(f"unsupported dataset: {args.dataset}")
    snapshot_dir=ROOT/"data"/"raw"/args.dataset/args.snapshot; raw=args.input or snapshot_dir
    if not raw.exists(): parser.error(f"raw artifacts absent: {raw}; run acquire_email_dataset or provide --input")
    version = args.derived_version or ""
    for component in (args.snapshot, version or "default"):
        if component in {".", ".."} or not all(c.isalnum() or c in "-_." for c in component):
            parser.error("snapshot and derived version must be simple path components")
    output = ROOT/"data"/"csts"/"email"/args.dataset/(f"{args.snapshot}--{version}" if version else args.snapshot)
    if output.exists():
        parser.error("materialization already exists; choose a new --derived-version")
    try:
        if args.input is None:
            verify_snapshot(raw, args.dataset, args.snapshot)
        bundle = ingest_dataset(raw, dataset=args.dataset, snapshot=args.snapshot)
        output.mkdir(parents=True, exist_ok=False)
        write_email_materialization(output, bundle)
    except (ValueError, OSError) as exc:
        parser.error(f"ingestion failed for {args.dataset}/{args.snapshot}: {exc}")
    print(f"materialized {len(bundle.entities)} entities from {raw} to {output}; warnings={len(bundle.parse_warnings)}"); return 0
if __name__=="__main__": raise SystemExit(main())
