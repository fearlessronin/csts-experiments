from __future__ import annotations
import hashlib
from pathlib import Path
from experiments.run_robustness_eval import _isolated_workspace

def _digest(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def test_isolated_perturbation_does_not_modify_envb(tmp_path: Path):
    root=Path(__file__).resolve().parents[1]; originals={p.name:_digest(p) for p in (root/"data/raw/envB").glob("*.csv")}
    work,_=_isolated_workspace("P1",tmp_path); (work/"data/raw/envB/auth_envB.csv").write_text("changed")
    assert originals=={p.name:_digest(p) for p in (root/"data/raw/envB").glob("*.csv")}
def test_isolated_inputs_are_deterministic(tmp_path: Path):
    first,_=_isolated_workspace("P2",tmp_path/"a"); second,_=_isolated_workspace("P2",tmp_path/"b")
    assert _digest(first/"data/raw/envB/flow_envB.csv")==_digest(second/"data/raw/envB/flow_envB.csv")
