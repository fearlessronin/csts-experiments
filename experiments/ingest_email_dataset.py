from __future__ import annotations
import argparse
from pathlib import Path
from csts.domains.email.adapters import CambridgeAdapterContract, DATASET_POLICIES, ingest_dataset
from csts.storage import write_email_materialization

ROOT=Path(__file__).resolve().parents[1]
def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--dataset",required=True); parser.add_argument("--snapshot",required=True); parser.add_argument("--input",type=Path); args=parser.parse_args()
    if args.dataset.startswith("cambridge_"): parser.error("Cambridge corpus is restricted and requires authorized data")
    if args.dataset not in DATASET_POLICIES: parser.error(f"unsupported dataset: {args.dataset}")
    snapshot_dir=ROOT/"data"/"raw"/args.dataset/args.snapshot; raw=args.input or snapshot_dir
    if not raw.exists(): parser.error(f"raw artifacts absent: {raw}; run acquire_email_dataset or provide --input")
    bundle=ingest_dataset(raw,dataset=args.dataset,snapshot=args.snapshot); output=ROOT/"data"/"csts"/"email"/args.dataset/args.snapshot; write_email_materialization(output,bundle)
    print(f"materialized {len(bundle.entities)} entities from {raw} to {output}; warnings={len(bundle.parse_warnings)}"); return 0
if __name__=="__main__": raise SystemExit(main())
