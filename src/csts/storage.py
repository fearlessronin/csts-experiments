from __future__ import annotations
from pathlib import Path
from typing import Iterable, Mapping, Any
import polars as pl
from csts.learning.persistence import read_learning_objects, write_learning_objects

TABLE_COLUMNS={
 "entities":["entity_id","entity_type","attrs_json","event_time","ingestion_time","valid_from","valid_to","provenance_id","observability"],
 "edges":["relation_id","src_id","dst_id","rel_type","attrs_json","event_time","ingestion_time","valid_from","valid_to","provenance_id","observability","confidence"],
 "observations":["observation_id","observation_type","subject_id","event_time","ingestion_time","valid_from","valid_to","value_json","evidence","provenance_id","observability","confidence"],
 "attribute_history":["subject_id","subject_kind","attribute_name","value_json","valid_from","valid_to","provenance_id","observability"],
 "annotations":["annotation_id","subject_id","annotation_type","value_json","source","confidence","event_time","valid_from","valid_to","provenance_id"],
 "provenance":["provenance_id","dataset_id","dataset_version","source_system","source_record_id","raw_artifact_ref","adapter_name","adapter_version","mapping_profile","mapping_profile_version","transformation_lineage","ingestion_time","confidence","evidence_class","source"],
 "artifacts":["artifact_id","dataset_id","dataset_version","location","checksum","media_type","record_type","ingestion_time"],
}
def write_canonical_table(output_dir: str|Path, dataset: str, table: str, records: Iterable[Mapping[str,Any]]) -> Path:
    if table not in TABLE_COLUMNS: raise ValueError(f"unsupported canonical table: {table}")
    columns=TABLE_COLUMNS[table]; rows=[{c:r.get(c) for c in columns} for r in records]
    frame=pl.DataFrame(rows, strict=False, infer_schema_length=None) if rows else pl.DataFrame({c:[] for c in columns})
    path=Path(output_dir)/f"{dataset}_{table}.parquet"; path.parent.mkdir(parents=True, exist_ok=True); frame.select(columns).write_parquet(path); return path
def read_canonical_table(path: str|Path, table: str) -> list[dict[str,Any]]:
    if table not in TABLE_COLUMNS: raise ValueError(f"unsupported canonical table: {table}")
    return pl.read_parquet(path).select(TABLE_COLUMNS[table]).to_dicts()

def write_email_materialization(output_dir: str|Path, bundle: Any) -> list[Path]:
    output=Path(output_dir); paths=[]
    for table in TABLE_COLUMNS:
        records=getattr(bundle, table)
        paths.append(write_canonical_table(output, "", table, records))
        generated=output/f"_{table}.parquet"; final=output/f"{table}.parquet"
        generated.replace(final); paths[-1]=final
    return paths
