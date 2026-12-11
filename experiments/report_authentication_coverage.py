"""Recount authentication coverage from an existing canonical snapshot."""
import argparse
import json
from pathlib import Path

import polars as pl

from csts.domains.email.auth_states import build_authentication_state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_directory", type=Path)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--snapshot", required=True)
    args = parser.parse_args()
    path = args.snapshot_directory
    entities = pl.read_parquet(path / "entities.parquet").filter(pl.col("entity_type") == "EmailMessage")
    observations = pl.read_parquet(path / "observations.parquet")
    start, end = "1970-01-01T00:00:00Z", "2031-01-01T00:00:00Z"
    state = build_authentication_state(
        args.dataset, start, end, (), observations.iter_rows(named=True),
        entities=entities.iter_rows(named=True), dataset=args.dataset,
        snapshot=args.snapshot, scope_kind="cohort",
    )
    mechanisms = state.summaries["mechanisms"]
    print(json.dumps({
        "dataset": args.dataset, "snapshot": args.snapshot,
        "basis": "existing canonical materialization; no artifact reingestion",
        "window": [start, end], "policy": "strict/1",
        "all_message_rows": entities.height,
        "eligible_messages": state.summaries["eligible_message_count"],
        "mechanisms": mechanisms,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
