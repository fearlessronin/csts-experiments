"""Freeze locally obtained artifacts into an immutable checksummed snapshot."""
from __future__ import annotations
import argparse, shutil
from datetime import datetime, timezone
from pathlib import Path
from csts.domains.email.catalog import DATASETS
from csts.domains.email.snapshot import SnapshotManifest, sha256_file, write_snapshot_manifest

ROOT=Path(__file__).resolve().parents[1]
def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--dataset",required=True,choices=sorted(DATASETS)); parser.add_argument("--snapshot",required=True); parser.add_argument("--source",type=Path,required=True); parser.add_argument("--source-uri",required=True); parser.add_argument("--release"); parser.add_argument("--license-name",required=True); parser.add_argument("--license-uri"); args=parser.parse_args()
    if DATASETS[args.dataset]["access"]=="restricted": parser.error("restricted Cambridge data must be acquired under separate authorization")
    if not args.source.exists(): parser.error(f"source does not exist: {args.source}")
    target=ROOT/"data"/"raw"/args.dataset/args.snapshot
    if target.exists(): parser.error(f"snapshot already exists; refusing overwrite: {target}")
    target.mkdir(parents=True)
    sources=sorted(args.source.rglob("*")) if args.source.is_dir() else [args.source]
    artifacts=[]
    for source in sources:
        if not source.is_file(): continue
        relative=source.relative_to(args.source) if args.source.is_dir() else Path(source.name); destination=target/relative; destination.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(source,destination); artifacts.append({"filename":str(relative).replace("\\","/"),"sha256":sha256_file(destination)})
    manifest=SnapshotManifest(args.dataset,DATASETS[args.dataset]["display_name"],args.source_uri,args.snapshot,args.release,datetime.now(timezone.utc).isoformat(),args.license_name,args.license_uri,None,artifacts,f"{args.dataset}_adapter","1","1","Raw artifacts are immutable after acquisition.")
    write_snapshot_manifest(target/"snapshot.json",manifest); print(target); return 0
if __name__=="__main__": raise SystemExit(main())
