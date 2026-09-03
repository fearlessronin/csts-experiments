# CSTS v3 refresh evidence notes

## A. New implementation capabilities

Immutable real-email acquisition, directory-contained CSV ingestion, large RFC/message fields, derived timestamp-quality observations, conservative alternate authentication-header parsing, real-corpus profiling, confidence intervals, and reproducible SVG figures are implemented.

## B. New formal concepts now implemented

The core now distinguishes timestamp quality from source time and supports four label-free learning objects: EntityState, InteractionState, SubgraphState, and MotifState. All retain temporal support, canonical membership, provenance, and observability.

## C. Email domain extension

Email-CSTS maps RFC/MIME messages, mailboxes, domains, URLs, attachments, DKIM selectors, authentication results, labels, and raw artifacts without executing active content or collapsing missing evidence into failure.

## D. Real datasets and snapshots

- EPVME `git-f559178d-20260903`, upstream `f559178d…`, 49,136 messages.
- MeAJOR `hf-34085a0-20260903`, upstream `34085a03…`, 18,650 messages.
- Enron is manual/unavailable; no results are fabricated.

## E. Existing LM/ZDT results retained

The transfer, perturbation, integration, and ZDT CSVs remain the regression evidence for the original synthetic experiments.

## F. New email experiments

MeAJOR supports a genuine stratified two-class comparison. Random-forest AUROC is 0.8287 for source/event features and 0.8291 for CSTS-derived features. Logistic AUROC is approximately 0.7295 for both. See `table_email_snapshot_baseline.csv` for bootstrap intervals and class counts.

## G. New substrate-reuse evidence

Both materialized corpora project into tabular, graph, sequence, and temporal-trace views with zero raw rereads, zero repeated identity resolution, and zero source-specific downstream transforms after canonicalization.

## H. New learning-object evidence

All four object classes pass identity, relation, time, provenance, observability, label-exclusion, and view-export checks. See `table_learning_object_validation.csv`.

## I. Tables suitable for paper inclusion

Use the exact paths in `table_index.md`. Primary candidates are dataset profiles, snapshot baseline, schema robustness, authentication, substrate reuse, learning-object validation, and pipeline reuse.

## J. Figures suitable for paper inclusion

Use the SVG files indexed in `figure_index.md`; corresponding table data is copied into `results/figure_data/`.

## K. Limitations

Only MeAJOR has both classes. No compatible second labeled corpus, Enron snapshot, Phishing Pot snapshot, or LLM-origin corpus is locally available. EPVME is controlled/synthetic and its source dates contain substantial quality issues.

## L. Claims supported by evidence

- Common email classification can run from CSTS-derived features without rereading raw source semantics.
- Canonicalization is more stable than literal source-field matching under tested case/alias perturbation.
- One canonical materialization supports multiple view and learning-object families.
- Timestamp and authentication uncertainty can be represented without overwriting evidence.

## M. Claims not supported by current evidence

No SOTA claim, natural-world prevalence claim, valid cross-dataset transfer claim, Enron behavioral finding, LLM-phishing robustness claim, or Cyber Dynamics claim is supported.

## N. CSTS v2 sections likely requiring updates

Update architecture, formal objects, time/observability, domain extension, implementation, evaluation, limitations, and appendix/reproducibility sections. Do not edit the manuscript automatically.
