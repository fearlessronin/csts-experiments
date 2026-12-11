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
| Domain-neutral substrate, identity policies and typed relationships | Implemented and validated on synthetic telemetry and email fixtures |
| Observations, attribute history and lifecycle | Implemented. Population depends on the adapter |
| Provenance, observability and timestamp quality | Implemented and validated |
| Temporal windows, histories and causal joins | Implemented and validated |
| Email behavioral states and motif computations | Implemented and fixture-validated. Longitudinal validation is blocked by data |
| Trace construction, persistence and lossless exports | Implemented and validated with fixtures and EPVME singleton traces |
| Dataset acquisition and integrity checks | Partially validated. Two frozen snapshots verified |
| Cambridge corpora | Blocked by access |
| Cyber Dynamics II mathematical analysis | Downstream research |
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
- **Readiness:** [authentication](#authentication-evidence), [motifs](#email-motifs), and [final validation](#readiness-campaign-results)

## 1. What CSTS is

CSTS is the stable semantic layer between raw telemetry and analytical models:

```text
Raw telemetry → source adapters → canonical CSTS substrate
    → temporal and relational learning objects → reusable views → downstream models
External evaluation annotations ────────────────────────────────→ evaluation joins
```

It owns identity, typed relations, observations, time, provenance, observability, and external annotation links. It does not prescribe a classifier, graph network, sequence model, or dynamical system.

For AI-native security analytics, the same canonical evidence can feed feature tables, graphs,
and sequences. Model-specific representation changes happen after ingestion, with lineage back
to the adapter and source artifact.

## 2. The problem CSTS solves

Cyber pipelines commonly repeat parsing, identity resolution, graph construction, and feature semantics for every source/model pair. This couples models to source schemas and makes transfer claims difficult to audit. CSTS performs source interpretation once, preserves the evidence, and lets downstream consumers project fit-for-purpose views.

## 3. Core architectural principle

Canonical semantics are stable; downstream representations are disposable. Raw evidence stays source-scoped, canonical objects retain lineage, labels stay external, and unavailable evidence is never converted into a negative fact.

## 4. CSTS vs event normalization

Event normalization aligns field names. CSTS additionally represents persistent entities, directed typed relations, observations, lifecycle and valid time, evidence provenance, explicit missingness, and reproducible identity policy. The included source/event baselines provide the comparison rather than being treated as straw men.

## 5. Canonical substrate

Materializations use seven parquet tables: `entities`, `edges`, `observations`, `attribute_history`, `annotations`, `provenance`, and `artifacts`. Stable IDs and fixed column order make snapshots reproducible.

`entities` and `edges` hold identities and typed links. `observations` holds measurements
and assessments, and `attribute_history` records separately valid historical attributes.
`provenance` resolves source lineage and `artifacts` identifies raw inputs. `annotations`
holds external evaluation labels. Learning objects are derived projections over canonical
evidence. Attack labels and model origin enter only through separate evaluation joins.

## 6. Entities

The neutral core includes `Host`, `User`, `Process`, `File`, `NetworkFlow`, `CloudResource`, `Credential`, and `ExternalEntity`. Domain extensions add vocabulary without redefining the core.

## 7. Relations

Core relations include `AUTHENTICATES_TO`, `EXECUTES`, `CONNECTS_TO`, `READS`, `WRITES`, `MODIFIES`, `SPAWNS`, `OWNS`, and `ASSOCIATED_WITH`. Relations are directed, typed, time-aware, and provenance-linked.

## 8. Observations

Measurements and assessments are observations, not entities. Email authentication and timestamp quality are examples. Observations retain evidence, confidence, provenance, and observability.

## 9. Time

CSTS separates event, ingestion, and validity time. The temporal package supplies windows, sessions, histories, bounded joins, and traces. Source timestamps are preserved exactly; derived quality is one of `PLAUSIBLE`, `IMPLAUSIBLE`, `MALFORMED`, `MISSING`, or `AMBIGUOUS` with reason codes.

Comparisons normalize to UTC and use half-open bounds `[start, end)`. Eligibility depends on
timestamp quality. Strict mode accepts plausible instants, permissive mode uses explicitly
allowed qualities, and audit mode reports record-level decisions. Ingestion time never fills
missing event time. Explicit historical supports end at the current window start. Backward
as-of joins select earlier or equal observations within a tolerance. Partial windows clip to
the recording bound. Empty windows establish zero activity only with affirmative coverage.
See the [temporal policy](docs/cyberdynamics_ii_readiness/temporal_policy.md).

## 10. Provenance and observability

Evidence classes are `OBSERVED`, `DERIVED`, `RECONSTRUCTED`, and `SYNTHETIC`. Observability independently records `OBSERVED`, `MISSING`, `REDACTED`, `UNAVAILABLE`, or `NOT_APPLICABLE`. Missing authentication is therefore not authentication failure.

## 11. Domain extensions

Extensions live under `src/csts/domains/`. They add governed vocabulary, policies, and adapters while reusing the same core tables and learning-object machinery.

## 12. Email-CSTS

Email vocabulary includes messages, mailboxes, domains, URLs, files, IP addresses, ASNs, and
DKIM selectors. Parsed evidence supplies addressed sender and recipient associations, domain
use, URL containment, attachments, signature links, and timestamp-quality observations.
Resolution and IP/ASN analysis require explicit canonical evidence. A recipient edge captures
addressing evidence and does not establish delivery. RFC/MIME parsing does not execute email content.

Mailbox policies support retention, hashing, redaction, and source scoping. Message-ID collision handling falls back to source evidence. Labels and model origin remain annotations and never enter canonical state.

### Authentication evidence

SPF, DKIM, DMARC, and ARC retain separate outcome distributions, evaluated identities, reported
receiver context, provenance, and alignment where supplied. Missing authentication evidence is
not authentication failure. A DKIM signature records signature presence only. Reported outcomes
require an explicit receiver-trust policy to count as trusted. Joint summaries require compatible
message and authentication context, preserve partial masks, and surface conflicting reports.
See the [authentication contracts](docs/cyberdynamics_ii_readiness/authentication_state_contracts.md).

## 13. Learning objects

`EntityState`, `InteractionState`, `SubgraphState`, and `MotifState` are label-free derived objects. Each retains canonical membership, temporal support, provenance, observability, and a versioned construction policy.

Message, sender, recipient, mailbox, domain, directed interaction, authentication, and
subgraph views operate over scoped canonical evidence. Sender fanout and interactions join
through message IDs and deduplicate repeated associations. Historical novelty and persistence
describe the explicitly supplied past. See the [state contracts](docs/cyberdynamics_ii_readiness/email_state_contracts.md).

### Email motifs

| Motif | Computation |
|---|---|
| `sender_fan_out` | Distinct recipients and concentration across the sender's messages |
| `repeated_sender_recipient` | Directed message joins and occupancy across explicitly covered windows |
| `domain_many_mailboxes` | Observed domain–mailbox associations and concentration |
| `repeated_url_domain` | Message occurrences through canonical URL–domain links |
| `authentication_instability` | Comparable consecutive outcomes, with separate evidence-availability changes |
| `repeated_message_domain` | Message counts by sender, recipient, URL, or evaluated authentication domain role |

Each motif retains supporting canonical evidence and time scope. Recurrence and persistence
require adequate observation coverage and historical support. Singleton EPVME objects validate
construction and lineage only. See the [motif contracts](docs/cyberdynamics_ii_readiness/email_motif_contracts.md).

## 14. Model views

The same learning objects export to tabular, graph, sequence, and temporal-trace views. View construction does not reread raw messages, repeat identity resolution, or introduce source-specific transformations.

Trace groups separate dataset, snapshot, focal identity, object type, construction policy,
window specification, and recording segment. Adjacency preserves elapsed time, stride, gaps,
overlap and quality. Contiguous pairs are selected explicitly. Adjacency records describe
temporal order and contain no fitted probabilities. Structured JSON retains nested summaries,
canonical membership and provenance. Load persisted states through
`csts.storage.read_learning_objects` and resolve canonical links through the scoped tables.
See the [trace and export contracts](docs/cyberdynamics_ii_readiness/temporal_trace_contracts.md).

## 15. Supported datasets

| Dataset | Release and availability | Time, identity and authentication capability |
|---|---|---|
| [EPVME](https://github.com/sunknighteric/EPVME-Dataset) | `git-f559178d-20260903`, frozen raw and canonical verified | Partial time, record-scoped identities, sparse reports. Controlled synthetic scenario evidence |
| [MeAJOR](https://huggingface.co/datasets/zefang-liu/phishing-email-dataset) | `hf-34085a0-20260903`, frozen raw and canonical verified | Static labels and text. No eligible event time, persistent sender/recipient identity, or authentication evidence |
| [Enron](https://www.cs.cmu.edu/~enron/) | CMU May 2015, complete archive frozen locally | 517,401 canonical messages, 517,397 time-eligible events, and repeated sender, recipient, directed-pair, and domain histories. Recording continuity remains unverified |
| [Sting9](https://sting9.org/research/api-docs) | Export pending under noncommercial terms | Campaign candidate. Time, identity and authentication fields unverified |
| [Phishing Pot](https://github.com/rf-peixoto/phishing_pot) | Pinned revision `78be141545ed9e56eefb857808ac78e83eb81b81`, frozen and validated under CC BY-NC 4.0 | 12,857 canonical messages, 12,706 time-eligible. Sender hashes and domains support repeated histories. Recipients are redacted |
| [2025 merged phishing](https://zenodo.org/records/17314806) | Zenodo v2, frozen and ingested locally on the acquisition branch | 213,189 static message records. No structured event time, identities or authentication in the published CSV |
| [2026 LLM phishing](https://zenodo.org/records/20250116) | Zenodo v1, frozen and ingested locally on the acquisition branch | 9,986 message records. Origin retained as evaluation metadata. No temporal or identity coverage |
| [Cambridge phishing](https://www.cambridgecybercrime.uk/datasets.html) | Restricted, no authorized snapshot | Collection chronology candidate, actual fields unverified |
| [Cambridge spam](https://www.cambridgecybercrime.uk/datasets.html) | Restricted, no authorized snapshot | Actual time, identity and authentication fields unverified |
| [Cambridge Abusix](https://www.cambridgecybercrime.uk/datasets.html) | Restricted, no authorized snapshot | Actual time, identity and authentication fields unverified |
| [Avocado](https://catalog.ldc.upenn.edu/LDC2015T03) | LDC2015T03, candidate under agreements | Organizational email candidate, coverage and episode labels unverified |

See [dataset readiness](docs/cyberdynamics_ii_readiness/dataset_readiness.md) for terms, acquisition steps, and evidence masks.

EPVME is pinned to upstream commit `f559178dafb015df4e6b35627c495237e6e2c560`. MeAJOR is pinned to Hugging Face revision `34085a032c123ca237f314a01a67909cdea35e34`. Unavailable experiments produce explicit status rows, never invented metrics.

## 16. Dataset storage and snapshot policy

Raw real corpora live at `data/raw/<dataset>/<snapshot>/`; complete CSTS outputs live at `data/csts/email/<dataset>/<snapshot>/`. Both are Git-ignored. Acquisition records source/release/license metadata and SHA-256 checksums and refuses overwrite. Only small manifests, aggregate results, and license-safe fixtures belong in Git.

```powershell
python -m experiments.acquire_email_dataset --help
python -m experiments.acquire_cdii_email_portfolio --all-public --probe-only
python -m experiments.ingest_email_dataset --dataset major --snapshot hf-34085a0-20260903
python -m experiments.profile_email_datasets
```

The portfolio runner probes publishers, reuses verified frozen snapshots, stages public
downloads, and supports versioned canonical ingestion and aggregate reports. See the
[acquisition report](results/cdii_dataset_acquisition/final_acquisition_report.md)
for measured availability and commands. Six validated corpora contain 821,219 canonical messages. Phishing Pot supplies 6,675 compatible reported SPF–DKIM–DMARC contexts and 952 repeated sender histories with eligible authentication reports. Receiver trust and recording continuity remain unverified. The six-corpus audit found 30,906 shared exact normalized groups and 1,232 template candidates. The integration regression suite passed 89 tests. The checkpoint also documents observed Enron
history lengths, recording coverage, authentication evidence, and overlap-aware evaluation splits.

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

### Readiness campaign results

Blobs 0–7 covered the baseline audit, temporal correctness, email states, authentication,
motifs, exports, dataset checks, and empirical handoff. The suite grew from 35 to 73 tests.
Final integration collected and passed 73 tests with zero failures, skips or reported warnings.

EPVME has 49,136 messages, including 15,922 with strict eligible event time. From a deterministic
24-message sample and one authentication cohort, the handoff validated 313 objects across multiple
learning-object types and 313 singleton traces with zero adjacency records. These are export and
structure checks. Neither verified corpus supports longitudinal sender–recipient transitions.

| Mechanism | All reported observations | Strict time-eligible |
|---|---:|---:|
| SPF | 46 | 32 |
| DKIM | 18 | 9 |
| DMARC | 16 | 9 |
| ARC | 4 | 0 |

The strict counts reflect timestamp filtering of frozen evidence. No default receiver trust was
assumed, and legacy context cannot validate receiver-compatible joint outcomes. LM and ZDT
transfer, EPVME schema robustness, and historical authentication counts matched. MeAJOR
classification differed only in floating-point threshold rounding. Synthetic P3 CSTS AUROC
changed from `0.6431043663471778` to `0.6430663319640956`. Its cause remains unconfirmed.
See the [regression comparison](results/cyberdynamics_handoff/regression_comparison.csv) and
[paper-ready tables and figures](results/paper_refresh/).

### Running locally

The package metadata declares Python `>=3.10`. The current `StrEnum` implementation requires
Python 3.11 or later, and integration was verified on 3.12.10. Use an isolated checkout for
benchmark commands that regenerate tracked outputs. Real-data commands require local ignored snapshots.

```powershell
python -m pip install -e . pytest
python -m pytest -ra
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

Use `$snapshotRoot` for the checkout holding the pinned raw and canonical snapshots, and
`$canonicalSnapshot` for the EPVME canonical snapshot folder. Use a fresh ignored staging version.

```powershell
python -m experiments.acquire_email_dataset --help
python -m experiments.ingest_email_dataset --dataset major --snapshot hf-34085a0-20260903 --derived-version readiness-v1
python -m experiments.report_authentication_coverage $canonicalSnapshot --dataset epvme --snapshot git-f559178d-20260903
python -m experiments.audit_email_readiness --snapshot-root $snapshotRoot --output data/staged/cdii-rerun/audit
python -m experiments.validate_cdii_handoff --snapshot-root $snapshotRoot --summary-dir data/staged/cdii-rerun/reports --artifact-dir data/staged/cdii-rerun/artifacts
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
docs/cyberdynamics_ii_readiness/  implementation and validation contracts
results/cyberdynamics_handoff/    aggregate reports and downstream handoff
tests/                           unit and regression tests
```

## 22. Relationship to Cyber Dynamics

```text
CSTS objects -> Phi -> X_t -> downstream Cyber Dynamics analysis
```

CSTS represents data and system semantics. A downstream coarse-graining map `Phi` may derive macrostates `X_t`; Cyber Dynamics then analyzes their evolution. This repository deliberately implements no macrostate equations, regimes, random walks, transition matrices, first-passage analysis, SDEs, forecasting, or control.

Cyber Dynamics II uses the scoped evidence and trace exports to study email macrostates,
authentication coherence, coupled stochastic processes, random walks, statistical mechanics,
behavioral trajectories and regime transitions, stability and metastability, first passage,
recurrence and recovery, large deviations, adversarial perturbations, forecasting and early
warning, and control and intervention. See the
[handoff](results/cyberdynamics_handoff/email_csts_handoff.md),
[readiness manifest](results/cyberdynamics_handoff/readiness_final.json), and
[limitations](results/cyberdynamics_handoff/outstanding_limitations.md).

## 23. Limitations

- The Enron archive contains historical personal communications and stays in ignored local storage. See the acquisition report for the scope of measured temporal coverage.
- Only one available real corpus has two classes, so cross-dataset transfer is unsupported.
- MeAJOR exposes normalized text and labels but no reliable sender, recipient, or event time.
- EPVME is controlled/synthetic malicious email, not a natural prevalence sample.
- Mapping coverage is descriptive engineering coverage, not scientific validity or dataset quality.
- Derived text statistics are deliberately simple and should not be read as a competitive phishing detector.
- Sting9 and Phishing Pot require usable exports and confirmation of permitted use. Cambridge requires authorized access.
- The handoff validation is sample-bounded with dataset-dependent observation masks. Verified natural BEC/ATO trajectories, longitudinal authentication, and recovery coverage remain unavailable. Infrastructure readiness and scientific validation are separate milestones.

## 24. Citation and references

When using results, cite the upstream datasets and preserve their license terms:

- [EPVME repository](https://github.com/sunknighteric/EPVME-Dataset)
- [MeAJOR Corpus paper](https://arxiv.org/abs/2507.17978)
- [Pinned MeAJOR distribution](https://huggingface.co/datasets/zefang-liu/phishing-email-dataset)
- [CMU Enron Email Dataset](https://www.cs.cmu.edu/~enron/)

Repository-specific paper-refresh facts and artifact paths are indexed in `results/paper_refresh/`.
