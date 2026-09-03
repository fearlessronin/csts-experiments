"""Generate reviewed capability-manifest templates; no corpus is downloaded."""
from __future__ import annotations
import json
from pathlib import Path
from csts.domains.email.catalog import DATASETS, capabilities

ROOT=Path(__file__).resolve().parents[1]
def main() -> int:
    out=ROOT/"configs"/"email_datasets"; out.mkdir(parents=True,exist_ok=True)
    for dataset,meta in DATASETS.items():
        payload={"dataset":dataset,"snapshot":None,"access":meta["access"],"format":meta["format"],"capabilities":capabilities(dataset)}
        (out/f"{dataset}.json").write_text(json.dumps(payload,indent=2)+"\n",encoding="utf-8")
    return 0
if __name__=="__main__": raise SystemExit(main())
