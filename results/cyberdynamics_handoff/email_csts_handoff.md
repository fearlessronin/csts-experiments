# Email-CSTS handoff for Cyber Dynamics II

## Blob 7 validation and consumption

Start with [readiness_final.json](readiness_final.json), then the
[state counts](state_generation_summary.csv), [trace diagnostics](temporal_trace_summary.csv),
[authentication summaries](authentication_state_summary.csv), [motif counts](motif_generation_summary.csv),
[export checks](export_roundtrip_validation.csv), and [limitations and reproduction](outstanding_limitations.md).
The state package and derived views are stored in ignored local staging because canonical
identifiers, timestamps and evidence links can still expose sensitive information.

CSTS supplies canonical observations, persistent entities where supported, typed relationships,
authentication evidence, time and provenance, behavioral learning objects, structural and
relational motif inputs, valid temporal traces and external evaluation annotations.

Cyber Dynamics II consumes those inputs to construct email cyber macrostates, authentication
coherence functionals, coupled stochastic processes, random walks, behavioral regimes, stochastic
transition kernels, stability and metastability, first-passage theory, large-deviation analysis,
forecasting, recovery dynamics, and control and intervention analyses.

Resolve canonical membership through the scoped materialization and provenance tables. Load the
versioned state package with `csts.storage.read_learning_objects`. Use adjacency and its
continuity masks when deciding which pairs are eligible. Join evaluation labels separately
from the source-scoped annotations table. Missing coverage and untrusted authentication
reports remain explicit.

## Dataset roles

Available local substrates are EPVME `git-f559178d-20260903` and MeAJOR `hf-34085a0-20260903`. EPVME is suitable for controlled authentication/malformed-email strata; MeAJOR is suitable for snapshot detection. Neither alone supports persistent human behavioral dynamics. Enron remains the recommended corpus for relational and temporal dynamics after deliberate local acquisition.

The substrate exposes EntityState, InteractionState, SubgraphState, MotifState, authentication observations, timestamp-quality observations, provenance, observability, and tabular/graph/sequence/trace projections.

Recommended scopes:

- snapshot detection: MeAJOR;
- authentication dynamics: EPVME, while respecting sparse evidence;
- behavioral and relational dynamics: Enron after acquisition;
- distribution shift: 2026 LLM corpus after acquisition, using origin only as evaluation metadata.

Required masks include timestamp quality, observability, evidence class, source snapshot, and mailbox privacy policy. EPVME's controlled/synthetic evidence must not be treated as natural prevalence. MeAJOR lacks reliable event time and persistent identities.

No downstream model should reread or reparse raw sources when the needed semantics already exist in CSTS. Cyber Dynamics may define a downstream coarse-graining `Phi` and macrostates `X_t`; none are implemented here.
