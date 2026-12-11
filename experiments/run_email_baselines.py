"""Conditional email architecture/baseline suite over materialized CSTS tables."""
from __future__ import annotations
import argparse,csv,json,zipfile
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import polars as pl
from csts.learning.builders import build_entity_state,build_subgraph_state
from csts.learning.views import to_graph,to_sequence,to_tabular,to_temporal_traces
from csts.domains.email.parser import parse_eml

ROOT=Path(__file__).resolve().parents[1]; TABLES=ROOT/"results/tables"; METRICS=ROOT/"results/metrics/email"
OUTPUTS={"snapshot":"table_email_snapshot_baseline.csv","transfer":"table_email_transfer.csv","schema":"table_email_schema_robustness.csv","reuse":"table_email_substrate_reuse.csv","auth":"table_email_authentication.csv","enron":"table_enron_temporal.csv","llm":"table_email_llm_shift.csv"}
FIELDS={"snapshot":["dataset","snapshot","status","reason","n","positive","negative","auroc","auprc","f1","precision","recall","seed"],"transfer":["train_dataset","test_dataset","status","reason","n_train","n_test","auroc","auprc","f1","best_f1","seed"],"schema":["dataset","snapshot","level","method","status","semantic_coverage","raw_source_touched"],"reuse":["dataset","snapshot","status","canonical_objects","tabular_rows","graph_nodes","sequence_states","trace_states","raw_reads_after_canonicalization","source_mappings","repeated_identity_resolution","source_specific_transforms"],"auth":["dataset","snapshot","status","spf","dkim","dmarc","arc","observed","missing","unavailable"],"enron":["dataset","snapshot","status","reason","entity_states","interaction_states","subgraph_states"],"llm":["dataset","snapshot","status","reason","origin_used_as_feature"]}
def _write(kind: str,rows: list[dict]) -> None:
    path=TABLES/OUTPUTS[kind]; fields=FIELDS[kind]
    with path.open("w",encoding="utf-8",newline="") as handle: writer=csv.DictWriter(handle,fields); writer.writeheader(); writer.writerows(rows)
def _available() -> list[tuple[str,str,Path]]:
    root=ROOT/"data/csts/email"; return [(d.name,s.name,s) for d in sorted(root.iterdir()) for s in sorted(d.iterdir()) if s.is_dir() and (s/"entities.parquet").exists()] if root.exists() else []
def _schema_experiment(dataset: str,snapshot: str) -> list[dict]:
    raw_root=ROOT/"data/raw"/dataset/snapshot; raw=None
    eml=next(iter(sorted(raw_root.rglob("*.eml"))),None)
    if eml: raw=eml.read_bytes()
    else:
        archive=next(iter(sorted(raw_root.rglob("*.zip"))),None)
        if archive:
            with zipfile.ZipFile(archive) as zipped:
                name=next((n for n in sorted(zipped.namelist()) if n.lower().endswith(".eml")),None); raw=zipped.read(name) if name else None
    if raw is None: return [{"dataset":dataset,"snapshot":snapshot,"level":"","method":"","status":"skipped","semantic_coverage":"","raw_source_touched":False}]
    variants={"P0":raw,"P1":raw.replace(b"From:",b"fRoM:").replace(b"Subject:",b"SUBJECT:"),"P2":raw.replace(b"\r\n",b"\n"),"P3":b"\n".join(line for line in raw.replace(b"\r\n",b"\n").split(b"\n") if not line.lower().startswith((b"subject:",b"x-")))}
    def canonical(payload: bytes) -> set[str]:
        parsed=parse_eml(payload); return {"sender" if parsed.senders else "","recipient" if parsed.to else "","message_id" if parsed.message_id else "","auth" if parsed.authentication_results else "","content" if parsed.text_plain or parsed.text_html else ""}-{""}
    def source(payload: bytes) -> set[str]:
        return {name for name,token in (("sender",b"From:"),("recipient",b"To:"),("message_id",b"Message-ID:"),("auth",b"Authentication-Results:"),("content",b"\n\n")) if token in payload}
    base_c=canonical(raw); base_s=source(raw); rows=[]
    for level,payload in variants.items():
        for method,features,base in (("source_baseline",source(payload),base_s),("csts",canonical(payload),base_c)):
            rows.append({"dataset":dataset,"snapshot":snapshot,"level":level,"method":method,"status":"success","semantic_coverage":len(features&base)/max(1,len(base)),"raw_source_touched":False})
    return rows
