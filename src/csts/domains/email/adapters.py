"""Source-specific policies over a shared, evidence-preserving EML mapper."""
from __future__ import annotations
import csv, hashlib, json, re, sys, zipfile
from pathlib import Path
from typing import Any, Iterable
from csts.core.observability import Observability
from csts.core.provenance import EvidenceClass, Provenance
from csts.core.observations import Observation
from csts.core.timestamp_quality import assess_timestamp
from csts.domains.email.authentication import AuthenticationObservation, AuthenticationType, VerificationBasis
from csts.domains.email.auth_headers import reported_results
from csts.domains.email.bundle import EmailCSTSBundle
from csts.domains.email.identity import MailboxPrivacyPolicy, mailbox_identity, message_identity, normalize_message_id
from csts.domains.email.parser import ParsedEmail, parse_eml
from csts.ids import canonical_id, dkim_selector_id, domain_id, normalize_domain, url_id

DATASET_POLICIES={
 "sting9": (MailboxPrivacyPolicy.SOURCE_SCOPED, EvidenceClass.OBSERVED),
 "phishing_pot": (MailboxPrivacyPolicy.REDACT, EvidenceClass.OBSERVED),
 "enron": (MailboxPrivacyPolicy.RETAIN, EvidenceClass.OBSERVED),
 "epvme": (MailboxPrivacyPolicy.SOURCE_SCOPED, EvidenceClass.SYNTHETIC),
 "major": (MailboxPrivacyPolicy.SOURCE_SCOPED, EvidenceClass.OBSERVED),
 "phishing_merged_2025": (MailboxPrivacyPolicy.SOURCE_SCOPED, EvidenceClass.OBSERVED),
 "llm_phishing_2026": (MailboxPrivacyPolicy.SOURCE_SCOPED, EvidenceClass.SYNTHETIC),
}
csv.field_size_limit(min(sys.maxsize,2_147_483_647))
DKIM_SELECTOR_RE=re.compile(r"\bs=([^;\s]+)",re.I); DKIM_DOMAIN_RE=re.compile(r"\bd=([^;\s]+)",re.I)

def _entity(entity_id: str, entity_type: str, attrs: dict[str,Any], provenance_id: str, event_time: str|None=None, observability: str="OBSERVED") -> dict[str,Any]:
    return {"entity_id":entity_id,"entity_type":entity_type,"attrs_json":json.dumps(attrs,sort_keys=True),"event_time":event_time,"ingestion_time":None,"valid_from":None,"valid_to":None,"provenance_id":provenance_id,"observability":observability}
def _edge(src: str,dst: str,rel: str,prov: str,event_time: str|None=None) -> dict[str,Any]:
    return {"relation_id":canonical_id("relation",src=src,dst=dst,rel=rel,event_time=event_time),"src_id":src,"dst_id":dst,"rel_type":rel,"attrs_json":"{}","event_time":event_time,"ingestion_time":None,"valid_from":None,"valid_to":None,"provenance_id":prov,"observability":"OBSERVED","confidence":1.0}

