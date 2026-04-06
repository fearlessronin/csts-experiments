# csts-experiments

Experimental repository for evaluating CSTS-style canonical graph substrates versus event-centric baselines on cross-environment transfer tasks.

This repo currently implements:
- deterministic synthetic telemetry generation for two environments (`envA`, `envB`)
- CSTS substrate construction (canonical entities/edges parquet)
- transfer evaluation for a lateral movement (LM) task
- schema-perturbation robustness experiments
- a zero-day telemetry style (ZDT) transfer experiment (baseline + CSTS)

This is an experiment repo, not a production system. It intentionally includes generated `data/` and `results/` artifacts for reproducibility and review.

## What These Experiments Represent

The core question is whether a canonical entity-relationship substrate (CSTS) improves transfer across environments with schema differences compared to raw event-centric features.

Two environments are simulated:
- `envA`: one telemetry schema and behavioral distribution
- `envB`: a different schema with representational gap and missingness/format differences

Two modeling approaches are compared:
- `baseline` (event-centric): features built directly from raw CSV fields
- `csts` (graph-centric): features built only from canonical CSTS entities/edges parquet outputs

Three evaluation families are implemented:
1. `LM transfer` (lateral movement detection proxy)
2. `Schema perturbation robustness` (targeted schema breakage on `envB` raw telemetry)
3. `ZDT transfer` (flow-centric transfer task using raw-vs-CSTS features)

## Current Status (Implemented So Far)

### Milestone 1: Repo Bootstrapping
Implemented:
- editable install support via `pyproject.toml`
- `experiments/run_build_substrate.py` CLI scaffold (later expanded into real substrate builder)

Validation used:
- `python -m pip install -e .`
- `python -m experiments.run_build_substrate --help`

### Milestone 2: Synthetic Raw Data Generation (EnvA / EnvB)
Implemented:
- `experiments/make_synth_data.py`
- deterministic synthetic generation (`--seed`, default `42`)
- raw CSVs for auth, flow, proc/file telemetry for `envA` and `envB`
- schema differences between `envA` and `envB`
- labels (`label=0/1`) in each raw file
- injected attack motifs / malicious windows

Outputs:
- `data/raw/envA/auth_envA.csv`
- `data/raw/envA/flow_envA.csv`
- `data/raw/envA/procfile_envA.csv`
- `data/raw/envB/auth_envB.csv`
- `data/raw/envB/flow_envB.csv`
- `data/raw/envB/procfile_envB.csv`

### Milestone 3: CSTS Substrate Builder (Canonical Entities / Edges)
Implemented:
- canonical schema enums in `src/csts/schema.py`
- stable hashing and normalization in `src/csts/ids.py`
- adapters for auth / flow / procfile in `src/csts/adapters/`
- substrate orchestration and parquet writing in `src/csts/graph_builder.py`
- real CLI in `experiments/run_build_substrate.py`

Canonical output schemas (column order enforced):
- entities parquet: `[entity_id, entity_type, attrs_json, t_start, t_end, source]`
- edges parquet: `[src_id, dst_id, rel_type, attrs_json, ts, source, confidence]`

Key properties:
- deterministic IDs (`sha256` with type prefixes)
- `attrs_json` stored as JSON strings (not nested structs)
- entity dedup by `entity_id`
- edge exact dedup by `(src,dst,rel_type,ts,attrs_json)`
- provenance in `source`

Outputs:
- `data/csts/envA_entities.parquet`
- `data/csts/envA_edges.parquet`
- `data/csts/envB_entities.parquet`
- `data/csts/envB_edges.parquet`

### Milestone 4: Event-Centric Baseline LM Pipeline
Implemented:
- `src/baselines/event_features.py`
- `experiments/run_train_eval_lm.py` with `--baseline`
- deterministic logistic-regression fallback trainer (pure Python) if sklearn unavailable
- threshold sweep metrics (`best_f1`, `best_f1_threshold`)
- diagnostics (class distribution, score stats, predictions)
- leakage checks and guardrails

Outputs:
- `results/metrics/lm_baseline_envA_to_envA.json`
- `results/metrics/lm_baseline_envA_to_envB.json`

### Milestone 5: CSTS LM Features + Transfer Table
Implemented:
- `src/csts/features_lm.py`
- `experiments/run_train_eval_lm.py` with `--csts`
- `experiments/run_all_transfer.py`
- `results/tables/table_transfer.csv`

CSTS LM features include:
- auth graph counts / unique destinations / new destination ratio
- connectivity reachability and destination rarity
- proc/file edge counts
- graph degree and two-hop expansion
- train-only history enforcement for historical features

Outputs:
- `results/metrics/lm_csts_envA_to_envA.json`
- `results/metrics/lm_csts_envA_to_envB.json`
- `results/tables/table_transfer.csv`

