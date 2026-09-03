from __future__ import annotations
from datetime import datetime,timedelta,timezone
from pathlib import Path
import subprocess,sys
import pytest
from csts.learning import build_entity_state,build_interaction_state,build_motif_state,build_subgraph_state,to_graph,to_sequence,to_tabular,to_temporal_trace
from csts.temporal import adjacent_window_trace,entity_history,interaction_history,sessionize,sliding_windows,temporal_join,tumbling_windows

UTC=timezone.utc
def t(hour: int) -> str: return datetime(2024,1,1,hour,tzinfo=UTC).isoformat()
RELATIONS=[
 {"relation_id":"r1","src_id":"a","dst_id":"b","rel_type":"SENT_TO","event_time":t(0),"provenance_id":"p1","observability":"OBSERVED"},
 {"relation_id":"r2","src_id":"a","dst_id":"c","rel_type":"SENT_TO","event_time":t(1),"provenance_id":"p2","observability":"MISSING"},
 {"relation_id":"r3","src_id":"a","dst_id":"b","rel_type":"SENT_TO","event_time":t(3),"provenance_id":"p1","observability":"OBSERVED"},
]
ENTITIES=[{"entity_id":x,"entity_type":"Mailbox"} for x in "abc"]

def test_tumbling_sliding_order_and_overlap():
    tumbling=tumbling_windows(reversed(RELATIONS),length=timedelta(hours=2)); assert [len(w.records) for w in tumbling]==[2,1]
    sliding=sliding_windows(RELATIONS,length=timedelta(hours=2),stride=timedelta(hours=1)); assert len(sliding)>=4 and sliding[1].records
    sessions=sessionize(RELATIONS,gap=timedelta(hours=1)); assert [len(s) for s in sessions]==[2,1]

def test_histories_and_join():
    start=datetime(2024,1,1,tzinfo=UTC); end=start+timedelta(hours=4)
    assert len(entity_history("a",RELATIONS,start=start,end=end))==3
    assert len(interaction_history("a","b","SENT_TO",RELATIONS,start=start,end=end))==2
    observations=[{"subject_id":"a","event_time":t(0),"observation_id":"o"}]
    assert len(temporal_join(observations,observations,tolerance=timedelta(seconds=0)))==1

def test_learning_objects_propagate_semantics_and_exclude_labels():
    start=datetime(2024,1,1,tzinfo=UTC); end=start+timedelta(hours=4)
    state=build_entity_state("a",start,end,RELATIONS,prior_relations=[RELATIONS[0]])
    assert state.summaries["unique_neighbor_count"]==2 and state.provenance_references==("p1","p2") and state.observability_summary["MISSING"]==1
    interaction=build_interaction_state("a","b","SENT_TO",start,end,RELATIONS,prior_relations=[RELATIONS[0]])
    assert interaction.summaries["prior_interaction_count"]==1
    graph=build_subgraph_state("a",start,end,reversed(ENTITIES),reversed(RELATIONS),hop_depth=2); assert graph.entity_ids==("a","b","c")
    motif=build_motif_state("sender_fan_out","a",start,end,RELATIONS); assert motif.summaries["unique_counterpart_count"]==2
    with pytest.raises(ValueError): build_entity_state("a",start,end,RELATIONS,policy="x").__class__("x","a",(),(),state.temporal_support,{"label":1},(),{},"x")

def test_model_views_and_adjacent_trace():
    windows=tumbling_windows(RELATIONS,length=timedelta(hours=2)); states=adjacent_window_trace(windows,lambda w: build_entity_state("a",w.start,w.end,w.records))
    assert len(to_tabular(states))==2; assert len(to_sequence(reversed(states)))==2; assert to_temporal_trace(states)["length"]==2; assert "nodes" in to_graph(states)

def test_history_is_leakage_safe():
    start=datetime(2024,1,1,tzinfo=UTC); cutoff=start+timedelta(hours=2)
    train=[r for r in RELATIONS if r["event_time"]<cutoff.isoformat()]; state=build_entity_state("a",start,cutoff,train,prior_relations=[])
    assert state.summaries["interaction_count"]==2 and "r3" not in state.relation_ids

def test_real_data_paths_are_ignored_and_fixtures_supported():
    root=Path(__file__).resolve().parents[1]; ignored=subprocess.run(["git","check-ignore","data/raw/epvme/example/file.eml","data/csts/email/epvme/x/entities.parquet"],cwd=root,capture_output=True,text=True)
    assert ignored.returncode==0 and (root/"data/fixtures/email/simple_auth.eml").exists()
