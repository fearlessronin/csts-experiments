# table_v3_03_schema_robustness

- Source: `results/tables/table_email_schema_robustness.csv`
- Placement: `table`
- Validation: exact source values checked by `python -m experiments.generate_paper_tables --verify-only`

Only the P1 alias/case perturbation reduces literal source/event coverage. CSTS remains at complete coverage for all tested perturbations.
