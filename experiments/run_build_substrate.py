from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from csts.graph_builder import build_substrate_for_env


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build CSTS substrate artifacts for a target environment")
    parser.add_argument("--env", required=True, choices=["envA", "envB"], help="Target synthetic environment to build")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    root = ROOT
    entities_path, edges_path = build_substrate_for_env(args.env, root=root)
    print(f"wrote {entities_path}")
    print(f"wrote {edges_path}")


if __name__ == "__main__":
    main()