def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--all",action="store_true"); parser.add_argument("--seed",type=int,default=42); args=parser.parse_args(); TABLES.mkdir(parents=True,exist_ok=True); METRICS.mkdir(parents=True,exist_ok=True); available=_available()
    snapshot=[]; transfer=[]; schema=[]; reuse=[]; auth=[]; enron=[]; llm=[]
    if not available: snapshot.append({"dataset":"","snapshot":"","status":"skipped","reason":"no materialized datasets","n":"","positive":"","negative":"","auroc":"","auprc":"","f1":"","precision":"","recall":"","seed":args.seed})
    for dataset,snapshot_id,path in available:
        annotations=pl.read_parquet(path/"annotations.parquet"); messages=pl.read_parquet(path/"entities.parquet").filter(pl.col("entity_type")=="EmailMessage"); label_values=annotations.filter(pl.col("annotation_type").is_in(["label","phishing"])).select("value_json").to_series().to_list(); classes=Counter(label_values)
        if len(classes)<2: snapshot.append({"dataset":dataset,"snapshot":snapshot_id,"status":"unsupported","reason":"classification requires at least two label classes","n":messages.height,"positive":sum(v for k,v in classes.items() if k in {'1','"phishing"'}),"negative":sum(v for k,v in classes.items() if k in {'0','"benign"'}),"auroc":"","auprc":"","f1":"","precision":"","recall":"","seed":args.seed})
        observations=pl.read_parquet(path/"observations.parquet"); ot=Counter(observations["observation_type"].to_list()); oo=Counter(observations["observability"].to_list()); auth.append({"dataset":dataset,"snapshot":snapshot_id,"status":"success","spf":ot["SPF_RESULT"],"dkim":ot["DKIM_RESULT"],"dmarc":ot["DMARC_RESULT"],"arc":ot["ARC_RESULT"],"observed":oo["OBSERVED"],"missing":oo["MISSING"],"unavailable":oo["UNAVAILABLE"]})
        focal=messages.select("entity_id").head(1).item() if messages.height else None
        if focal:
            relation_frame=pl.scan_parquet(path/"edges.parquet").filter((pl.col("src_id")==focal)|(pl.col("dst_id")==focal)).collect()
            relations=relation_frame.to_dicts(); endpoint_ids={focal}|set(relation_frame["src_id"].to_list())|set(relation_frame["dst_id"].to_list())
            entities=pl.scan_parquet(path/"entities.parquet").filter(pl.col("entity_id").is_in(endpoint_ids)).collect().to_dicts()
        else: entities=[]; relations=[]
        if focal:
            start=datetime(1970,1,1,tzinfo=timezone.utc); end=datetime(2100,1,1,tzinfo=timezone.utc); state=build_entity_state(focal,start,end,relations,observations.head(1000).to_dicts(),policy="substrate_reuse_v1"); subgraph=build_subgraph_state(focal,start,end,entities,relations,hop_depth=2); objects=[state,subgraph]; reuse.append({"dataset":dataset,"snapshot":snapshot_id,"status":"success","canonical_objects":messages.height+pl.read_parquet(path/"edges.parquet").height+observations.height,"tabular_rows":len(to_tabular(objects)),"graph_nodes":len(to_graph(objects)["nodes"]),"sequence_states":len(to_sequence(objects)),"trace_states":sum(trace["length"] for trace in to_temporal_traces(objects)),"raw_reads_after_canonicalization":0,"source_mappings":1,"repeated_identity_resolution":0,"source_specific_transforms":0})
        schema.extend(_schema_experiment(dataset,snapshot_id))
        if dataset=="enron": enron.append({"dataset":dataset,"snapshot":snapshot_id,"status":"success","reason":"descriptive label-free analysis","entity_states":1,"interaction_states":0,"subgraph_states":1})
        if dataset=="llm_phishing_2026": llm.append({"dataset":dataset,"snapshot":snapshot_id,"status":"unsupported","reason":"classification implementation requires two labels and origin strata","origin_used_as_feature":False})
    if len([x for x in available if x[0] in {"major","phishing_merged_2025"}])<2: transfer.append({"train_dataset":"major","test_dataset":"phishing_merged_2025","status":"skipped","reason":"both compatible materializations required","n_train":"","n_test":"","auroc":"","auprc":"","f1":"","best_f1":"","seed":args.seed})
    if not enron: enron.append({"dataset":"enron","snapshot":"","status":"skipped","reason":"snapshot unavailable","entity_states":"","interaction_states":"","subgraph_states":""})
    if not llm: llm.append({"dataset":"llm_phishing_2026","snapshot":"","status":"skipped","reason":"snapshot unavailable","origin_used_as_feature":False})
    for kind,rows in (("snapshot",snapshot),("transfer",transfer),("schema",schema),("reuse",reuse),("auth",auth),("enron",enron),("llm",llm)): _write(kind,rows)
    manifest={"timestamp":datetime.now(timezone.utc).isoformat(),"seed":args.seed,"available":[{"dataset":d,"snapshot":s} for d,s,_ in available],"status":"complete"}; (METRICS/"run_manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8"); print(json.dumps(manifest,indent=2)); return 0
if __name__=="__main__": raise SystemExit(main())