def _map_parsed(bundle: EmailCSTSBundle, parsed: ParsedEmail, raw: bytes, *, dataset: str, snapshot: str, source_record_id: str, privacy: MailboxPrivacyPolicy, evidence_class: EvidenceClass, labels: dict[str,Any]|None=None) -> None:
    edge_start, observation_start = len(bundle.edges), len(bundle.observations)
    raw_hash=hashlib.sha256(raw).hexdigest(); artifact_id=canonical_id("artifact",dataset=dataset,snapshot=snapshot,record=source_record_id,sha256=raw_hash); prov_id=canonical_id("provenance",artifact=artifact_id,adapter=f"{dataset}_adapter",version="1")
    msg_id,id_method=message_identity(dataset=dataset,snapshot=snapshot,message_id=parsed.message_id,source_record_id=source_record_id,raw_sha256=raw_hash,key_headers=parsed.raw_headers)
    bundle.artifacts.append({"artifact_id":artifact_id,"dataset_id":dataset,"dataset_version":snapshot,"location":source_record_id,"checksum":raw_hash,"media_type":"message/rfc822","record_type":"email","ingestion_time":None})
    bundle.provenance.append(Provenance(prov_id,dataset,snapshot,dataset,source_record_id,artifact_id,f"{dataset}_adapter","1",dataset,"1",None,None,1.0,evidence_class,dataset).to_record())
    content="\n".join(parsed.text_plain+parsed.text_html); lowered=content.lower()
    content_stats={"character_count":len(content),"word_count":len(content.split()),"url_count":len(parsed.urls),"attachment_count":len(parsed.attachments),"currency_token_count":sum(lowered.count(token) for token in ("$","usd","payment","invoice")),"credential_token_count":sum(lowered.count(token) for token in ("password","login","verify","account","click"))}
    message_row=_entity(msg_id,"EmailMessage",{"subject":parsed.subject,"message_id_raw":parsed.message_id,"identity_method":id_method,"has_content":bool(content),"content_statistics":content_stats,"parse_warnings":parsed.warnings},prov_id,parsed.date); bundle.entities.append(message_row)
    timestamp=assess_timestamp(parsed.date_raw,parsed.date)
    bundle.observations.append(Observation(canonical_id("observation",message=msg_id,type="TIMESTAMP_QUALITY"),"TIMESTAMP_QUALITY",msg_id,parsed.date,value={"quality":timestamp.quality.value,"reason_codes":timestamp.reason_codes,"source_value":parsed.date_raw},evidence=parsed.date_raw,provenance_id=prov_id,confidence=1.0).to_record())
    for role,addresses in (("SENT_BY",parsed.senders),("SENT_TO",parsed.to+parsed.cc+parsed.bcc)):
        for index,address in enumerate(addresses):
            role_privacy = MailboxPrivacyPolicy.HASH if dataset == "phishing_pot" and role == "SENT_BY" else privacy
            mailbox_id,stored=mailbox_identity(address,role_privacy,dataset=dataset,source_key=f"{source_record_id}:{role}:{index}")
            if mailbox_id:
                bundle.entities.append(_entity(mailbox_id,"Mailbox",{"address":stored},prov_id,observability="OBSERVED" if stored not in {"HASHED"} else "REDACTED")); bundle.edges.append(_edge(msg_id,mailbox_id,role,prov_id,parsed.date))
                if "@" in address:
                    try:
                        domain=normalize_domain(address.rsplit("@",1)[1]); did=domain_id(domain); bundle.entities.append(_entity(did,"Domain",{"domain":domain},prov_id)); bundle.edges.append(_edge(mailbox_id,did,"USES_DOMAIN",prov_id,parsed.date))
                    except UnicodeError:
                        parsed.warnings.append(f"invalid IDNA domain preserved only in raw evidence for {role}")
    for url in parsed.urls:
        try:
            uid=url_id(url); bundle.entities.append(_entity(uid,"URL",{"url":url},prov_id)); bundle.edges.append(_edge(msg_id,uid,"CONTAINS_URL",prov_id,parsed.date))
        except (ValueError,UnicodeError):
            parsed.warnings.append("invalid URL preserved only in raw evidence")
    for attachment in parsed.attachments:
        fid=canonical_id("file",sha256=attachment.sha256); bundle.entities.append(_entity(fid,"File",{"filename":attachment.filename,"sha256":attachment.sha256,"content_type":attachment.content_type,"size":attachment.size},prov_id)); bundle.edges.append(_edge(msg_id,fid,"HAS_ATTACHMENT",prov_id,parsed.date))
    for sig in parsed.dkim_signatures:
        sm,dm=DKIM_SELECTOR_RE.search(sig),DKIM_DOMAIN_RE.search(sig)
        if sm and dm:
            sid=dkim_selector_id(sm.group(1),dm.group(1)); bundle.entities.append(_entity(sid,"DKIMSelector",{"selector":sm.group(1),"domain":normalize_domain(dm.group(1))},prov_id)); bundle.edges.append(_edge(msg_id,sid,"SIGNED_BY",prov_id,parsed.date))
    headers = parsed.authentication_results if dataset != "enron" else ()
    for header_index, clause_index, mechanism, result, context in reported_results(headers):
        observation_id = canonical_id("observation", message=msg_id, provenance=prov_id,
                                      header=header_index, clause=clause_index, type=mechanism.value)
        observation = AuthenticationObservation(
            observation_id, mechanism, msg_id, result, parsed.date, provenance_id=prov_id,
            raw_evidence=headers[header_index], raw_evidence_ref=artifact_id, source_dataset=dataset,
            evidence_class=evidence_class.value, **context,
        )
        bundle.observations.append(observation.to_observation().to_record())
    if dataset=="enron":
        for atype in AuthenticationType:
            obs=AuthenticationObservation(canonical_id("observation",message=msg_id,type=atype.value),atype,msg_id,observability=Observability.UNAVAILABLE,provenance_id=prov_id,verification_basis=VerificationBasis.UNAVAILABLE,source_dataset=dataset,raw_evidence_ref=artifact_id,evidence_class=evidence_class.value).to_observation(); bundle.observations.append(obs.to_record())
    for key,value in (labels or {}).items():
        if value not in (None,""):
            bundle.annotations.append({"annotation_id":canonical_id("annotation",message=msg_id,type=key,value=value,source=dataset),"subject_id":msg_id,"annotation_type":key,"value_json":json.dumps(value),"source":dataset,"confidence":1.0,"event_time":parsed.date,"valid_from":None,"valid_to":None,"provenance_id":prov_id})
    # Mapping may discover additional recoverable defects after initial parsing.
    time_context = {"timestamp_quality": timestamp.quality.value,
                    "timestamp_basis": "message_date_header"}
    message_attrs = json.loads(message_row["attrs_json"])
    message_attrs.update(time_context, parse_warnings=parsed.warnings)
    message_row["attrs_json"] = json.dumps(message_attrs, sort_keys=True)
    for edge in bundle.edges[edge_start:]:
        edge["attrs_json"] = json.dumps(time_context, sort_keys=True)
    for observation in bundle.observations[observation_start:]:
        if observation["event_time"] is not None or observation["observation_type"] == "TIMESTAMP_QUALITY":
            value = json.loads(observation["value_json"])
            value.update(time_context)
            observation["value_json"] = json.dumps(value, sort_keys=True)
    bundle.parse_warnings.extend(f"{source_record_id}:{w}" for w in parsed.warnings)

