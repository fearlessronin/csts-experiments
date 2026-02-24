# Plan: Minimal CSTS Experimental Section

## Milestone 1 — Repo boots and runs
Acceptance:
- `python -m pip install -e .` works
- `python -m experiments.run_build_substrate --help` works

Validate:
- `python -m pip install -e .`
- `python -m experiments.run_build_substrate --help`

## Milestone 2 — Synthetic raw data generation (Env A, Env B)
Acceptance:
- `python -m experiments.make_synth_data` writes raw CSVs for envA and envB

Validate:
- `python -m experiments.make_synth_data`
- `ls data/raw/envA data/raw/envB`

## Milestone 3 — CSTS adapters + substrate builder
Acceptance:
- Builds `data/csts/envA_entities.parquet`, `envA_edges.parquet`, same for envB

Validate:
- `python -m experiments.run_build_substrate --env envA`
- `python -m experiments.run_build_substrate --env envB`

## Milestone 4 — Baseline feature pipeline (event-centric)
Acceptance:
- `python -m experiments.run_train_eval_lm --baseline` produces metrics JSON/CSV

Validate:
- `python -m experiments.run_train_eval_lm --baseline --train envA --test envB`

## Milestone 5 — CSTS feature pipeline + transfer table
Acceptance:
- Produces `results/tables/table_transfer.csv`

Validate:
- `python -m experiments.run_all_transfer`
- `cat results/tables/table_transfer.csv`

## Milestone 6 — Perturbation harness + robustness table
Acceptance:
- Produces `results/tables/table_perturb.csv`

Validate:
- `python -m experiments.run_perturbation_eval`
- `cat results/tables/table_perturb.csv`

## Milestone 7 — Integration cost table
Acceptance:
- Produces `results/tables/table_integration.csv` (LOC + mapping rules + runtime)

Validate:
- `python -m experiments.run_integration_cost`
- `cat results/tables/table_integration.csv`
