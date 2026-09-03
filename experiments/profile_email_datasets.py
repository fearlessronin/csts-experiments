"""Profile materialized real-email snapshots without rereading message payloads."""
from __future__ import annotations
import argparse,csv,json
from collections import Counter
from pathlib import Path
import polars as pl
from csts.domains.email.catalog import DATASETS,MAPPING_CONCEPTS

ROOT=Path(__file__).resolve().parents[1]; TABLES=ROOT/"results/tables"; REPORTS=ROOT/"results/email_profiles"; MAPPINGS=ROOT/"results/email_mappings"
FIELDS=["dataset","snapshot","status","raw_size_bytes","message_count","time_start","time_end","unique_senders","unique_recipients","unique_domains","unique_urls","attachment_count","entity_count","relation_count","observation_count","annotation_count","SPF_count","DKIM_count","DMARC_count","ARC_count","parse_warning_count","plausible_timestamp_rate","persistent_identity_available","benign_class_available","malicious_class_available"]

def _profile(dataset:str,path:Path)->dict[str,object]:
    read=lambda name: pl.read_parquet(path/f"{name}.parquet").to_dicts()
    entities,edges,obs,annotations=read("entities"),read("edges"),read("observations"),read("annotations")
    messages=[e for e in entities if e["entity_type"]=="EmailMessage"]; times=sorted(e["event_time"] for e in messages if e.get("event_time")); ot=Counter(o["observation_type"] for o in obs if o.get("observability")=="OBSERVED")
    tq=Counter(json.loads(o["value_json"])["quality"] for o in obs if o["observation_type"]=="TIMESTAMP_QUALITY")
    labels=[str(json.loads(a["value_json"])).lower() for a in annotations if a["annotation_type"].lower() in {"label","email type","phishing"}]
    raw=ROOT/"data/raw"/dataset/path.name; raw_size=sum(p.stat().st_size for p in raw.rglob("*") if p.is_file()) if raw.exists() else ""
    return {"dataset":dataset,"snapshot":path.name,"status":"available","raw_size_bytes":raw_size,"message_count":len(messages),"time_start":times[0] if times else "","time_end":times[-1] if times else "","unique_senders":len({e["dst_id"] for e in edges if e["rel_type"]=="SENT_BY"}),"unique_recipients":len({e["dst_id"] for e in edges if e["rel_type"]=="SENT_TO"}),"unique_domains":len({e["entity_id"] for e in entities if e["entity_type"]=="Domain"}),"unique_urls":len({e["entity_id"] for e in entities if e["entity_type"]=="URL"}),"attachment_count":sum(e["rel_type"]=="HAS_ATTACHMENT" for e in edges),"entity_count":len(entities),"relation_count":len(edges),"observation_count":len(obs),"annotation_count":len(annotations),"SPF_count":ot["SPF_RESULT"],"DKIM_count":ot["DKIM_RESULT"],"DMARC_count":ot["DMARC_RESULT"],"ARC_count":ot["ARC_RESULT"],"parse_warning_count":sum(len(json.loads(e["attrs_json"]).get("parse_warnings",[])) for e in messages),"plausible_timestamp_rate":tq["PLAUSIBLE"]/max(1,sum(tq.values())),"persistent_identity_available":any(e["entity_type"]=="Mailbox" for e in entities),"benign_class_available":any(x in {"safe email","benign","0","false"} for x in labels),"malicious_class_available":any(x in {"phishing email","phishing","1","true","malicious"} for x in labels)}

def main()->int:
    ap=argparse.ArgumentParser(); ap.add_argument("--dataset"); args=ap.parse_args(); names=[args.dataset] if args.dataset else list(DATASETS); TABLES.mkdir(parents=True,exist_ok=True); REPORTS.mkdir(parents=True,exist_ok=True); MAPPINGS.mkdir(parents=True,exist_ok=True); rows=[]; coverage=[]
    for dataset in names:
        root=ROOT/"data/csts/email"/dataset; snapshots=sorted(p for p in root.iterdir() if p.is_dir()) if root.exists() else []
        current=[_profile(dataset,p) for p in snapshots] or [{k:(dataset if k=="dataset" else "unavailable" if k=="status" else "") for k in FIELDS}]; rows.extend(current)
        mapping=[{"source":s,"target":t,"status":st,"reason":reason} for s,t,st,reason in MAPPING_CONCEPTS]; (MAPPINGS/f"{dataset}.json").write_text(json.dumps({"dataset":dataset,"basis":"actual schema when available; otherwise planned capability contract","mappings":mapping},indent=2)+"\n",encoding="utf-8")
        counts=Counter(x["status"].lower() for x in mapping); total=len(mapping)
        for row in current: coverage.append({"dataset":dataset,"snapshot":row.get("snapshot",""),"relevant_source_concepts":total,"mapped":counts["mapped"],"preserved":counts["preserved"],"derived":counts["derived"],"dropped":counts["dropped"],"unrepresentable":counts["unrepresentable"],"mapping_coverage_rate":(counts["mapped"]+counts["preserved"]+counts["derived"])/total,"notes":"actual materialization" if row["status"]=="available" else "planned capability; source unavailable"})
        for row in current: (REPORTS/f"{row['dataset']}_{row.get('snapshot') or 'unavailable'}.json").write_text(json.dumps(row,indent=2)+"\n",encoding="utf-8")
    with (TABLES/"table_email_dataset_profiles.csv").open("w",newline="",encoding="utf-8") as f: w=csv.DictWriter(f,FIELDS); w.writeheader(); w.writerows(rows)
    with (TABLES/"table_email_mapping_coverage.csv").open("w",newline="",encoding="utf-8") as f: w=csv.DictWriter(f,list(coverage[0])); w.writeheader(); w.writerows(coverage)
    print(f"profiled {len(rows)} snapshots"); return 0
if __name__=="__main__": raise SystemExit(main())