def ingest_dataset(raw_path: Path, *, dataset: str, snapshot: str) -> EmailCSTSBundle:
    if dataset not in DATASET_POLICIES: raise ValueError(f"unsupported dataset: {dataset}")
    if not raw_path.exists(): raise FileNotFoundError(f"raw artifacts absent: {raw_path}")
    privacy,evidence=DATASET_POLICIES[dataset]; bundle=EmailCSTSBundle(); items=[]
    if raw_path.is_dir():
        items=[(str(p.relative_to(raw_path)),p.read_bytes(),{}) for p in sorted(raw_path.rglob("*.eml"))]
        for archive in sorted(raw_path.rglob("*.zip")):
            with zipfile.ZipFile(archive) as zipped:
                for name in sorted(n for n in zipped.namelist() if n.lower().endswith(".eml") and not n.endswith("/")):
                    items.append((f"{archive.name}!{name}",zipped.read(name),{"attack_scenario":Path(name).parts[0] if len(Path(name).parts)>1 else "unknown"}))
        for csv_path in sorted(raw_path.rglob("*.csv")):
            nested=ingest_dataset(csv_path,dataset=dataset,snapshot=snapshot)
            for name in ("entities","edges","observations","annotations","provenance","artifacts","parse_warnings"):
                getattr(bundle,name).extend(getattr(nested,name))
    elif raw_path.suffix.lower()==".eml": items=[(raw_path.name,raw_path.read_bytes(),{})]
    elif raw_path.suffix.lower()==".csv":
        with raw_path.open(encoding="utf-8-sig",newline="") as handle:
            for i,row in enumerate(csv.DictReader(handle)):
                lower={str(k).lower():v for k,v in row.items()}
                content=lower.get("raw_eml") or lower.get("message") or lower.get("content") or lower.get("body") or lower.get("email text") or ""
                aliases={"Message-ID":("message-id","message_id"),"Date":("date","timestamp","message_time"),"From":("from","sender","sender_email"),"To":("to","recipient","recipient_email"),"Subject":("subject",)}
                header_rows=[]
                for header,names in aliases.items():
                    value=next((lower.get(name) for name in names if lower.get(name)),None)
                    if value: header_rows.append(f"{header}: {value}")
                auth_parts=[f"{name}={lower[name]}" for name in ("spf","dkim","dmarc","arc") if lower.get(name)]
                if auth_parts: header_rows.append("Authentication-Results: source; "+"; ".join(auth_parts))
                if lower.get("dkim_selector") and lower.get("dkim_domain"): header_rows.append(f"DKIM-Signature: v=1; s={lower['dkim_selector']}; d={lower['dkim_domain']};")
                headers="\n".join(header_rows)
                raw=(headers+"\n\n"+content).encode(); labels={k:v for k,v in row.items() if k.lower() in {"label","email type","phishing","bec","scam","attack_type","verification","origin","llm_origin","source_corpus"}}
                items.append((lower.get("id") or lower.get("record_id") or str(i),raw,labels))
    else: raise ValueError("supported inputs are an EML file, EML directory, or CSV")
    if not items and not bundle.entities: raise ValueError(f"no ingestible email records found in {raw_path}")
    seen_message_ids: dict[str,str]={}
    for record,raw,labels in items:
        parsed=parse_eml(raw); normalized_mid=normalize_message_id(parsed.message_id); raw_hash=hashlib.sha256(raw).hexdigest()
        if normalized_mid and normalized_mid in seen_message_ids and seen_message_ids[normalized_mid] != raw_hash:
            parsed.warnings.append("reused Message-ID with distinct source evidence; fallback identity used")
            parsed.message_id=None
        elif normalized_mid: seen_message_ids[normalized_mid]=raw_hash
        _map_parsed(bundle,parsed,raw,dataset=dataset,snapshot=snapshot,source_record_id=record,privacy=privacy,evidence_class=evidence,labels=labels)
    for name in ("entities","edges","observations","annotations","provenance","artifacts"):
        rows=getattr(bundle,name); unique={json.dumps(r,sort_keys=True,default=str):r for r in rows}; setattr(bundle,name,[unique[k] for k in sorted(unique)])
    return bundle

class CambridgeAdapterContract:
    """Restricted-source contract; no data or successful ingestion is fabricated."""
    required_inputs=("raw message or structured export","source record identifier","access-authorized snapshot manifest")
    supported_datasets=("cambridge_phishing","cambridge_spam","cambridge_abusix")
    def ingest(self, *_: Any, **__: Any) -> EmailCSTSBundle: raise PermissionError("Cambridge corpus requires separately authorized source access")
