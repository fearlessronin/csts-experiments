from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
from typing import Any

import polars as pl

from csts.ids import canonical_id, normalize_ip
from csts.schema import EntityType, RelationshipType


@dataclass
class CSTSZDTDataset:
    rows: list[dict[str, Any]]
    feature_names: list[str]
    x: list[list[float]]
    y: list[int]
    destination_sets: list[set[str]]
    global_destination_history: set[str]


def _root() -> Path:
    return Path(__file__).resolve().parents[2]


def _parse_ts(ts: str) -> datetime:
    return datetime.fromisoformat(str(ts))


def _window_bucket(ts: str, window_minutes: int) -> int:
    return int(_parse_ts(ts).timestamp()) // (window_minutes * 60)


def _load_substrate(env: str, root: Path | None = None) -> tuple[dict[str, str], list[dict[str, Any]]]:
    base = Path(root) if root else _root()
    entities = pl.read_parquet(base / 'data' / 'csts' / f'{env}_entities.parquet')
    edges = pl.read_parquet(base / 'data' / 'csts' / f'{env}_edges.parquet')
    entity_types = {str(r['entity_id']): str(r['entity_type']) for r in entities.select(['entity_id', 'entity_type']).iter_rows(named=True)}
    edge_rows: list[dict[str, Any]] = []
    for rec in edges.iter_rows(named=True):
        if str(rec.get('rel_type') or '') != RelationshipType.CONNECTS_TO.value:
            continue
        try:
            attrs = json.loads(rec.get('attrs_json') or '{}')
        except Exception:
            attrs = {}
        edge_rows.append({
            'src_id': str(rec.get('src_id') or ''),
            'dst_id': str(rec.get('dst_id') or ''),
            'rel_type': str(rec.get('rel_type') or ''),
            'ts': str(rec.get('ts') or ''),
            'attrs': attrs if isinstance(attrs, dict) else {},
        })
    edge_rows.sort(key=lambda r: (r['ts'], r['src_id'], r['dst_id']))
    return entity_types, edge_rows