### Robustness Extension: Schema-Breakage Targeted Perturbation Harness
Implemented (beyond original plan milestone naming):
- `experiments/run_schema_perturb.py`
- `experiments/run_robustness_eval.py`
- targeted perturbations for `envB` raw test telemetry (`P0..P3`)

Perturbations include:
- baseline-critical field rename/delete targeting
- timestamp format shifts
- nested JSON reshapes
- value-type coercions
- label fields protected (not perturbed)

CSTS robustness additions:
- alias recovery in adapters for renamed `envB` fields
- tolerant parsing for nested JSON wrappers and type coercions

Outputs:
- `data/perturb/envB/P0..P3/*`
- `results/tables/table_robustness.csv`

### ZDT Transfer Extension (Flow-Centric)
Implemented:
- `src/baselines/event_features_zdt.py`
- `src/csts/features_zdt.py`
- `experiments/run_train_eval_zdt.py`
- `experiments/run_zdt_transfer.py`
- `results/tables/table_zdt_transfer.csv`

ZDT baseline features:
- `src_ip_count`
- `dst_ip_count`
- `unique_ports`
- `total_bytes`
- `new_dst_ratio` (raw-field based)

ZDT CSTS features:
- canonical host / `CONNECTS_TO` graph features
- `two_hop_expansion`
- `dst_host_rarity_score` (training-only)
- degree metrics
- `new_dst_ratio`

Additional diagnostics added:
- score means by class (positive vs negative)
- `AUROC(scores)` vs `AUROC(1-scores)`
- score inversion detection flag

## Repository Structure

- `experiments/`
  - CLI entrypoints for data generation, substrate builds, and evaluations
- `src/csts/`
  - schema, ID normalization, adapters, substrate builder, CSTS feature pipelines
- `src/baselines/`
  - event-centric baseline feature pipelines (LM and ZDT)
- `data/raw/`
  - synthetic raw telemetry per environment
- `data/csts/`
  - canonical substrate parquet outputs
- `data/perturb/`
  - schema perturbation variants for robustness experiments
- `results/metrics/`
  - JSON metrics outputs and run manifest
- `results/tables/`
  - aggregate CSV tables for paper/reporting

## How To Reproduce (End-to-End)

### 1) Install (Editable)
```powershell
python -m pip install -e .
```

### 2) Generate Synthetic Data
```powershell
python -m experiments.make_synth_data --seed 42
```

### 3) Build CSTS Substrates
Run sequentially (recommended) to avoid accidental races while data is being regenerated.

```powershell
python -m experiments.run_build_substrate --env envA
python -m experiments.run_build_substrate --env envB
```

### 4) LM Transfer (Baseline and CSTS)
Run combined transfer table:

```powershell
python -m experiments.run_all_transfer --seed 42
```

Or run directly:

```powershell
python -m experiments.run_train_eval_lm --baseline --train envA --test envA --seed 42
python -m experiments.run_train_eval_lm --baseline --train envA --test envB --seed 42
python -m experiments.run_train_eval_lm --csts --train envA --test envA --seed 42
python -m experiments.run_train_eval_lm --csts --train envA --test envB --seed 42
```

### 5) Schema-Perturbation Robustness
```powershell
python -m experiments.run_robustness_eval --seed 42
```

This generates:
- perturbed `envB` variants (`P0..P3`)
- robustness evaluation table (`results/tables/table_robustness.csv`)

### 6) ZDT Transfer (Baseline and CSTS)
```powershell
python -m experiments.run_zdt_transfer --seed 42
```

This generates:
- `results/metrics/zdt_*`
- `results/tables/table_zdt_transfer.csv`

## Key Outputs and What They Mean

### `results/tables/table_transfer.csv`
LM transfer summary for baseline vs CSTS:
- in-domain (`envA->envA`)
- cross-domain (`envA->envB`)

Columns:
- `f1_at_0p5`, `precision_at_0p5`, `recall_at_0p5`
- `auroc`
- `best_f1`, `best_f1_threshold`

### `results/tables/table_robustness.csv`
Schema perturbation robustness summary across perturb levels `P0..P3` for baseline and CSTS.

Use this to compare degradation trends as schema-breakage severity increases.

### `results/tables/table_zdt_transfer.csv`
Flow-centric ZDT transfer summary for baseline vs CSTS:
- in-domain (`envA->envA`)
- cross-domain (`envA->envB`)

This table should be interpreted with the score diagnostics printed by `run_train_eval_zdt`, especially when inversion is detected.

## Reproducibility and Determinism

Most CLIs accept `--seed` (default `42`).

Metrics runs write a manifest:
- `results/metrics/run_manifest.json`

Manifest fields include:
- `git_commit` (if available)
- `seed`
- `window_minutes`
- `train_env` / `test_env`
- `method`
- `timestamp`

## Diagnostics and Guardrails Implemented

### Leakage guardrails
- label column is excluded from feature matrices (explicit checks)
- CSTS history-based features (`new_dst_*`, rarity) use train-only history/statistics
- train-only history mode is asserted in CSTS feature builders

