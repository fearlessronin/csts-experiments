# CSTS Experiments

CSTS Experiments is a reproducible research harness for evaluating a Canonical Security Telemetry Substrate across heterogeneous cyber data. It contains deterministic LM/ZDT benchmarks, a domain-neutral semantic core, an Email-CSTS extension, temporal learning objects, real-corpus ingestion, and paper-ready evidence.

> CSTS standardizes canonical cyber semantics; it does not standardize downstream analytical models.

> Representation transformation is necessary; repeated source-semantic remapping should not be.

## At a glance

The Cyber Dynamics II readiness branch validates half-open UTC windows, explicit timestamp
quality, bounded history, and causal as-of joins. Canonical email states use message-centered
relationships. Protocol-specific authentication summaries preserve reported results, missingness,
and receiver context. Distinct email motifs and scoped traces preserve provenance and
observation coverage through lossless exports.

The final validation ran 73 tests. Verified local snapshots are EPVME and MeAJOR. EPVME
supports a controlled evidence study and singleton trace exports. MeAJOR supports static
classification. Neither verifies longitudinal recording continuity. See the
[Cyber Dynamics II handoff](results/cyberdynamics_handoff/email_csts_handoff.md) for measured
coverage, reproducible validation, and remaining acquisition needs.

| Area | Current status |
|---|---|
| Core CSTS substrate | Implemented and regression-tested |
| LM and ZDT experiments | Reproducible with deterministic synthetic data |
| Email-CSTS | RFC/MIME, CSV, identity, authentication, time quality, and lineage implemented |
| Real snapshots | EPVME and MeAJOR materialized locally; payloads excluded from Git |
| Real two-class baseline | Complete on 18,650 MeAJOR messages |
| Learning objects | Entity, interaction, subgraph, and motif states validated |
| Paper package | Tables, SVG figures, manifest, refresh notes, and handoff generated |
| Test status | 73 tests passing on the readiness branch |

## Navigation

