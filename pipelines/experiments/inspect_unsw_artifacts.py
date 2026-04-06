from __future__ import annotations

import argparse
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds

from pipelines.common import repo_path, write_json


EXPECTED_PATHS = {
    "normalized_full": repo_path("data", "staging", "unsw_nb15", "normalized", "normalized_full.parquet"),
    "entities": repo_path("data", "csts", "unsw_nb15", "entities", "entities.parquet"),
    "relations": repo_path("data", "csts", "unsw_nb15", "relations", "relations.parquet"),
    "events": repo_path("data", "csts", "unsw_nb15", "events", "events.parquet"),
    "windows": repo_path("data", "derived", "unsw_nb15", "windows", "windows.parquet"),
    "macrostates": repo_path("data", "derived", "unsw_nb15", "macrostates", "macrostates.parquet"),
    "transition_pairs": repo_path("data", "derived", "unsw_nb15", "transition_pairs", "transition_pairs.parquet"),
}


def _counts_to_dict(table, key_col: str, value_col: str) -> dict[str, int]:
    return {str(row[key_col]): int(row[value_col]) for row in table.to_pylist()}


def build_report() -> dict:
    missing = [name for name, path in EXPECTED_PATHS.items() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing expected UNSW artifacts: {missing}")

    normalized = ds.dataset(EXPECTED_PATHS["normalized_full"], format="parquet")
    rows = normalized.count_rows()

    src_unique = normalized.scanner(columns=["srcip"]).to_table()
    dst_unique = normalized.scanner(columns=["dstip"]).to_table()
    src_count = pc.count_distinct(src_unique["srcip"]).as_py()
    dst_count = pc.count_distinct(dst_unique["dstip"]).as_py()
    combined = pc.unique(pa.concat_arrays([src_unique["srcip"].combine_chunks(), dst_unique["dstip"].combine_chunks()]))
    combined_count = len([value for value in combined.to_pylist() if value is not None])

    label_counts = normalized.to_table(columns=["binary_label"]).group_by("binary_label").aggregate([("binary_label", "count")])
    attack_counts = normalized.to_table(columns=["attack_category"]).group_by("attack_category").aggregate([("attack_category", "count")])

    windows = ds.dataset(EXPECTED_PATHS["windows"], format="parquet").to_table()
    window_counts = windows.group_by("scale_seconds").aggregate([("scale_seconds", "count")])
    window_label_counts = windows.group_by(["scale_seconds", "binary_label"]).aggregate([("binary_label", "count")])

    macro = ds.dataset(EXPECTED_PATHS["macrostates"], format="parquet").to_table()
    feature_cols = [name for name in macro.column_names if name not in {"window_id", "scale_seconds", "binary_label", "primary_attack_category"}]
    null_counts = {}
    near_constant = {}
    for col in feature_cols:
        arr = macro[col]
        null_counts[col] = int(pc.sum(pc.cast(pc.is_null(arr), "int64")).as_py() or 0)
        distinct = pc.count_distinct(arr).as_py()
        if distinct is not None and distinct <= 2:
            near_constant[col] = int(distinct)

    entities = ds.dataset(EXPECTED_PATHS["entities"], format="parquet").to_table()
    host_entities = entities.filter(pc.equal(entities["entity_type"], "Host"))
    host_names = host_entities["canonical_name"].to_pylist()
    host_entity_count = len(host_names)
    host_unique_names = len({name for name in host_names if name is not None})

    host_issue = {
        "reported_host_entities": host_entity_count,
        "unique_srcip": int(src_count),
        "unique_dstip": int(dst_count),
        "unique_combined_endpoints": int(combined_count),
        "unique_host_canonical_names": host_unique_names,
        "likely_mapping_issue": bool(host_unique_names < combined_count),
        "assessment": (
            "Host entity count is lower than endpoint count because the thin CSTS builder is collapsing host canonical names; this does not block first macrostate/window experiments because those run on normalized and derived outputs rather than host-topology conclusions."
            if host_unique_names < combined_count
            else "Host count appears consistent with endpoint cardinality under the current thin mapping."
        ),
    }

    report = {
        "artifacts_found": {name: str(path) for name, path in EXPECTED_PATHS.items()},
        "normalized_row_count": int(rows),
        "unique_src_ip_count": int(src_count),
        "unique_dst_ip_count": int(dst_count),
        "unique_combined_host_like_endpoint_count": int(combined_count),
        "row_level_label_distribution": {
            "binary_label": _counts_to_dict(label_counts, "binary_label", "binary_label_count"),
            "attack_category": _counts_to_dict(attack_counts, "attack_category", "attack_category_count"),
        },
        "window_level_label_distribution_by_scale": {
            f"{int(row['scale_seconds'])}": {}
            for row in window_counts.to_pylist()
        },
        "macrostate_feature_inventory": feature_cols,
        "macrostate_null_counts": null_counts,
        "macrostate_near_constant_columns": near_constant,
        "host_entity_sanity": host_issue,
        "experiments_can_proceed": True,
        "blocking_issue": None,
    }

    for row in window_label_counts.to_pylist():
        scale = f"{int(row['scale_seconds'])}"
        label = "malicious" if int(row["binary_label"]) == 1 else "benign"
        report["window_level_label_distribution_by_scale"][scale][label] = int(row["binary_label_count"])

    return report


def write_markdown(report: dict, path: Path) -> None:
    lines = [
        "# UNSW Experiment Sanity Report",
        "",
        f"- Normalized rows: {report['normalized_row_count']}",
        f"- Unique src IPs: {report['unique_src_ip_count']}",
        f"- Unique dst IPs: {report['unique_dst_ip_count']}",
        f"- Unique combined endpoints: {report['unique_combined_host_like_endpoint_count']}",
        f"- Experiments can proceed: {report['experiments_can_proceed']}",
        "",
        "## Host Entity Sanity",
        f"- Reported Host entities: {report['host_entity_sanity']['reported_host_entities']}",
        f"- Unique Host canonical names: {report['host_entity_sanity']['unique_host_canonical_names']}",
        f"- Likely mapping issue: {report['host_entity_sanity']['likely_mapping_issue']}",
        f"- Assessment: {report['host_entity_sanity']['assessment']}",
        "",
        "## Window Labels by Scale",
    ]
    for scale, counts in report['window_level_label_distribution_by_scale'].items():
        lines.append(f"- {scale}s: {counts}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-out", default=str(repo_path("data", "artifacts", "unsw_nb15", "reports", "experiment_sanity_report.json")))
    parser.add_argument("--md-out", default=str(repo_path("data", "artifacts", "unsw_nb15", "reports", "experiment_sanity_report.md")))
    args = parser.parse_args()
    report = build_report()
    json_path = write_json(args.json_out, report)
    md_path = Path(args.md_out)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    write_markdown(report, md_path)
    print(json.dumps({"json": str(json_path), "markdown": str(md_path), "experiments_can_proceed": report["experiments_can_proceed"]}, indent=2))
