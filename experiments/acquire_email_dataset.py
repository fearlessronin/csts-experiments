"""Freeze locally obtained artifacts into an immutable checksummed snapshot."""
from __future__ import annotations
import argparse, shutil
from datetime import datetime, timezone
from pathlib import Path
from csts.domains.email.catalog import DATASETS
from csts.domains.email.snapshot import SnapshotManifest, sha256_file, write_snapshot_manifest

ROOT=Path(__file__).resolve().parents[1]
def resolve_snapshot_id(requested: str, now: datetime | None=None) -> str:
    instant=now or datetime.now(timezone.utc)
    return instant.strftime("latest-%Y%m%dT%H%M%S.%fZ") if requested.lower()=="latest" else requested
def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--dataset",required=True,choices=sorted(DATASETS)); parser.add_argument("--snapshot",required=True,help="immutable snapshot ID; the literal value 'latest' is replaced by a timestamped ID"); parser.add_argument("--source",type=Path,required=True); parser.add_argument("--source-uri",required=True); parser.add_argument("--release"); parser.add_argument("--license-name",required=True); parser.add_argument("--license-uri"); args=parser.parse_args()
    if DATASETS[args.dataset]["access"]=="restricted": parser.error("restricted Cambridge data must be acquired under separate authorization")
    if not args.source.exists(): parser.error(f"source does not exist: {args.source}")
    snapshot_id=resolve_snapshot_id(args.snapshot)
    target=ROOT/"data"/"raw"/args.dataset/snapshot_id
    if target.exists(): parser.error(f"snapshot already exists; refusing overwrite: {target}")
    target.mkdir(parents=True)
    sources=sorted(args.source.rglob("*")) if args.source.is_dir() else [args.source]
    artifacts=[]
    for source in sources:
        if not source.is_file(): continue
        relative=source.relative_to(args.source) if args.source.is_dir() else Path(source.name); destination=target/relative; destination.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(source,destination); artifacts.append({"filename":str(relative).replace("\\","/"),"sha256":sha256_file(destination)})
    license_file=next((target/name for name in ("LICENSE","LICENSE.txt","COPYING") if (target/name).exists()),None)
    manifest=SnapshotManifest(args.dataset,DATASETS[args.dataset]["display_name"],args.source_uri,snapshot_id,args.release,datetime.now(timezone.utc).isoformat(),args.license_name,args.license_uri,sha256_file(license_file) if license_file else None,artifacts,f"{args.dataset}_adapter","1","1","Raw artifacts are immutable after acquisition.")
    write_snapshot_manifest(target/"snapshot.json",manifest)
    public=ROOT/"results"/"manifests"; public.mkdir(parents=True,exist_ok=True)
    public_manifest=public/f"snapshot_{args.dataset}_{snapshot_id}.json"; public_checksums=public/f"checksums_{args.dataset}_{snapshot_id}.sha256"
    public_manifest.write_text((target/"snapshot.json").read_text(encoding="utf-8"),encoding="utf-8")
    public_checksums.write_text((target/"checksums.sha256").read_text(encoding="utf-8"),encoding="utf-8")
    print(target); return 0
if __name__=="__main__": raise SystemExit(main())
