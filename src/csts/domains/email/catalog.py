"""Truthful capability and mapping metadata for target corpora."""
from __future__ import annotations

DATASETS={
 "sting9":{"display_name":"Sting9","access":"public/manual","format":"structured export","privacy":"source_scoped"},
 "phishing_pot":{"display_name":"Phishing Pot","access":"public/manual","format":"EML","privacy":"redacted"},
 "enron":{"display_name":"Enron Email Corpus","access":"public/manual","format":"EML","privacy":"retain"},
 "epvme":{"display_name":"EPVME","access":"public/manual","format":"EML","privacy":"source_scoped"},
 "major":{"display_name":"MeAJOR","access":"public/manual","format":"CSV","privacy":"source_scoped"},
 "phishing_merged_2025":{"display_name":"2025 Merged Phishing Dataset","access":"public/manual","format":"CSV","privacy":"source_scoped"},
 "llm_phishing_2026":{"display_name":"2026 LLM Phishing Corpus","access":"public/manual","format":"CSV","privacy":"source_scoped"},
 "cambridge_phishing":{"display_name":"Cambridge Phishing","access":"restricted","format":"contract","privacy":"redacted"},
 "cambridge_spam":{"display_name":"Cambridge Spam","access":"restricted","format":"contract","privacy":"redacted"},
 "cambridge_abusix":{"display_name":"Cambridge Abusix","access":"restricted","format":"contract","privacy":"redacted"},
}
CAPABILITY_NAMES=("raw_message","message_time","ingestion_time","sender_identity","sender_domain","recipient_identity","mailbox_identity","message_id","raw_headers","received_chain","reply_to","return_path","spf","dkim","dmarc","arc","source_ip","asn","dns","urls","attachments","content","persistent_relationships","natural_benign","natural_malicious","synthetic_attack","labels","llm_origin","redaction","anonymization")

def capabilities(dataset: str) -> dict[str,str]:
    if dataset not in DATASETS: raise KeyError(dataset)
    states={name:"UNAVAILABLE" for name in CAPABILITY_NAMES}
    if dataset in {"phishing_pot","enron","epvme"}: states.update({k:"OBSERVED" for k in ("raw_message","message_time","sender_identity","sender_domain","message_id","raw_headers","received_chain","reply_to","return_path","urls","attachments","content")})
    if dataset=="sting9": states.update({k:"OBSERVED" for k in ("message_time","sender_domain","message_id","raw_headers","spf","dkim","dmarc","arc","urls","attachments","labels","natural_malicious")}); states["source_ip"]="REDACTED"; states["recipient_identity"]="REDACTED"
    if dataset=="phishing_pot": states.update({"natural_malicious":"OBSERVED","recipient_identity":"REDACTED","anonymization":"OBSERVED"})
    if dataset=="enron": states.update({"recipient_identity":"OBSERVED","mailbox_identity":"OBSERVED","persistent_relationships":"DERIVED","natural_benign":"OBSERVED"}); states.update({k:"UNAVAILABLE" for k in ("spf","dkim","dmarc","arc")})
    if dataset=="epvme": states.update({"synthetic_attack":"OBSERVED","labels":"OBSERVED","spf":"OBSERVED","dmarc":"OBSERVED"})
    if dataset in {"major","phishing_merged_2025","llm_phishing_2026"}: states.update({"content":"OBSERVED","labels":"OBSERVED","sender_domain":"DERIVED","urls":"DERIVED"})
    if dataset=="phishing_merged_2025": states.update({"natural_benign":"OBSERVED","natural_malicious":"OBSERVED"})
    if dataset=="llm_phishing_2026": states.update({"llm_origin":"OBSERVED","synthetic_attack":"OBSERVED"})
    if dataset.startswith("cambridge_"): states={name:"UNAVAILABLE" for name in CAPABILITY_NAMES}; states["redaction"]="OBSERVED"
    return states

MAPPING_CONCEPTS=(
 ("message","EmailMessage","MAPPED",""),("message_time","event_time","MAPPED",""),("message_id","EmailMessage identity","MAPPED",""),
 ("raw_headers","RawArtifactRef/evidence","PRESERVED",""),("sender","Mailbox/ExternalEntity","MAPPED",""),("recipient","Mailbox","MAPPED","privacy policy applies"),
 ("urls","CONTAINS_URL","DERIVED","parsed from content"),("attachments","HAS_ATTACHMENT/File","MAPPED",""),("authentication","Authentication Observation","MAPPED","when present"),
 ("labels","Annotation","MAPPED","kept outside canonical state"),("active_content","none","DROPPED","never executed or rendered"),("display_name_identity","none","UNREPRESENTABLE","display name alone is insufficient identity evidence"),
)
