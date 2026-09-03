"""Produce the workspace-standard LaTeX-ready result table names."""
from __future__ import annotations
import csv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def _copy_csv(source: Path, target: Path) -> None:
    with source.open(newline="", encoding="utf-8") as src:
        rows=list(csv.reader(src))
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="", encoding="utf-8") as dst:
        csv.writer(dst, lineterminator="\n").writerows(rows)

def main() -> int:
    tables=ROOT/"results"/"tables"
    # The existing repository calls these experiments robustness and ZDT transfer.
    _copy_csv(tables/"table_robustness.csv", tables/"table_perturb.csv")
    _copy_csv(tables/"table_zdt_transfer.csv", tables/"table_integration.csv")
    return 0

if __name__ == "__main__": raise SystemExit(main())
