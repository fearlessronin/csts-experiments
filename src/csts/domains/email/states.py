"""Email policies layered on generic, label-free CSTS learning objects."""
from __future__ import annotations
from collections import Counter
from datetime import datetime
from typing import Any,Iterable,Mapping
from csts.learning.builders import build_entity_state,build_interaction_state,build_motif_state,build_subgraph_state
from csts.temporal.history import select_records

def _with(state: Any, **summaries: Any) -> Any:
    from dataclasses import replace
    merged=dict(state.summaries); merged.update(summaries); return replace(state,summaries=merged)

def build_message_state(message_id: str,start: datetime,end: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]],**context: Any):
    return _with(build_entity_state(message_id,start,end,relations,observations,policy="email_message_v1"),**context)
def build_sender_state(sender_id: str,start: datetime,end: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]]=(),prior_relations: Iterable[Mapping[str,Any]]=(),**context: Any):
    relations = select_records(relations, start=start, end=end)
    state = build_entity_state(sender_id,start,end,relations,observations,prior_relations=prior_relations,policy="email_sender_v1")
    sent = {r.get("src_id") for r in relations if r.get("rel_type") == "SENT_BY" and r.get("dst_id") == sender_id}
    recipients = {r.get("dst_id") for r in relations if r.get("rel_type") == "SENT_TO" and r.get("src_id") in sent}
    return _with(state, send_frequency=len(sent), recipient_fanout=len(recipients), **context)
def build_mailbox_state(mailbox_id: str,start: datetime,end: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]]=(),**context: Any): return _with(build_entity_state(mailbox_id,start,end,relations,observations,policy="email_mailbox_v1"),**context)
def build_domain_state(domain_id: str,start: datetime,end: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]]=(),**context: Any):
    observations = select_records((o for o in observations if o.get("subject_id") == domain_id), start=start, end=end)
    state=build_entity_state(domain_id,start,end,relations,observations,policy="email_domain_v1"); auth=Counter(str(o.get("observation_type"))+":"+str(o.get("observability")) for o in observations); return _with(state,authentication_distribution=dict(sorted(auth.items())),**context)
def build_authentication_state(subject_id: str,start: datetime,end: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]],**context: Any):
    observations = select_records((o for o in observations if o.get("subject_id") == subject_id), start=start, end=end)
    state=build_entity_state(subject_id,start,end,relations,observations,policy="email_authentication_v1"); mechanisms=Counter(str(o.get("observation_type")) for o in observations if o.get("subject_id")==subject_id); availability=Counter(str(o.get("observability")) for o in observations if o.get("subject_id")==subject_id); return _with(state,mechanism_counts=dict(sorted(mechanisms.items())),authentication_observability=dict(sorted(availability.items())),**context)
def build_email_interaction_state(src_id: str,dst_id: str,relation_type: str,start: datetime,end: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]]=(),**context: Any): return _with(build_interaction_state(src_id,dst_id,relation_type,start,end,relations,observations,policy="email_interaction_v1"),**context)
def build_email_subgraph_state(focal_id: str,start: datetime,end: datetime,entities: Iterable[Mapping[str,Any]],relations: Iterable[Mapping[str,Any]],hop_depth: int=2,**context: Any): return _with(build_subgraph_state(focal_id,start,end,entities,relations,hop_depth=hop_depth,policy="email_subgraph_v1"),**context)

EMAIL_MOTIFS={"sender_fan_out","repeated_sender_recipient","domain_many_mailboxes","repeated_url_domain","authentication_instability","repeated_message_domain"}
def build_email_motif_state(motif_type: str,focal_id: str,start: datetime,end: datetime,relations: Iterable[Mapping[str,Any]],observations: Iterable[Mapping[str,Any]]=(),**context: Any):
    if motif_type not in EMAIL_MOTIFS: raise ValueError(f"unsupported email motif template: {motif_type}")
    return _with(build_motif_state(motif_type,focal_id,start,end,relations,observations,policy="email_motif_v1"),**context)
