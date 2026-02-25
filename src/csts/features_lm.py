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
class CSTSLMDataset:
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

    entity_types: dict[str, str] = {}
    for rec in entities.select(['entity_id', 'entity_type']).iter_rows(named=True):
        entity_types[str(rec['entity_id'])] = str(rec['entity_type'])

    edge_rows: list[dict[str, Any]] = []
    for rec in edges.iter_rows(named=True):
        attrs_raw = rec.get('attrs_json') or '{}'
        try:
            attrs = json.loads(attrs_raw)
        except Exception:
            attrs = {}
        edge_rows.append(
            {
                'src_id': str(rec.get('src_id') or ''),
                'dst_id': str(rec.get('dst_id') or ''),
                'rel_type': str(rec.get('rel_type') or ''),
                'ts': str(rec.get('ts') or ''),
                'source': str(rec.get('source') or ''),
                'confidence': float(rec.get('confidence') or 0.0),
                'attrs': attrs if isinstance(attrs, dict) else {},
            }
        )
    edge_rows.sort(key=lambda r: (r['ts'], r['src_id'], r['dst_id'], r['rel_type']))
    return entity_types, edge_rows


def _empty_user_window() -> dict[str, Any]:
    return {
        'auth_edges_count': 0,
        'auth_dst_hosts': set(),
        'auth_src_hosts': set(),
        'auth_labels': [],
        'auth_out_neighbors': set(),
        'user_exec_count': 0,
        'user_exec_processes': set(),
        'host_exec_processes': set(),
        'host_exec_count': 0,
        'proc_labels': [],
        'writes_count': 0,
        'modifies_count': 0,
        'procfile_labels': [],
        'flow_labels': [],
    }


def _compute_connectivity_features(
    user_rows: dict[tuple[str, int], dict[str, Any]],
    connect_events_by_window: dict[int, list[dict[str, Any]]],
    entity_types: dict[str, str],
) -> None:
    for (user_id, wb), rec in user_rows.items():
        starts = set(rec['auth_src_hosts']) | set(rec['auth_dst_hosts'])
        if not starts:
            rec['user_reached_external_count'] = 0.0
            rec['two_hop_host_expansion'] = 0.0
            continue
        connect_events = connect_events_by_window.get(wb, [])
        adj: dict[str, set[str]] = {}
        for ev in connect_events:
            s = ev['src_id']
            d = ev['dst_id']
            adj.setdefault(s, set()).add(d)
            adj.setdefault(d, set()).add(s)
        visited = set(starts)
        frontier = set(starts)
        within2 = set(starts)
        for _depth in range(2):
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
        external_count = sum(1 for n in within2 if entity_types.get(n) == EntityType.EXTERNAL_ENTITY.value)
        rec['user_reached_external_count'] = float(external_count)
        rec['two_hop_host_expansion'] = float(max(0, len(within2 - starts)))


