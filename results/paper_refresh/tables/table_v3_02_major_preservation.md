# table_v3_02_major_preservation

- Source: `results/tables/table_email_snapshot_baseline.csv`
- Placement: `table*`
- Validation: exact source values checked by `python -m experiments.generate_paper_tables --verify-only`

CSTS does not materially outperform the source/event representation. It preserves predictive utility while decoupling the model from source-specific semantics; bootstrap intervals overlap, so no significant improvement is claimed.