def load_csts_zdt_rows(env: str, window_minutes: int = 30, *, root: Path | None = None) -> list[dict[str, Any]]:
    entity_types, edges = _load_substrate(env, root=root)
    rows_by_key: dict[tuple[str, int], dict[str, Any]] = {}
    conn_by_window: dict[int, list[dict[str, Any]]] = {}

    for ev in edges:
        wb = _window_bucket(ev['ts'], window_minutes)
        conn_by_window.setdefault(wb, []).append(ev)
        src = ev['src_id']
        dst = ev['dst_id']
        if entity_types.get(src) != EntityType.HOST.value:
            continue
        key = (src, wb)
        rec = rows_by_key.setdefault(key, {
            'env': env,
            'host_id': src,
            'window_bucket': wb,
            'connects_to_count': 0,
            'dst_hosts': set(),
            'dst_nodes': set(),
            'unique_ports': set(),
            'total_bytes': 0.0,
            'labels': [],
        })
        rec['connects_to_count'] += 1
        rec['dst_nodes'].add(dst)
        if entity_types.get(dst) == EntityType.HOST.value:
            rec['dst_hosts'].add(dst)
        dport = ev['attrs'].get('dst_port')
        if dport not in (None, ''):
            try:
                rec['unique_ports'].add(int(float(dport)))
            except Exception:
                pass
        bo = ev['attrs'].get('bytes_out', 0) or 0
        bi = ev['attrs'].get('bytes_in', 0) or 0
        try:
            rec['total_bytes'] += float(bo) + float(bi)
        except Exception:
            pass
        rec['labels'].append(int(ev['attrs'].get('label', 0) or 0))

    # window graph structure features
    for (host_id, wb), rec in rows_by_key.items():
        events = conn_by_window.get(wb, [])
        adj: dict[str, set[str]] = {}
        degree_count: dict[str, int] = {}
        for ev in events:
            s = ev['src_id']
            d = ev['dst_id']
            adj.setdefault(s, set()).add(d)
            adj.setdefault(d, set()).add(s)
            degree_count[s] = degree_count.get(s, 0) + 1
            degree_count[d] = degree_count.get(d, 0) + 1
        visited = {host_id}
        frontier = {host_id}
        within2 = {host_id}
        for _ in range(2):
            nxt: set[str] = set()
            for node in frontier:
                for neigh in adj.get(node, set()):
                    if neigh not in visited:
                        visited.add(neigh)
                        nxt.add(neigh)
            within2.update(nxt)
            frontier = nxt
            if not frontier:
                break
        rec['entity_degree'] = float(degree_count.get(host_id, 0))
        rec['neighbor_degree_sum'] = float(sum(degree_count.get(n, 0) for n in adj.get(host_id, set())))
        rec['two_hop_expansion'] = float(max(0, len(within2 - {host_id})))

    rows: list[dict[str, Any]] = []
    for (_host_id, _wb), rec in sorted(rows_by_key.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        rows.append({
            'env': env,
            'host_id': rec['host_id'],
            'window_bucket': int(rec['window_bucket']),
            'connects_to_count': int(rec['connects_to_count']),
            'unique_dst_hosts': int(len(rec['dst_hosts'])),
            'unique_ports': int(len(rec['unique_ports'])),
            'total_bytes': float(rec['total_bytes']),
            'two_hop_expansion': float(rec.get('two_hop_expansion', 0.0)),
            'entity_degree': float(rec.get('entity_degree', 0.0)),
            'neighbor_degree_sum': float(rec.get('neighbor_degree_sum', 0.0)),
            'dst_hosts': set(rec['dst_hosts']),
            'label': int(max(rec['labels']) if rec['labels'] else 0),
        })
    return rows


def build_csts_zdt_dataset(env: str, window_minutes: int = 30, *, destination_history: set[str] | None = None, destination_host_freq: dict[str, int] | None = None, progressive_training_history: bool = False, root: Path | None = None, train_only_history: bool = True) -> CSTSZDTDataset:
    assert train_only_history is True, 'CSTS ZDT history transforms must be training-only'
    rows = load_csts_zdt_rows(env, window_minutes=window_minutes, root=root)
    hist = set(destination_history or set())
    host_freq = dict(destination_host_freq or {})
    out_rows: list[dict[str, Any]] = []
    for r in rows:
        rr = dict(r)
        dsts = set(rr.get('dst_hosts', set()))
        rr['new_dst_ratio'] = (sum(1 for d in dsts if d not in hist) / float(len(dsts))) if dsts else 0.0
        rr['dst_host_rarity_score'] = (sum(1.0 / max(1, int(host_freq.get(d, 0) or 1)) for d in dsts) / float(len(dsts))) if dsts else 0.0
        out_rows.append(rr)
        if progressive_training_history:
            hist.update(dsts)
            for d in dsts:
                host_freq[d] = host_freq.get(d, 0) + 1
    feature_names = [
        'connects_to_count',
        'unique_dst_hosts',
        'two_hop_expansion',
        'dst_host_rarity_score',
        'entity_degree',
        'neighbor_degree_sum',
        'new_dst_ratio',
    ]
    x = [[float(r.get(name, 0.0)) for name in feature_names] for r in out_rows]
    y = [int(r['label']) for r in out_rows]
    dst_sets = [set(r.get('dst_hosts', set())) for r in out_rows]
    gh = set()
    for ds in dst_sets:
        gh.update(ds)
    return CSTSZDTDataset(out_rows, feature_names, x, y, dst_sets, gh)


def split_in_domain_time_order(dataset: CSTSZDTDataset, train_fraction: float = 0.7) -> tuple[CSTSZDTDataset, CSTSZDTDataset]:
    rows = dataset.rows
    n = len(rows)
    cut = max(1, min(n - 1, int(n * train_fraction)))
    labels = [int(r.get('label', 0)) for r in rows]
    pos_idx = [i for i, v in enumerate(labels) if v == 1]
    if pos_idx:
        if sum(labels[:cut]) == 0:
            cut = max(cut, pos_idx[0] + 1)
        if sum(labels[cut:]) == 0 and len(pos_idx) >= 2:
            cut = min(cut, pos_idx[-1])
    cut = max(1, min(n - 1, cut))

    def _subset(start: int, end: int) -> CSTSZDTDataset:
        sub = rows[start:end]
        feat = list(dataset.feature_names)
        x = [[float(r.get(name, 0.0)) for name in feat] for r in sub]
        y = [int(r['label']) for r in sub]
        dst_sets = [set(r.get('dst_hosts', set())) for r in sub]
        gh = set()
        for ds in dst_sets:
            gh.update(ds)
        return CSTSZDTDataset(sub, feat, x, y, dst_sets, gh)

    return _subset(0, cut), _subset(cut, n)
