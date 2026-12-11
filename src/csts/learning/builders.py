from __future__ import annotations
from collections import Counter,deque
from datetime import datetime, timedelta
import math
from typing import Any,Iterable,Mapping
from csts.ids import canonical_id
from csts.temporal.history import entity_history,interaction_history,select_records
from csts.temporal.policy import STRICT, bounds
from .objects import EntityState,InteractionState,MotifState,SubgraphState,TemporalSupport

def _common(records: Iterable[Mapping[str,Any]]) -> tuple[tuple[str,...],dict[str,int]]:
    rows=list(records); provenance=tuple(sorted({str(r["provenance_id"]) for r in rows if r.get("provenance_id")})); obs=Counter(str(r.get("observability") or "MISSING") for r in rows); return provenance,dict(sorted(obs.items()))
def _diversity(counts: Counter[str]) -> float:
    total=sum(counts.values())
    return -sum((n/total)*math.log(n/total) for n in counts.values()) if total else 0.0

def _prior(records, start, prior_start, temporal_policy):
    # Legacy callers may supply a baseline measured exactly at the state start.
    lower = prior_start if prior_start is not None else datetime(1970, 1, 1)
    cutoff = start if prior_start is not None else start + timedelta(microseconds=1)
    if not records:
        return []
    return select_records(records, start=lower, end=cutoff, policy=temporal_policy)


def build_entity_state(entity_id: str,start_time: datetime,end_time: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]]=(), *, prior_relations: Iterable[Mapping[str,Any]]=(),policy: str="default", temporal_policy=STRICT, prior_start=None) -> EntityState:
    start_time, end_time = bounds(start_time, end_time)
    prior_relations = _prior(prior_relations, start_time, prior_start, temporal_policy)
    rows=entity_history(entity_id,list(relations)+list(observations),start=start_time,end=end_time,policy=temporal_policy); rels=[r for r in rows if r.get("rel_type")]; neighbors={r.get("dst_id") if r.get("src_id")==entity_id else r.get("src_id") for r in rels}; types=Counter(str(r["rel_type"]) for r in rels); prior_neighbors={r.get("dst_id") if r.get("src_id")==entity_id else r.get("src_id") for r in prior_relations if entity_id in {r.get("src_id"),r.get("dst_id")}}
    new_neighbors=neighbors-prior_neighbors; seconds=max(1,(end_time-start_time).total_seconds()); provenance,observability=_common(rows)
    summaries={"interaction_count":len(rels),"unique_neighbor_count":len(neighbors),"relation_type_counts":dict(sorted(types.items())),"activity_rate":len(rels)/seconds,"diversity":_diversity(types),"novel_neighbor_count":len(new_neighbors),"novelty_rate":len(new_neighbors)/max(1,len(neighbors)),"local_degree":len(neighbors),"persistence":sum(n in prior_neighbors for n in neighbors)/max(1,len(neighbors))}
    rid=tuple(sorted(str(r.get("relation_id")) for r in rels if r.get("relation_id"))); oid=canonical_id("entity_state",entity=entity_id,start=start_time.isoformat(),end=end_time.isoformat(),policy=policy)
    return EntityState(oid,entity_id,(entity_id,),rid,TemporalSupport(start_time.isoformat(),end_time.isoformat()),summaries,provenance,observability,policy)

def build_interaction_state(src_id: str,dst_id: str,relation_type: str,start_time: datetime,end_time: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]]=(), *, prior_relations: Iterable[Mapping[str,Any]]=(),policy: str="default", temporal_policy=STRICT, prior_start=None) -> InteractionState:
    start_time, end_time = bounds(start_time, end_time)
    current = interaction_history(src_id, dst_id, relation_type, relations,
                                  start=start_time, end=end_time, policy=temporal_policy)
    prior = [r for r in _prior(prior_relations, start_time, prior_start, temporal_policy)
             if (r.get("src_id"), r.get("dst_id"), r.get("rel_type")) == (src_id, dst_id, relation_type)]
    associated = select_records((o for o in observations if o.get("subject_id") in {src_id, dst_id}),
                                start=start_time, end=end_time, policy=temporal_policy)
    provenance, observability = _common(current + associated + prior)
    seconds = (end_time - start_time).total_seconds()
    summaries={"interaction_count":len(current),"prior_interaction_count":len(prior),"recent_frequency":len(current)/seconds,"associated_observation_count":len(associated)}; ids=tuple(sorted(str(r.get("relation_id")) for r in current if r.get("relation_id"))); oid=canonical_id("interaction_state",src=src_id,dst=dst_id,rel=relation_type,start=start_time.isoformat(),end=end_time.isoformat(),policy=policy)
    return InteractionState(oid,f"{src_id}->{dst_id}",(src_id,dst_id),ids,TemporalSupport(start_time.isoformat(),end_time.isoformat()),summaries,provenance,observability,policy,"1",src_id,dst_id,relation_type)