### Threshold robustness
Metrics include both:
- `f1_at_0p5`
- `best_f1` with `best_f1_threshold`

### Score inversion diagnostics (especially ZDT)
For ZDT runs the evaluator prints:
- mean predicted score for positives vs negatives
- `AUROC(scores)`
- `AUROC(1-scores)`
- `score_inversion_likely`

This prevents misinterpreting inverted scoring as complete failure.

## Current Caveats / Known Issues

### 1) ZDT CSTS cross-domain polarity / inversion remains unresolved
Current state:
- ZDT synthetic data was improved to reduce sparsity and avoid trivial separability for the baseline
- baseline ZDT now produces plausible non-degenerate metrics
- CSTS ZDT cross-domain still exhibits score inversion in some runs/settings

A minimal polarity-stability patch was attempted in `experiments/run_train_eval_zdt.py`:
- prints per-feature class means in train/test
- detects sign flips
- applies train-only transform to flipped features (clip to train p5/p95 then abs deviation from train mean)

This patch did **not** fully resolve the CSTS ZDT cross-domain inversion issue.

Implication:
- `table_zdt_transfer.csv` is useful for diagnosis and method iteration,
- but ZDT CSTS cross-domain results should be treated as a work-in-progress until inversion is corrected.

### 2) This repo intentionally includes generated artifacts
The current commit includes generated:
- raw data
- CSTS parquet outputs
- perturbation variants
- metrics and tables

That is helpful for reproducibility/review, but it increases repo size and churn.

### 3) External splunk/attack_data LM benchmark is currently a sparse strict benchmark
The external LM pipeline under experiments/external/lmd/ now supports:
- pinned splunk/attack_data harvesting (repo-tree only)
- ordered multi-signal proxy labeling (PROC_REMOTE AND NET_LM AND EFFECT)
- split selection (technique_disjoint preferred, host_disjoint fallback)
- robustness perturbations and bootstrap confidence intervals
However, under the current strict motif on the pinned corpus, positive windows are too sparse to meet the paper viability gates (target >=30 positives per env and >=20 train positives).
Implication:
- keep this result as a strict sparse external benchmark with documented ceiling evidence
- add a second public external corpus with richer LM telemetry/host diversity as the primary viability benchmark
See:
- experiments/external/lmd/README.md
- artifacts/external/lmd/manifests/env_manifest.json
- artifacts/external/lmd/tables/table_lmd_transfer.csv
### 4) Local temp artifacts are not part of committed outputs
Examples left untracked locally (if present):
- `__pycache__/`
- `data/perturb/_envB_backup_tmp/`
- `experiments/_write_test.tmp`

## Suggested Next Steps

1. Fix ZDT CSTS cross-domain inversion (train-only rank/orientation stabilization)
2. Add a clean `.gitignore` for caches/temp backups while keeping intentional generated artifacts tracked
3. Add a small `Makefile`/`justfile` for reproducible experiment commands
4. Add unit tests for ZDT feature builders and polarity diagnostics

## Quick Command Reference

```powershell
# Install
python -m pip install -e .

# Generate synthetic raw telemetry
python -m experiments.make_synth_data --seed 42

# Build CSTS substrates
python -m experiments.run_build_substrate --env envA
python -m experiments.run_build_substrate --env envB

# LM transfer summary table
python -m experiments.run_all_transfer --seed 42

# Schema perturbation robustness table
python -m experiments.run_robustness_eval --seed 42

# ZDT transfer summary table
python -m experiments.run_zdt_transfer --seed 42
```

## Local UNSW-NB15 Workflow

This repo now supports a local-data-first UNSW-NB15 path.

Key rules:
- real datasets stay outside git
- the repo references the local raw folder through config
- normalized, CSTS, derived, and artifact outputs are written under ignored local data directories

Run order:

```powershell
cd C:\Users\fearl\OneDrive\Documents\ar\csts\csts-experiments
python -m pipelines.ingest.validate_local_dataset --config configs/datasets/unsw_nb15.yaml
python -m pipelines.ingest.normalize_unsw_nb15 --config configs/datasets/unsw_nb15.yaml
python -m pipelines.csts.build_unsw_nb15_csts --config configs/datasets/unsw_nb15.yaml --mapping schemas/mappings/unsw_nb15.mapping.yaml
python -m pipelines.features.build_windows --config configs/datasets/unsw_nb15.yaml --windows configs/windows/paper1_windows.yaml
python -m pipelines.features.compute_macrostates --config configs/datasets/unsw_nb15.yaml --macrostate configs/macrostates/paper1_macrostate.yaml
python -m pipelines.features.build_transition_pairs --config configs/datasets/unsw_nb15.yaml --windows configs/windows/paper1_windows.yaml
```

See also:
- `docs/runbooks/local_unsw_nb15_runbook.md`
