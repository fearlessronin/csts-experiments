from __future__ import annotations
import argparse,csv,json
from collections import Counter
from pathlib import Path
import polars as pl
from csts.domains.email.catalog import DATASETS,MAPPING_CONCEPTS

ROOT=Path(__file__).resolve().parents[1]; TABLES=ROOT/"results"/"tables"; REPORTS=ROOT/"results"/"email_profiles"; MAPPINGS=ROOT/"results"/"email_mappings"
PROFILE_FIELDS=["dataset","snapshot","status","messages","date_min","date_max","unique_senders","unique_recipients","unique_mailboxes","unique_domains","unique_urls","attachment_count","spf_coverage","dkim_coverage","dmarc_coverage","arc_coverage","message_id_availability","raw_header_availability","routing_header_availability","content_availability","persistent_identity_availability","annotations","observability","parse_warnings","parse_errors"]
def _profile(dataset: str, snapshot_dir: Path) -> dict[str,object]:
    def read(name: str) -> list[dict]:
        path=snapshot_dir/f"{name}.parquet"; return pl.read_parquet(path).to_dicts() if path.exists() else []
    entities,edges,obs,annotations=read("entities"),read("edges"),read("observations"),read("annotations")
    messages=[e for e in entities if e["entity_type"]=="EmailMessage"]; mailboxes={e["entity_id"] for e in entities if e["entity_type"]=="Mailbox"}; domains={e["entity_id"] for e in entities if e["entity_type"]=="Domain"}; urls={e["entity_id"] for e in entities if e["entity_type"]=="URL"}
    times=sorted(e["event_time"] for e in messages if e.get("event_time")); types=Counter(o["observation_type"] for o in obs if o.get("observability")=="OBSERVED"); observability=Counter(o.get("observability") for o in obs); ann=Counter(a["annotation_type"] for a in annotations)
    count=max(1,len(messages)); attrs=[json.loads(e.get("attrs_json") or "{}") for e in messages]
    return {"dataset":dataset,"snapshot":snapshot_dir.name,"status":"available","messages":len(messages),"date_min":times[0] if times else "","date_max":times[-1] if times else "","unique_senders":len({e["dst_id"] for e in edges if e["rel_type"]=="SENT_BY"}),"unique_recipients":len({e["dst_id"] for e in edges if e["rel_type"]=="SENT_TO"}),"unique_mailboxes":len(mailboxes),"unique_domains":len(domains),"unique_urls":len(urls),"attachment_count":sum(e["rel_type"]=="HAS_ATTACHMENT" for e in edges),"spf_coverage":types["SPF_RESULT"]/count,"dkim_coverage":types["DKIM_RESULT"]/count,"dmarc_coverage":types["DMARC_RESULT"]/count,"arc_coverage":types["ARC_RESULT"]/count,"message_id_availability":sum(bool(a.get("message_id_raw")) for a in attrs)/count,"raw_header_availability":1.0,"routing_header_availability":"not_materialized","content_availability":sum(bool(a.get("has_content")) for a in attrs)/count,"persistent_identity_availability":bool(mailboxes),"annotations":json.dumps(ann,sort_keys=True),"observability":json.dumps(observability,sort_keys=True),"parse_warnings":sum(len(a.get("parse_warnings",[])) for a in attrs),"parse_errors":0}
def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--dataset"); args=parser.parse_args(); datasets=[args.dataset] if args.dataset else list(DATASETS); TABLES.mkdir(parents=True,exist_ok=True); REPORTS.mkdir(parents=True,exist_ok=True); MAPPINGS.mkdir(parents=True,exist_ok=True); rows=[]; coverage=[]
    for dataset in datasets:
        root=ROOT/"data"/"csts"/"email"/dataset; snapshots=sorted(p for p in root.iterdir() if p.is_dir()) if root.exists() else []
        if snapshots:
            for snapshot in snapshots: rows.append(_profile(dataset,snapshot))
        else: rows.append({field:(dataset if field=="dataset" else "unavailable" if field=="status" else "") for field in PROFILE_FIELDS})
        mapping=[{"source":s,"target":t,"status":st,"reason":reason} for s,t,st,reason in MAPPING_CONCEPTS]; (MAPPINGS/f"{dataset}.json").write_text(json.dumps({"dataset":dataset,"mappings":mapping},indent=2)+"\n",encoding="utf-8")
        counts=Counter(m["status"].lower() for m in mapping); total=len(mapping); coverage.append({"dataset":dataset,"relevant_source_concepts":total,"mapped":counts["mapped"],"preserved":counts["preserved"],"derived":counts["derived"],"dropped":counts["dropped"],"unrepresentable":counts["unrepresentable"],"mapping_coverage_rate":(counts["mapped"]+counts["preserved"]+counts["derived"])/total})
    with (TABLES/"table_email_dataset_profiles.csv").open("w",newline="",encoding="utf-8") as f: writer=csv.DictWriter(f,PROFILE_FIELDS); writer.writeheader(); writer.writerows(rows)
    with (TABLES/"table_email_mapping_coverage.csv").open("w",newline="",encoding="utf-8") as f: writer=csv.DictWriter(f,list(coverage[0])); writer.writeheader(); writer.writerows(coverage)
    for row in rows: (REPORTS/f"{row['dataset']}_{row.get('snapshot') or 'unavailable'}.json").write_text(json.dumps(row,indent=2)+"\n",encoding="utf-8")
    print(f"profiled {len(rows)} dataset snapshots ({sum(r['status']=='available' for r in rows)} available)"); return 0
if __name__=="__main__": raise SystemExit(main())
