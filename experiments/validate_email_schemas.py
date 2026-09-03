"""Compare acquired source structure with the governed email mapping contract."""
from __future__ import annotations
import argparse,csv,json,zipfile
from collections import Counter
from pathlib import Path
from csts.domains.email.catalog import MAPPING_CONCEPTS

ROOT=Path(__file__).resolve().parents[1]
def _header_names(raw: bytes) -> set[str]:
    text=raw.split(b"\r\n\r\n",1)[0].split(b"\n\n",1)[0].decode("utf-8",errors="replace"); return {line.split(":",1)[0].strip() for line in text.splitlines() if ":" in line and not line[:1].isspace()}
def inspect(path: Path) -> tuple[set[str],int,int]:
    fields:set[str]=set(); records=0; warnings=0
    for item in sorted(path.rglob("*")):
        if item.suffix.lower()==".eml": fields|=_header_names(item.read_bytes()); records+=1
        elif item.suffix.lower()==".zip":
            with zipfile.ZipFile(item) as archive:
                for name in archive.namelist():
                    if name.lower().endswith(".eml"):
                        try: fields|=_header_names(archive.read(name)); records+=1
                        except Exception: warnings+=1
        elif item.suffix.lower()==".csv":
            with item.open(encoding="utf-8-sig",errors="replace",newline="") as handle:
                reader=csv.reader(handle); fields|=set(next(reader,[])); records+=sum(1 for _ in reader)
    return fields,records,warnings
def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--dataset",required=True); parser.add_argument("--snapshot",required=True); args=parser.parse_args(); path=ROOT/"data/raw"/args.dataset/args.snapshot
    if not path.exists(): parser.error(f"snapshot unavailable: {path}")
    fields,records,warnings=inspect(path); expected=sorted({source for source,_,_,_ in MAPPING_CONCEPTS}); lowered={f.lower() for f in fields}; mapped=[f for f in fields if f.lower() in {"message-id","date","from","to","subject","authentication-results","dkim-signature","received","reply-to","return-path"}]; report={"dataset":args.dataset,"snapshot":args.snapshot,"expected_concepts":expected,"actual_fields":sorted(fields),"mapped_fields":sorted(mapped),"unmatched_fields":sorted(set(fields)-set(mapped)),"newly_discovered_fields":sorted(set(fields)-set(mapped)),"records_inspected":records,"parse_warnings":warnings,"required_mapping_changes":["invalid IDNA domains remain raw evidence","invalid URL ports remain raw evidence","malformed structured address headers emit warnings"]}
    out=ROOT/"results/manifests"; out.mkdir(parents=True,exist_ok=True); target=out/f"schema_{args.dataset}_{args.snapshot}.json"; target.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8"); print(target); return 0
if __name__=="__main__": raise SystemExit(main())
