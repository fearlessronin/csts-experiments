# CSTS Experiments

CSTS Experiments is a reproducible research harness for testing whether a canonical cyber-semantic substrate transfers more reliably across heterogeneous telemetry environments than source-specific, event-centric representations.

It includes deterministic synthetic telemetry, CSTS graph construction, lateral-movement (LM) and zero-day telemetry (ZDT) transfer experiments, isolated schema perturbations, a domain-neutral semantic core, governed email semantics, safe RFC/MIME parsing, source-scoped email adapters, and reproducible profile/mapping reports.

> CSTS standardizes canonical cyber semantics; it does not standardize downstream analytical models.

Forecasting, macrostates, regimes, random walks, transition kernels, first-passage analysis, and intervention models belong to downstream consumers.

## Contents

- [Architecture](#architecture)
- [Quick start](#quick-start)
- [Synthetic experiments](#synthetic-experiments)
- [Email ingestion](#email-ingestion)
- [Temporal learning objects](#temporal-learning-objects)
- [Canonical semantics](#canonical-semantics)
- [Repository layout](#repository-layout)
- [Outputs](#outputs)
- [Validation](#validation)
- [Known limitations](#known-limitations)
- [Command reference](#command-reference)

## Architecture

```text
heterogeneous source telemetry
    -> source-specific parser or adapter
    -> canonical CSTS objects
    -> model-specific views
    -> downstream analysis
```

CSTS owns stable entities and directed relationships, observations, event/ingestion/valid time, provenance, raw-artifact lineage, explicit observability, temporal history, lifecycle, and externally linked annotations. Domain extensions add governed vocabulary without expanding the global core for every data source.

The legacy LM/ZDT pipelines retain their original compact parquet schemas. Rich canonical objects use additive tables, preserving existing imports and outputs.

## Quick Start

Python 3.11 or newer is recommended. Install and test:

```powershell
python -m pip install -e .
python -m pytest -q
```

Reproduce all synthetic experiments:

```powershell
python -m experiments.make_synth_data --seed 42
python -m experiments.run_build_substrate --env envA
python -m experiments.run_build_substrate --env envB
python -m experiments.run_all_transfer --seed 42
python -m experiments.run_zdt_transfer --seed 42
python -m experiments.run_robustness_eval --seed 42
python -m experiments.run_required_tables
```

## Synthetic Experiments

The deterministic generator creates authentication, flow, and process/file telemetry for two environments:

- `envA`: the reference/training schema and distribution;
- `envB`: alternate fields, representational gaps, and different missingness.

| Method | Representation |
|---|---|
| Baseline | Features built directly from source CSV fields |
| CSTS | Features built from canonical entities and relationships |

Experiment families:

1. **LM transfer** evaluates a lateral-movement proxy in-domain and across environments.
2. **Schema robustness** applies deterministic P0-P3 perturbations to isolated EnvB copies.
3. **ZDT transfer** evaluates a flow-centric task and reports score-polarity diagnostics.

The robustness runner never replaces `data/raw/envB`. Each level runs in a disposable workspace with isolated inputs, substrates, and metrics. `results/metrics/robustness_status.json` classifies each stage as `success`, `expected_failure`, or `unexpected_failure`.

## Email Ingestion

### Frozen real-data snapshot

One public corpus has been acquired and validated locally:

| Dataset | Snapshot | Raw size | Messages | Git status |
|---|---|---:|---:|---|
| EPVME | `git-f559178d-20260903` | 171,870,261 bytes | 49,136 | Raw data and full CSTS output ignored |

The snapshot is pinned to upstream commit `f559178dafb015df4e6b35627c495237e6e2c560` and its original GPL-3.0 ZIP artifacts. The committed `results/manifests/` records contain the source URI, retrieval time, license information, filenames, and SHA-256 checksums. Full real datasets are **not stored in Git**.

The real EPVME CSTS materialization contains 404,891 entities, 396,396 relations, 45 authentication observations, 49,136 annotations, 49,136 provenance rows, and 49,136 artifact references. Real-schema validation found malformed address groups, invalid IDNA domain characters, malformed URL ports, and historically implausible source dates. These are retained as warnings/raw evidence instead of crashing ingestion or being silently repaired.

### Support matrix

| Dataset family | Adapter | Acquisition | Mailbox policy |
|---|---:|---|---|
| Sting9 | Available | Authorized local/public export | Source-scoped |
| Phishing Pot | Available | Authorized local/public EML | Redacted |
| Enron | Available | Authorized local/public EML | Retained |
| EPVME | Available | Authorized local/public EML | Source-scoped |
| MeAJOR | Available | Authorized local/public CSV | Source-scoped |
| 2025 merged phishing benchmark | Available | Authorized local/public CSV | Source-scoped |
| 2026 LLM phishing corpus | Available | Authorized local/public CSV | Source-scoped |
| Cambridge phishing/spam/Abusix | Contract only | Restricted authorization required | Redacted |

“Adapter available” means a compatible local EML file, EML directory, or CSV export can be ingested. It does not mean the corpus is bundled or downloaded.

### 1. Review capability manifests

`configs/email_datasets/` records whether source concepts are observed, derived, redacted, unavailable, missing, or not applicable.

```powershell
python -m experiments.generate_email_manifests
```

### 2. Freeze an authorized snapshot

```powershell
python -m experiments.acquire_email_dataset `
  --dataset enron `
  --snapshot 2026-09-03 `
  --source C:\path\to\authorized\enron `
  --source-uri https://example.org/source `
  --release release-name `
  --license-name "Dataset license" `
  --license-uri https://example.org/license
```

Acquisition preserves filenames, computes SHA-256 checksums, records retrieval/source/license/adapter versions, and refuses to overwrite snapshots. Restricted Cambridge data is never presented as acquired. Large raw corpora are ignored by Git.

### 3. Materialize CSTS

```powershell
python -m experiments.ingest_email_dataset --dataset enron --snapshot 2026-09-03
```

For local staging:

```powershell
python -m experiments.ingest_email_dataset `
  --dataset phishing_pot `
  --snapshot local-test `
  --input C:\path\to\eml-directory
```

Outputs remain physically source-scoped:

```text
data/csts/email/<dataset>/<snapshot>/
    entities.parquet
    edges.parquet
    observations.parquet
    attribute_history.parquet
    annotations.parquet
    provenance.parquet
    artifacts.parquet
```

There is deliberately no canonical “giant email dataset.” Federation is a derived view over shared semantics and retained lineage.

### 4. Profile materializations

```powershell
python -m experiments.profile_email_datasets
```

Profiles report message/time coverage, identities, domains, URLs, attachments, authentication coverage, annotations, observability, and parsing issues where supported. Absent corpora are listed as unavailable, never assigned invented counts.

Validate a frozen source schema explicitly:

```powershell
python -m experiments.validate_email_schemas `
  --dataset epvme `
  --snapshot git-f559178d-20260903
```

## Temporal Learning Objects

The generic temporal layer operates only on canonical CSTS event and valid time. It provides tumbling/sliding windows, sessionization, entity and interaction histories, bounded temporal joins, and adjacent-window traces.

The four paper learning objects are derived views, not ontology entities:

```text
Sources
   |
   v
CSTS canonical substrate
   |
   +--> EntityState
   +--> InteractionState
   +--> SubgraphState
   +--> MotifState
           |
           +--> tabular
           +--> graph
           +--> sequence
           +--> temporal trace
           +--> downstream Cyber Dynamics
```

Each object retains its focal object, entity/relation membership, bounded temporal support, derived summaries, provenance references, observability summary, and versioned construction policy. Labels are rejected from learning-object summaries.

Email wrappers provide message, sender, mailbox, domain, authentication, interaction, subgraph, and motif state policies without creating a parallel state model. Supported motif templates cover sender fan-out, repeated sender-recipient interaction, domain-to-many-mailboxes, repeated URL/domain use, authentication instability, and repeated message/domain interaction.

All four model exports reuse the same canonical objects and never reparse raw messages or repeat identity resolution.

Run the conditional email suite with:

```powershell
python -m experiments.run_email_baselines --all --seed 42
```

Unsupported experiments are explicit. EPVME is controlled malicious/synthetic data with no benign class, so snapshot classification is not forced. MeAJOR-to-merged transfer, Enron temporal analysis, and LLM-origin stratification remain skipped until their required immutable snapshots are available.

## Canonical Semantics

### Core vocabulary

Core entities: `Host`, `User`, `Process`, `File`, `NetworkFlow`, `CloudResource`, `Credential`, and `ExternalEntity`.

Core relationships: `AUTHENTICATES_TO`, `EXECUTES`, `CONNECTS_TO`, `READS`, `WRITES`, `MODIFIES`, `SPAWNS`, `OWNS`, and `ASSOCIATED_WITH`.

### Email vocabulary

Email entities include `EmailMessage`, `Mailbox`, `Domain`, `URL`, `DKIMSelector`, `IPAddress`, and `ASN`. Relationships include `SENT_BY`, `SENT_TO`, `HAS_MAILBOX`, `USES_DOMAIN`, `CONTAINS_URL`, `HAS_ATTACHMENT`, `SIGNED_BY`, `REPLY_TO`, `RESOLVES_TO`, `USES_IP`, and `ANNOUNCED_BY`.

`COMMUNICATES_WITH` is derived aggregation, not a message event.

`IPAddress` is not `Host`. Time-bounded `USES_IP` and `ANNOUNCED_BY` facts support NAT, dynamic assignment, shared addresses, cloud reassignment, and changing ASN announcements without inventing host identity.

### Authentication and missingness

SPF, DKIM, DMARC, and ARC are observations, not entities. Unobserved authentication never becomes failure. Enron authentication is explicitly `UNAVAILABLE`; the adapter does not synthesize modern results.

Evidence provenance describes how a fact was obtained: `OBSERVED`, `DERIVED`, `RECONSTRUCTED`, or `SYNTHETIC`.

Observability independently describes visibility: `OBSERVED`, `MISSING`, `REDACTED`, `UNAVAILABLE`, or `NOT_APPLICABLE`.

### Time, identity, and privacy

- `event_time` records occurrence time.
- `ingestion_time` records arrival into CSTS.
- `valid_from` and `valid_to` bound historical validity.
- Legacy `ts`, `t_start`, and `t_end` remain supported.
- Trustworthy Message-IDs are normalized and dataset-scoped.
- Missing/malformed Message-IDs use deterministic evidence fingerprints.
- Reused IDs with different evidence are not aggressively merged.
- Mailboxes support `RETAIN`, `HASH`, `REDACT`, and `SOURCE_SCOPED`.
- Display names alone never establish human identity.
- Labels and LLM origin remain annotations, outside canonical state.

### Safe parsing

The RFC/MIME parser preserves addresses, routing/authentication headers, DKIM/ARC evidence, MIME text, URL extraction, attachment metadata and hashes, raw header evidence, and warnings. It never executes attachments, scripts, or active HTML.

## Repository Layout

```text
configs/email_datasets/       capability manifests
data/raw/                     immutable snapshots and synthetic inputs
data/csts/                    canonical parquet materializations
data/perturb/                 deterministic schema perturbations
experiments/                  runnable CLIs
results/email_mappings/       source-to-CSTS mapping reports
results/email_profiles/       per-dataset profiles
results/metrics/              metrics and run manifests
results/tables/               LaTeX-ready CSV tables
src/baselines/                event-centric feature builders
src/csts/adapters/            legacy telemetry adapters
src/csts/core/                domain-neutral semantics
src/csts/domains/email/       email parser, policies, and adapters
src/csts/learning/            label-free CSTS learning objects and model views
src/csts/temporal/            generic event/valid-time operators
tests/                        unit and compatibility tests
```

## Outputs

| Output | Purpose |
|---|---|
| `table_transfer.csv` | LM baseline/CSTS transfer metrics |
| `table_robustness.csv` | P0-P3 perturbation results |
| `table_zdt_transfer.csv` | ZDT transfer comparison |
| `table_email_dataset_profiles.csv` | Email snapshot availability and profiles |
| `table_email_mapping_coverage.csv` | Source-to-CSTS engineering coverage |
| `table_email_snapshot_baseline.csv` | Conditional snapshot-classification results/status |
| `table_email_transfer.csv` | Explicit cross-dataset train/test results/status |
| `table_email_schema_robustness.csv` | Email source representation perturbation coverage |
| `table_email_substrate_reuse.csv` | Tabular/graph/sequence/trace reuse accounting |
| `table_email_authentication.csv` | Canonical authentication coverage |
| `table_enron_temporal.csv` | Enron relational/temporal analysis status |
| `table_email_llm_shift.csv` | LLM-origin evaluation status |
| `table_perturb.csv` | Workspace alias for robustness results |
| `table_integration.csv` | Workspace alias for ZDT integration results |

Mapping coverage is an engineering artifact, not a measure of dataset quality, scientific validity, or model performance.

## Validation

Most experiment commands accept `--seed`; the default is `42`. IDs use deterministic normalization and SHA-256 derivation. Parquet tables enforce stable column ordering.

The test suite covers legacy compatibility, IDs, temporal validity, provenance, observability, authentication, annotations, serialization, EML parsing, attachment hashing, privacy, all public/manual adapter families, Cambridge refusal, Message-ID collisions, and robustness isolation.

Full regression gate:

```powershell
python -m pytest -q
python -m experiments.make_synth_data --seed 42
python -m experiments.run_build_substrate --env envA
python -m experiments.run_build_substrate --env envB
python -m experiments.run_all_transfer --seed 42
python -m experiments.run_zdt_transfer --seed 42
python -m experiments.run_robustness_eval --seed 42
```

## Known Limitations

- Real email corpora are not redistributed. Profiles remain unavailable until authorized snapshots are materialized.
- Exact structured releases may require small, versioned field-alias additions after their frozen schemas are inspected.
- Enron alias resolution is deliberately conservative.
- Cross-corpus duplicate detection uses checksums, Message-ID behavior, and source evidence; semantic similarity is not canonical identity resolution.
- ZDT cross-environment polarity can be unstable. Diagnostics report class score means, direct/flipped AUROC, and inversion flags.
- This is a research harness, not a production email-processing service.

## Command Reference

```powershell
# Installation and tests
python -m pip install -e .
python -m pytest -q

# Synthetic telemetry and CSTS substrate
python -m experiments.make_synth_data --seed 42
python -m experiments.run_build_substrate --env envA
python -m experiments.run_build_substrate --env envB

# Transfer and robustness experiments
python -m experiments.run_all_transfer --seed 42
python -m experiments.run_zdt_transfer --seed 42
python -m experiments.run_robustness_eval --seed 42
python -m experiments.run_required_tables

# Email ingestion
python -m experiments.generate_email_manifests
python -m experiments.acquire_email_dataset --help
python -m experiments.ingest_email_dataset --help
python -m experiments.profile_email_datasets
python -m experiments.validate_email_schemas --dataset epvme --snapshot git-f559178d-20260903
python -m experiments.run_email_baselines --all --seed 42
```