def load_csts_lm_rows(env: str, window_minutes: int = 30, *, root: Path | None = None) -> list[dict[str, Any]]:
    entity_types, edges = _load_substrate(env, root=root)

    user_windows: dict[tuple[str, int], dict[str, Any]] = {}
    # host -> process execs for host-associated process activity
    host_execs_by_window: dict[int, dict[str, list[dict[str, Any]]]] = {}
    proc_file_by_window: dict[int, dict[str, list[dict[str, Any]]]] = {}
    connect_events_by_window: dict[int, list[dict[str, Any]]] = {}

    for ev in edges:
        rel = ev['rel_type']
        wb = _window_bucket(ev['ts'], window_minutes)
        attrs = ev['attrs']
        src = ev['src_id']
        dst = ev['dst_id']
        label = int(attrs.get('label', 0) or 0)

        if rel == RelationshipType.AUTHENTICATES_TO.value and src.startswith('user:'):
            key = (src, wb)
            rec = user_windows.setdefault(key, _empty_user_window())
            rec['auth_edges_count'] += 1
            rec['auth_out_neighbors'].add(dst)
            if entity_types.get(dst) == EntityType.HOST.value:
                rec['auth_dst_hosts'].add(dst)
            src_ip = attrs.get('src_ip')
            if src_ip:
                rec['auth_src_hosts'].add(canonical_id('host', ip=normalize_ip(src_ip)))
            rec['auth_labels'].append(label)
            continue

        if rel == RelationshipType.CONNECTS_TO.value:
            connect_events_by_window.setdefault(wb, []).append(ev)
            continue

        if rel == RelationshipType.EXECUTES.value:
            if src.startswith('host:'):
                host_execs_by_window.setdefault(wb, {}).setdefault(src, []).append(ev)
            elif src.startswith('user:'):
                key = (src, wb)
                rec = user_windows.setdefault(key, _empty_user_window())
                rec['user_exec_count'] += 1
                rec['auth_out_neighbors'].add(dst)
                rec['user_exec_processes'].add(dst)
                rec['proc_labels'].append(label)
            continue

        if rel in {RelationshipType.WRITES.value, RelationshipType.MODIFIES.value} and src.startswith('process:'):
            proc_file_by_window.setdefault(wb, {}).setdefault(src, []).append(ev)
            continue

    # Attach host-associated exec/procfile activity and direct flow labels to each user-window.
    for (user_id, wb), rec in user_windows.items():
        host_execs = host_execs_by_window.get(wb, {})
        auth_hosts = set(rec['auth_dst_hosts']) | set(rec['auth_src_hosts'])
        processes: set[str] = set(rec['user_exec_processes'])
        for h in auth_hosts:
            for ev in host_execs.get(h, []):
                rec['host_exec_count'] += 1
                processes.add(ev['dst_id'])
                rec['proc_labels'].append(int(ev['attrs'].get('label', 0) or 0))
        rec['host_exec_processes'] = processes

        # Flow labels tied to authenticated source hosts.
        for cev in connect_events_by_window.get(wb, []):
            if cev['src_id'] in rec['auth_src_hosts']:
                rec['flow_labels'].append(int(cev['attrs'].get('label', 0) or 0))

        pf = proc_file_by_window.get(wb, {})
        for pid in processes:
            for ev in pf.get(pid, []):
                if ev['rel_type'] == RelationshipType.WRITES.value:
                    rec['writes_count'] += 1
                elif ev['rel_type'] == RelationshipType.MODIFIES.value:
                    rec['modifies_count'] += 1
                rec['procfile_labels'].append(int(ev['attrs'].get('label', 0) or 0))

    _compute_connectivity_features(user_windows, connect_events_by_window, entity_types)

    rows: list[dict[str, Any]] = []
    for (user_id, wb), rec in sorted(user_windows.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        labels = rec['auth_labels'] + rec['proc_labels'] + rec['procfile_labels'] + rec['flow_labels']
        rows.append(
            {
                'env': env,
                'user_id': user_id,
                'window_bucket': int(wb),
                'auth_edges_count': int(rec['auth_edges_count']),
                'auth_dst_hosts': set(rec['auth_dst_hosts']),
                'auth_src_hosts': set(rec['auth_src_hosts']),
                'unique_dst_hosts': int(len(rec['auth_dst_hosts'])),
                'user_reached_external_count': float(rec.get('user_reached_external_count', 0.0)),
                'executes_count': int(rec['user_exec_count'] + rec['host_exec_count']),
                'writes_count': int(rec['writes_count']),
                'modifies_count': int(rec['modifies_count']),
                'user_degree': int(len(rec['auth_out_neighbors'])),
                'two_hop_host_expansion': float(rec.get('two_hop_host_expansion', 0.0)),
                'label': int(max(labels) if labels else 0),
            }
        )
    return rows


def build_csts_lm_dataset(
    env: str,
    window_minutes: int = 30,
    *,
    destination_history: set[str] | None = None,
    destination_host_freq: dict[str, int] | None = None,
    progressive_training_history: bool = False,
    root: Path | None = None,
    train_only_history: bool = True,
) -> CSTSLMDataset:
    assert train_only_history is True, 'CSTS history transforms must be training-only'
    rows = load_csts_lm_rows(env=env, window_minutes=window_minutes, root=root)
    hist = set(destination_history or set())
    host_freq = dict(destination_host_freq or {})

    out_rows: list[dict[str, Any]] = []
    for r in rows:
        rr = dict(r)
        dsts = set(rr.get('auth_dst_hosts', set()))
        if not dsts:
            rr['new_dst_hosts_ratio'] = 0.0
            rr['dst_host_rarity_score'] = 0.0
        else:
            rr['new_dst_hosts_ratio'] = sum(1 for d in dsts if d not in hist) / float(len(dsts))
            rr['dst_host_rarity_score'] = sum(1.0 / max(1, int(host_freq.get(d, 0) or 1)) for d in dsts) / float(len(dsts))
        out_rows.append(rr)
        if progressive_training_history:
            hist.update(dsts)
            for d in dsts:
                host_freq[d] = host_freq.get(d, 0) + 1

    feature_names = [
        'auth_edges_count',
        'unique_dst_hosts',
        'new_dst_hosts_ratio',
        'user_reached_external_count',
        'dst_host_rarity_score',
        'executes_count',
        'writes_count',
        'modifies_count',
        'user_degree',
        'two_hop_host_expansion',
    ]
    x = [[float(r.get(name, 0.0)) for name in feature_names] for r in out_rows]
    y = [int(r['label']) for r in out_rows]
    dest_sets = [set(r.get('auth_dst_hosts', set())) for r in out_rows]
    global_hist = set()
    for ds in dest_sets:
        global_hist.update(ds)
    return CSTSLMDataset(
        rows=out_rows,
        feature_names=feature_names,
        x=x,
        y=y,
        destination_sets=dest_sets,
        global_destination_history=global_hist,
    )


def split_in_domain_time_order(dataset: CSTSLMDataset, train_fraction: float = 0.7) -> tuple[CSTSLMDataset, CSTSLMDataset]:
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

    def _subset(start: int, end: int) -> CSTSLMDataset:
        sub = rows[start:end]
        feat = list(dataset.feature_names)
        x = [[float(r.get(name, 0.0)) for name in feat] for r in sub]
        y = [int(r['label']) for r in sub]
        dest_sets = [set(r.get('auth_dst_hosts', set())) for r in sub]
        hist = set()
        for ds in dest_sets:
            hist.update(ds)
        return CSTSLMDataset(sub, feat, x, y, dest_sets, hist)

    return _subset(0, cut), _subset(cut, n)
