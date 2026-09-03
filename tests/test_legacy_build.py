from pathlib import Path
from csts.graph_builder import EDGE_COLUMNS, ENTITY_COLUMNS, build_substrate_for_env

def test_existing_env_builds_and_imports():
    from csts.features_lm import build_csts_lm_dataset
    from csts.features_zdt import build_csts_zdt_dataset
    root=Path(__file__).resolve().parents[1]
    for env in ("envA", "envB"):
        entities, edges=build_substrate_for_env(env, root)
        assert entities.exists() and edges.exists()
    assert ENTITY_COLUMNS == ["entity_id","entity_type","attrs_json","t_start","t_end","source"]
    assert EDGE_COLUMNS == ["src_id","dst_id","rel_type","attrs_json","ts","source","confidence"]
