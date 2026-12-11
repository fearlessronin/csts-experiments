# Repository inventory

The audit used `C:\fearlessronin\csts-experiments`. Before the checkpoint, local `main` and live GitHub `main` pointed to `99f9d5b6250de1e9880bbc37e441bdd249956186` (0 ahead, 0 behind). The checkout was clean with zero untracked files. Fetch and push URL: `https://github.com/fearlessronin/csts-experiments.git`.

Local branches at inspection: `main`. Remote branches: `main`, `feat/paper-figure-redesign` (`67d8bd08a36e89f82a0437c61e86f8ac961a3aec`). `origin/HEAD` points to `origin/main`. Created `feat/csts-cyberdynamics-ii-readiness` from that baseline. The separate VS Code checkout had 30 local changes and was inspected read-only.

| Area | Existing entry points |
|---|---|
| Entities and typed relations | `src/csts/schema.py`, email `schema.py` with relation signatures, `ids.py`, legacy `graph_builder.py` |
| Evidence contracts | `src/csts/core/` contains observations, annotations, artifacts, provenance, observability, lifecycle, attribute history, validation and capability manifests |
| Time | `core/time.py`, `core/timestamp_quality.py`; `temporal/windows.py` (sliding/tumbling), `sessions.py`, `history.py` (entity and interaction), `joins.py`, `traces.py` |
| Email ingestion and authentication | `src/csts/domains/email/` contains parser, adapters, identity/privacy policy, bundle, catalog, snapshots and SPF/DKIM/DMARC/ARC observation types |
| States and motifs | `learning/objects.py` and `builders.py`; email `states.py` wraps message, sender, mailbox, domain, authentication, interaction, subgraph and motif builders |
| Storage and projections | `src/csts/storage.py` reads and writes canonical tables; `learning/views.py` exports tabular, graph, sequence and trace views |
| Dataset governance | `configs/email_datasets/` defines ten capability profiles. `results/manifests/` stores snapshot/checksum records and Enron manual status. `experiments/` covers acquisition, validation, ingestion, profiling, legacy benchmarks and paper generation |
| Tests and handoff | `tests/` contains seven test modules. `results/cyberdynamics_handoff/email_csts_handoff.md` describes scope and evidence masks. `results/paper_refresh/` contains indexed figures, tabular artifacts and interpretation notes |

The handoff calls for preserving timestamp quality, observability, evidence class, source snapshot and mailbox privacy policy in downstream work. Label and origin annotations are reserved for evaluation.
