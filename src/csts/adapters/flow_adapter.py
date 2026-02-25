from __future__ import annotations

import csv
import ipaddress
import json
from pathlib import Path
from typing import Any

from csts.ids import canonical_id, normalize_ip
from csts.schema import EntityType, RelationshipType

ENVB_ALIASES: dict[str, list[str]] = {
    'time_seen': ['time_seen', 'ts', 'event_time', 'flow_ts'],
    'client': ['client', 'src_ip', 'client_ip', 'source', 'flow_client'],
    'server': ['server', 'dst_ip', 'dst_host', 'target', 'flow_server'],
    'dport': ['dport', 'dst_port', 'port'],
    'l4': ['l4', 'proto', 'protocol'],
    'tx_bytes': ['tx_bytes', 'bytes_out', 'sent_bytes'],
    'rx_bytes': ['rx_bytes', 'bytes_in', 'recv_bytes'],
    'label': ['label'],
}


def _entity(entity_id: str, entity_type: EntityType, attrs: dict[str, Any], ts: str, source: str) -> dict[str, Any]:
    return {
        'entity_id': entity_id,
        'entity_type': entity_type.value,
        'attrs_json': json.dumps(attrs, sort_keys=True),
        't_start': ts,
        't_end': ts,
        'source': source,
    }


def _edge(src_id: str, dst_id: str, attrs: dict[str, Any], ts: str, source: str) -> dict[str, Any]:
    return {
        'src_id': src_id,
        'dst_id': dst_id,
        'rel_type': RelationshipType.CONNECTS_TO.value,
        'attrs_json': json.dumps(attrs, sort_keys=True),
        'ts': ts,
        'source': source,
        'confidence': 1.0,
    }


def _is_internal_ip(value: str) -> bool:
    try:
        return ipaddress.ip_address(str(value).strip()).is_private
    except ValueError:
        return False


def _hostish(ip: str) -> tuple[str, EntityType, dict[str, Any]]:
    ip_norm = normalize_ip(ip)
    if _is_internal_ip(ip_norm):
        return canonical_id('host', ip=ip_norm), EntityType.HOST, {'ip': ip}
    return canonical_id('external', ip=ip_norm), EntityType.EXTERNAL_ENTITY, {'ip': ip}


def _resolve_envb_columns(fieldnames: list[str] | None) -> dict[str, str] | None:
    cols = set(fieldnames or [])
    resolved: dict[str, str] = {}
    for canon, aliases in ENVB_ALIASES.items():
        hit = next((a for a in aliases if a in cols), None)
        if hit is None and canon != 'label':
            return None
        if hit is not None:
            resolved[canon] = hit
    return resolved




def _unwrap_value(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    s = value.strip()
    if not s or not s.startswith('{'):
        return value
    try:
        parsed = json.loads(s)
    except Exception:
        return value
    if isinstance(parsed, dict) and 'value' in parsed:
        return parsed.get('value')
    return value


def _as_int(value: Any, default: int = 0) -> int:
    v = _unwrap_value(value)
    s = str(v or '').strip()
    if not s:
        return default
    try:
        return int(s)
    except Exception:
        try:
            return int(float(s))
        except Exception:
            return default

def adapt_flow_csv(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    entities: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    source = path.name
    with path.open('r', encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        cols = set(reader.fieldnames or [])
        is_env_a = {'ts', 'src_ip', 'dst_ip', 'src_port', 'dst_port', 'proto'}.issubset(cols)
        envb_map = _resolve_envb_columns(reader.fieldnames)
        is_env_b = envb_map is not None and not is_env_a
        for row in reader:
            if is_env_a:
                ts = row.get('ts', '')
                src_ip = row.get('src_ip', '')
                dst_ip = row.get('dst_ip', '')
                src_port = int(row.get('src_port', 0) or 0)
                dst_port = int(row.get('dst_port', 0) or 0)
                proto = row.get('proto', '')
                bytes_out = int(row.get('bytes_out', 0) or 0)
                bytes_in = int(row.get('bytes_in', 0) or 0)
                label = int(row.get('label', 0) or 0)
            elif is_env_b:
                assert envb_map is not None
                ts = str(_unwrap_value(row.get(envb_map['time_seen'], '')) or '')
                src_ip = str(_unwrap_value(row.get(envb_map['client'], '')) or '')
                dst_ip = str(_unwrap_value(row.get(envb_map['server'], '')) or '')
                src_port = None
                dst_port = _as_int(row.get(envb_map['dport'], 0), default=0)
                proto = str(_unwrap_value(row.get(envb_map['l4'], '')) or '')
                bytes_out = _as_int(row.get(envb_map['tx_bytes'], 0), default=0)
                bytes_in = _as_int(row.get(envb_map['rx_bytes'], 0), default=0)
                label_key = envb_map.get('label', 'label')
                label = _as_int(row.get(label_key, 0), default=0)
            else:
                raise ValueError(f'Unsupported flow schema for {path}')

            src_id, src_type, src_attrs = _hostish(src_ip)
            dst_id, dst_type, dst_attrs = _hostish(dst_ip)
            entities.append(_entity(src_id, src_type, src_attrs, ts, source))
            entities.append(_entity(dst_id, dst_type, dst_attrs, ts, source))
            edges.append(
                _edge(
                    src_id,
                    dst_id,
                    {
                        'src_ip': src_ip,
                        'dst_ip': dst_ip,
                        'src_port': src_port,
                        'dst_port': dst_port,
                        'proto': proto,
                        'bytes_out': bytes_out,
                        'bytes_in': bytes_in,
                        'label': label,
                    },
                    ts,
                    source,
                )
            )
    return entities, edges