def build_subgraph_state(focal_id: str,start_time: datetime,end_time: datetime,entities: Iterable[Mapping[str,Any]],relations: Iterable[Mapping[str,Any]], *, hop_depth: int=1,entity_types: set[str]|None=None,relation_types: set[str]|None=None,max_nodes: int=100,policy: str="bounded_bfs", temporal_policy=STRICT) -> SubgraphState:
    if hop_depth<1 or max_nodes<1: raise ValueError("hop_depth and max_nodes must be positive")
    start_time, end_time = bounds(start_time, end_time)
    entity_map = {str(e["entity_id"]): e for e in entities}
    rels = select_records(relations, start=start_time, end=end_time, policy=temporal_policy)
    adjacency = {}
    for relation in rels:
        if relation_types and relation.get("rel_type") not in relation_types:
            continue
        endpoints = {relation.get("src_id"), relation.get("dst_id")}
        if endpoints <= entity_map.keys():
            for endpoint in endpoints:
                adjacency.setdefault(endpoint, []).append(relation)
    selected={focal_id}; queue=deque([(focal_id,0)]); chosen=[]
    while queue:
        node,depth=queue.popleft()
        if depth>=hop_depth: continue
        adjacent=sorted(adjacency.get(node, ()),key=lambda r:(str(r.get("rel_type")),str(r.get("src_id")),str(r.get("dst_id"))))
        for relation in adjacent:
            other=str(relation.get("dst_id") if relation.get("src_id")==node else relation.get("src_id"))
            if entity_types and entity_map.get(other,{}).get("entity_type") not in entity_types: continue
            if other not in selected:
                if len(selected) >= max_nodes:
                    continue
                selected.add(other)
                queue.append((other, depth + 1))
            chosen.append(relation)
    chosen={str(r.get("relation_id") or canonical_id("relation",src=r.get("src_id"),dst=r.get("dst_id"),rel=r.get("rel_type"))):r for r in chosen}; provenance,observability=_common(chosen.values()); oid=canonical_id("subgraph_state",focal=focal_id,start=start_time.isoformat(),end=end_time.isoformat(),hops=hop_depth,policy=policy)
    return SubgraphState(oid,focal_id,tuple(sorted(selected)),tuple(sorted(chosen)),TemporalSupport(start_time.isoformat(),end_time.isoformat()),{"node_count":len(selected),"edge_count":len(chosen)},provenance,observability,policy,"1",hop_depth)

def build_motif_state(motif_type: str,focal_id: str,start_time: datetime,end_time: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]]=(), *, policy: str="template_v1") -> MotifState:
    rows=entity_history(focal_id,list(relations)+list(observations),start=start_time,end=end_time); rels=[r for r in rows if r.get("rel_type")]; neighbors={str(r.get("dst_id") if r.get("src_id")==focal_id else r.get("src_id")) for r in rels}; types=Counter(str(r.get("rel_type")) for r in rels); provenance,observability=_common(rows); summaries={"occurrence_count":len(rels),"unique_counterpart_count":len(neighbors),"relation_type_counts":dict(sorted(types.items()))}; oid=canonical_id("motif_state",motif=motif_type,focal=focal_id,start=start_time.isoformat(),end=end_time.isoformat(),policy=policy)
    return MotifState(oid,focal_id,tuple(sorted({focal_id}|neighbors)),tuple(sorted(str(r.get("relation_id")) for r in rels if r.get("relation_id"))),TemporalSupport(start_time.isoformat(),end_time.isoformat()),summaries,provenance,observability,policy,"1",motif_type)
