from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import polars as pl

from csts.adapters.auth_adapter import adapt_auth_csv
from csts.adapters.flow_adapter import adapt_flow_csv
from csts.adapters.procfile_adapter import adapt_procfile_csv

ENTITY_COLUMNS = ["entity_id", "entity_type", "attrs_json", "t_start", "t_end", "source"]
EDGE_COLUMNS = ["src_id", "dst_id", "rel_type", "attrs_json", "ts", "source", "confidence"]


def _dedupe_entities(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = str(row["entity_id"])
        existing = by_id.get(key)
        if existing is None:
            item = dict(row)
            item["t_end"] = None
            by_id[key] = item
            continue
        existing["t_start"] = min(str(existing.get("t_start") or ""), str(row.get("t_start") or ""))
        # t_end remains null unless explicit retirement is introduced later.
        existing["t_end"] = None
        srcs = sorted(set([str(existing.get("source", "")), str(row.get("source", ""))]))
        existing["source"] = "|".join(s for s in srcs if s)
        try:
            a = json.loads(existing.get("attrs_json", "{}"))
        except json.JSONDecodeError:
            a = {}
        try:
            b = json.loads(row.get("attrs_json", "{}"))
        except json.JSONDecodeError:
            b = {}
        if isinstance(a, dict) and isinstance(b, dict):
            merged = {**a, **{k: v for k, v in b.items() if v not in (None, "")}}
            existing["attrs_json"] = json.dumps(merged, sort_keys=True)
    return [by_id[k] for k in sorted(by_id)]


def _dedupe_edges_exact(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str, str, str]] = set()
    out: list[dict[str, Any]] = []
    for row in rows:
        key = (
            str(row.get("src_id", "")),
            str(row.get("dst_id", "")),
            str(row.get("rel_type", "")),
            str(row.get("ts", "")),
            str(row.get("attrs_json", "")),
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(dict(row))
    return out


def _normalize_rows(rows: list[dict[str, Any]], columns: list[str]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        out.append({c: r.get(c) for c in columns})
    return out


def _write_parquet(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = _normalize_rows(rows, columns)
    frame = pl.DataFrame(rows, strict=False)
    # Ensure expected column order even if rows is empty.
    for col in columns:
        if col not in frame.columns:
            frame = frame.with_columns(pl.lit(None).alias(col))
    frame = frame.select(columns)
    frame.write_parquet(path)


def build_substrate_for_env(env: str, root: Path | None = None) -> tuple[Path, Path]:
    if env not in {"envA", "envB"}:
        raise ValueError(f"Unsupported env: {env}")
    base = Path(root) if root else Path(__file__).resolve().parents[2]
    raw_dir = base / "data" / "raw" / env
    if env == "envA":
        auth_file = raw_dir / "auth_envA.csv"
        flow_file = raw_dir / "flow_envA.csv"
        proc_file = raw_dir / "procfile_envA.csv"
    else:
        auth_file = raw_dir / "auth_envB.csv"
        flow_file = raw_dir / "flow_envB.csv"
        proc_file = raw_dir / "procfile_envB.csv"

    entities_a, edges_a = adapt_auth_csv(auth_file)
    entities_f, edges_f = adapt_flow_csv(flow_file)
    entities_p, edges_p = adapt_procfile_csv(proc_file)

    entities = _dedupe_entities(entities_a + entities_f + entities_p)
    edges = _dedupe_edges_exact(edges_a + edges_f + edges_p)
    edges.sort(key=lambda x: (str(x.get("ts", "")), str(x.get("src_id", "")), str(x.get("dst_id", "")), str(x.get("rel_type", ""))))

    out_dir = base / "data" / "csts"
    entities_path = out_dir / f"{env}_entities.parquet"
    edges_path = out_dir / f"{env}_edges.parquet"
    _write_parquet(entities_path, entities, ENTITY_COLUMNS)
    _write_parquet(edges_path, edges, EDGE_COLUMNS)
    return entities_path, edges_path
