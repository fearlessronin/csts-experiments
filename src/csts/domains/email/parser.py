"""Safe, source-normalizing RFC/MIME parser; it never renders active content."""
from __future__ import annotations
from dataclasses import dataclass, field
from email import policy
from email.message import Message
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
import hashlib
import re
from typing import Iterable

URL_RE=re.compile(r"https?://[^\s<>\"']+", re.I)

@dataclass(frozen=True)
class ParsedAttachment:
    filename: str | None; content_type: str; size: int; sha256: str

@dataclass
class ParsedEmail:
    message_id: str | None; date: str | None; senders: list[str]; to: list[str]; cc: list[str]; bcc: list[str]
    reply_to: list[str]; return_path: str | None; subject: str | None; received: list[str]
    authentication_results: list[str]; arc_headers: list[str]; dkim_signatures: list[str]
    text_plain: list[str]; text_html: list[str]; attachments: list[ParsedAttachment]; urls: list[str]
    raw_headers: str; warnings: list[str]=field(default_factory=list); date_raw: str | None=None

def _addresses(msg: Message, name: str, warnings: list[str]) -> list[str]:
    try:
        values=msg.get_all(name, [])
        return [addr.strip().lower() for _,addr in getaddresses(values) if addr.strip()]
    except Exception as exc: warnings.append(f"{name}: {exc}"); return []

def _headers(msg: Message,name: str,warnings: list[str]) -> list[str]:
    try: return [str(v) for v in msg.get_all(name,[])]
    except Exception as exc: warnings.append(f"{name}: {exc}"); return []

def _header(msg: Message,name: str,warnings: list[str]) -> str | None:
    values=_headers(msg,name,warnings); return values[0].strip() if values and values[0].strip() else None

def parse_eml(raw: bytes) -> ParsedEmail:
    warnings: list[str]=[]
    try: msg=BytesParser(policy=policy.default).parsebytes(raw)
    except Exception as exc:
        warnings.append(f"parser: {exc}"); msg=BytesParser(policy=policy.compat32).parsebytes(raw)
    defects=getattr(msg, "defects", ())
    warnings.extend(f"defect:{type(d).__name__}:{d}" for d in defects)
    date=None
    raw_date=_header(msg,"Date",warnings)
    if raw_date:
        try: date=parsedate_to_datetime(raw_date).isoformat()
        except Exception as exc: warnings.append(f"Date: {exc}")
    plain: list[str]=[]; html: list[str]=[]; attachments: list[ParsedAttachment]=[]
    for part in msg.walk():
        if part.is_multipart(): continue
        payload=part.get_payload(decode=True) or b""
        disposition=part.get_content_disposition(); filename=part.get_filename(); ctype=part.get_content_type()
        if disposition=="attachment" or filename:
            attachments.append(ParsedAttachment(filename, ctype, len(payload), hashlib.sha256(payload).hexdigest())); continue
        if ctype in {"text/plain","text/html"}:
            try: text=payload.decode(part.get_content_charset() or "utf-8", errors="replace")
            except LookupError as exc: warnings.append(f"charset:{exc}"); text=payload.decode("utf-8", errors="replace")
            (plain if ctype=="text/plain" else html).append(text)
    header_end=raw.find(b"\r\n\r\n"); header_end=header_end if header_end >= 0 else raw.find(b"\n\n")
    raw_headers=raw[:header_end if header_end >= 0 else len(raw)].decode("utf-8", errors="replace")
    texts=plain+html
    urls=sorted({u.rstrip(".,);]") for text in texts for u in URL_RE.findall(text)})
    raw_mid=_header(msg,"Message-ID",warnings)
    try: arc_headers=[f"{k}: {v}" for k,v in msg.items() if k.lower().startswith("arc-")]
    except Exception as exc: warnings.append(f"ARC: {exc}"); arc_headers=[]
    auth_headers=[]
    for name in ("Authentication-Results","Authentication-Results-Original","ARC-Authentication-Results","Received-SPF","X-SPF-Result"):
        auth_headers.extend(f"{name}: {value}" for value in _headers(msg,name,warnings))
    return ParsedEmail(raw_mid, date, _addresses(msg,"From",warnings), _addresses(msg,"To",warnings), _addresses(msg,"Cc",warnings), _addresses(msg,"Bcc",warnings), _addresses(msg,"Reply-To",warnings), _header(msg,"Return-Path",warnings), _header(msg,"Subject",warnings), _headers(msg,"Received",warnings), auth_headers, arc_headers, _headers(msg,"DKIM-Signature",warnings), plain, html, attachments, urls, raw_headers, warnings, raw_date)