- **Concepts:** [What CSTS is](#1-what-csts-is), [problem](#2-the-problem-csts-solves), [architecture](#3-core-architectural-principle), and [event normalization comparison](#4-csts-vs-event-normalization)
- **Semantics:** [substrate](#5-canonical-substrate), [entities](#6-entities), [relations](#7-relations), [observations](#8-observations), [time](#9-time), and [provenance](#10-provenance-and-observability)
- **Email and modeling:** [Email-CSTS](#12-email-csts), [learning objects](#13-learning-objects), and [model views](#14-model-views)
- **Data and experiments:** [datasets](#15-supported-datasets), [snapshot policy](#16-dataset-storage-and-snapshot-policy), [email experiments](#18-email-experiments), and [results](#19-results-summary)
- **Using the repository:** [reproduction](#20-reproduction-instructions), [repository structure](#21-repository-structure), [Cyber Dynamics boundary](#22-relationship-to-cyber-dynamics), and [limitations](#23-limitations)

## 1. What CSTS is

CSTS is the stable semantic layer between raw telemetry and analytical models:

```text
raw sources -> source adapters -> CSTS canonical substrate -> learning/state objects -> model views
```

It owns identity, typed relations, observations, time, provenance, observability, and external annotation links. It does not prescribe a classifier, graph network, sequence model, or dynamical system.

## 2. The problem CSTS solves

Cyber pipelines commonly repeat parsing, identity resolution, graph construction, and feature semantics for every source/model pair. This couples models to source schemas and makes transfer claims difficult to audit. CSTS performs source interpretation once, preserves the evidence, and lets downstream consumers project fit-for-purpose views.

## 3. Core architectural principle

Canonical semantics are stable; downstream representations are disposable. Raw evidence stays source-scoped, canonical objects retain lineage, labels stay external, and unavailable evidence is never converted into a negative fact.

## 4. CSTS vs event normalization

Event normalization aligns field names. CSTS additionally represents persistent entities, directed typed relations, observations, lifecycle and valid time, evidence provenance, explicit missingness, and reproducible identity policy. The included source/event baselines provide the comparison rather than being treated as straw men.

## 5. Canonical substrate

Materializations use seven parquet tables: `entities`, `edges`, `observations`, `attribute_history`, `annotations`, `provenance`, and `artifacts`. Stable IDs and fixed column order make snapshots reproducible.

## 6. Entities

The neutral core includes `Host`, `User`, `Process`, `File`, `NetworkFlow`, `CloudResource`, `Credential`, and `ExternalEntity`. Domain extensions add vocabulary without redefining the core.

## 7. Relations

Core relations include `AUTHENTICATES_TO`, `EXECUTES`, `CONNECTS_TO`, `READS`, `WRITES`, `MODIFIES`, `SPAWNS`, `OWNS`, and `ASSOCIATED_WITH`. Relations are directed, typed, time-aware, and provenance-linked.

## 8. Observations

Measurements and assessments are observations, not entities. Email authentication and timestamp quality are examples. Observations retain evidence, confidence, provenance, and observability.

## 9. Time

CSTS separates event, ingestion, and validity time. The temporal package supplies windows, sessions, histories, bounded joins, and traces. Source timestamps are preserved exactly; derived quality is one of `PLAUSIBLE`, `IMPLAUSIBLE`, `MALFORMED`, `MISSING`, or `AMBIGUOUS` with reason codes.

## 10. Provenance and observability

Evidence classes are `OBSERVED`, `DERIVED`, `RECONSTRUCTED`, and `SYNTHETIC`. Observability independently records `OBSERVED`, `MISSING`, `REDACTED`, `UNAVAILABLE`, or `NOT_APPLICABLE`. Missing authentication is therefore not authentication failure.

## 11. Domain extensions

Extensions live under `src/csts/domains/`. They add governed vocabulary, policies, and adapters while reusing the same core tables and learning-object machinery.

## 12. Email-CSTS

Email entities include messages, mailboxes, domains, URLs, files, IP addresses, ASNs, and DKIM selectors. Relations include sending, receiving, domain use, URL containment, attachments, signatures, resolution, and IP/ASN use. SPF, DKIM, DMARC, and ARC remain observations. The safe RFC/MIME parser never executes HTML, scripts, or attachments.

Mailbox policies support retention, hashing, redaction, and source scoping. Message-ID collision handling falls back to source evidence. Labels and model origin remain annotations and never enter canonical state.

## 13. Learning objects

`EntityState`, `InteractionState`, `SubgraphState`, and `MotifState` are label-free derived objects. Each retains canonical membership, temporal support, provenance, observability, and a versioned construction policy.

## 14. Model views

The same learning objects export to tabular, graph, sequence, and temporal-trace views. View construction does not reread raw messages, repeat identity resolution, or introduce source-specific transformations.

## 15. Supported datasets

| Dataset | Snapshot/status | Role |
|---|---|---|
| EPVME | `git-f559178d-20260903` | Controlled adversarial/malicious email |
| MeAJOR | `hf-34085a0-20260903` | Real benign/phishing snapshot benchmark |
| Enron | Manual acquisition documented | Persistent relational/time corpus |
| Phishing Pot, Sting9 | Adapter ready; unavailable locally | Cross-format/authentication candidates |
| 2025 merged, 2026 LLM | Adapter ready; unavailable locally | Transfer/shift candidates |
| Cambridge corpora | Restricted contract only | No acquisition claim |

EPVME is pinned to upstream commit `f559178dafb015df4e6b35627c495237e6e2c560`. MeAJOR is pinned to Hugging Face revision `34085a032c123ca237f314a01a67909cdea35e34`. Unavailable experiments produce explicit status rows, never invented metrics.

## 16. Dataset storage and snapshot policy

Raw real corpora live at `data/raw/<dataset>/<snapshot>/`; complete CSTS outputs live at `data/csts/email/<dataset>/<snapshot>/`. Both are Git-ignored. Acquisition records source/release/license metadata and SHA-256 checksums and refuses overwrite. Only small manifests, aggregate results, and license-safe fixtures belong in Git.

```powershell
python -m experiments.acquire_email_dataset --help
python -m experiments.ingest_email_dataset --dataset major --snapshot hf-34085a0-20260903
python -m experiments.profile_email_datasets
```

## 17. Existing LM and ZDT experiments

The synthetic suite retains lateral-movement transfer, P0-P3 schema robustness, and zero-day telemetry transfer experiments. EnvA is the reference environment; EnvB changes schema, distributions, and missingness. Baseline and CSTS paths use deterministic seed 42.

## 18. Email experiments

The email suite covers actual-schema validation, timestamp quality, authentication recovery, two-class snapshot classification, schema robustness, substrate reuse, learning-object consistency, and pipeline accounting. Transfer, Enron temporal state, cross-format EML reuse, and LLM-origin shift run only when their required snapshots exist.

```powershell
python -m experiments.run_email_baselines --all --seed 42
python -m experiments.run_email_consolidation
python -m experiments.generate_email_figures
```

## 19. Results summary

MeAJOR contains 18,650 labeled messages (7,328 phishing; 11,322 safe). On a shared stratified 80/20 split, the random-forest source representation reaches AUROC 0.8287 and the CSTS-derived representation 0.8291. Logistic regression reaches approximately 0.7295 for both. Bootstrap intervals are in the result table; these results demonstrate functional reuse, not state of the art.

EPVME materializes 49,136 messages, 404,891 entities, and 396,396 relations. Timestamp quality marks 32.40% plausible under the documented 1970-2030 policy. Conservative alternate-header parsing increases observed SPF/DKIM/DMARC/ARC results from 19/14/12/0 to 46/18/16/4 while inferring zero ambiguous results.

Schema robustness retains the Blob-3 result: CSTS/source semantic coverage is P0 1.0/1.0, P1 1.0/0.667, P2 1.0/1.0, and P3 1.0/1.0 on the tested EML fixture.

## 20. Reproduction instructions

Python 3.10+ is supported. Real-data commands require locally acquired ignored snapshots.

```powershell
python -m pip install -e .
python -m pytest -q
python -m experiments.make_synth_data --seed 42
python -m experiments.run_build_substrate --env envA
python -m experiments.run_build_substrate --env envB
python -m experiments.run_all_transfer --seed 42
python -m experiments.run_zdt_transfer --seed 42
python -m experiments.run_robustness_eval --seed 42
python -m experiments.run_required_tables
python -m experiments.profile_email_datasets
python -m experiments.run_email_baselines --all --seed 42
python -m experiments.run_email_consolidation
python -m experiments.generate_email_figures
```

## 21. Repository structure

```text
configs/email_datasets/          capability manifests
experiments/                     reproducible command-line experiments
src/csts/core/                   neutral objects, time, lineage, quality
src/csts/domains/email/          RFC/MIME and dataset adapters
src/csts/learning/               learning objects and view projections
src/csts/temporal/               temporal operators
data/fixtures/                   tiny tracked test data
results/tables/                  CSV tables for LaTeX
results/figures/                 reproducible SVG figures
results/email_schema_validation/ actual-schema reports
results/paper_refresh/           manuscript-refresh evidence index
tests/                           unit and regression tests
```

## 22. Relationship to Cyber Dynamics

```text
CSTS objects -> Phi -> X_t -> downstream Cyber Dynamics analysis
```

CSTS represents data and system semantics. A downstream coarse-graining map `Phi` may derive macrostates `X_t`; Cyber Dynamics then analyzes their evolution. This repository deliberately implements no macrostate equations, regimes, random walks, transition matrices, first-passage analysis, SDEs, forecasting, or control.

## 23. Limitations

- Enron was not copied into this workspace: the official distribution is large, contains historical personal communications, and requires an explicit local acquisition decision. No temporal findings are fabricated.
- Only one available real corpus has two classes, so cross-dataset transfer is unsupported.
- MeAJOR exposes normalized text and labels but no reliable sender, recipient, or event time.
- EPVME is controlled/synthetic malicious email, not a natural prevalence sample.
- Mapping coverage is descriptive engineering coverage, not scientific validity or dataset quality.
- Derived text statistics are deliberately simple and should not be read as a competitive phishing detector.

## 24. Citation and references

When using results, cite the upstream datasets and preserve their license terms:

- [EPVME repository](https://github.com/sunknighteric/EPVME-Dataset)
- [MeAJOR Corpus paper](https://arxiv.org/abs/2507.17978)
- [Pinned MeAJOR distribution](https://huggingface.co/datasets/zefang-liu/phishing-email-dataset)
- [CMU Enron Email Dataset](https://www.cs.cmu.edu/~enron/)

Repository-specific paper-refresh facts and artifact paths are indexed in `results/paper_refresh/`.
