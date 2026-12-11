# Authentication state contracts

Authentication-Results, ARC-Authentication-Results and supported SPF headers supply reported evidence. The parser retains the claimed service identifier and explicit evaluated-identity properties when recognized. From and Return-Path remain source header evidence. They do not supply a missing evaluation identity or establish alignment. DKIM-Signature contributes SIGNED_BY selector evidence only. ARC authentication reports contribute mechanism claims. An ARC seal does not establish ARC verification.

The observation envelope carries message identity, provenance, evidence text, observability, event and ingestion time, and optional confidence. The payload adds a raw artifact reference, dataset, verification basis, claimed receiver, header instance, explicit evaluated identity type and identity, canonical source-IP and selector identifiers, and optional alignment. Reconstructed and independently validated evidence have distinct verification bases for future producers. The adapter emits reported results and unavailable evidence. Event time inherited from the message Date header is labeled as such. It is a proxy for temporal placement, and the actual receiver-verification instant is usually unavailable.

## Scope and counts

Use `build_authentication_state` with message, sender, recipient, sender_domain, organization or cohort scope. Sender-domain membership follows canonical sender edges and their domain edges. Organization scope requires caller-supplied canonical mailbox membership. Snapshot filtering follows the EmailWindow contract. The same half-open UTC eligibility policy applies to observations and their supporting graph.

Per-mechanism totals distinguish eligible messages, messages with reports and individual reported observations. The reported-result denominator is the number of deduplicated reported observations. With evidence, an absent failure category has a zero proportion. Without evidence, proportions are null. A literal result of none contributes to the observed denominator. Observability and evidence-class counts describe the available records. Missing report counts are separately measured per eligible message. Multiple different reported outcomes are flagged as conflicting or ambiguous even when different signatures or receivers could explain them. Exact duplicate evidence with the same message, mechanism, provenance, header context and payload is counted once.

Trust is unknown unless a named policy callback evaluates the evidence and provenance. An identifier claimed in a header is not independently authenticated. The caller must establish the receiver and evidence chain before declaring a result trusted. No dataset here supplies a default trusted-receiver policy.

## Joint observations and trajectories

Multi-mechanism tuples require the same message, provenance, header instance and receiver. Distinct headers, ARC instances and unknown legacy contexts stay separate. Within a context, a mechanism with conflicting categories is masked. A duplicate category can contribute once to a tuple without collapsing its individual observations in mechanism distributions. Result/alignment tuples pair fields from the same observation. Counts describe distinct tuples per message, so tuple counts can exceed message counts. An all-missing tuple represents a message without compatible evidence for the requested fields.

Infrastructure summaries count distinct evaluated domains, source IPs, selectors and receivers. An explicitly supplied prior interval ends at the current window start and supports observed overlap, additions and disappearances. Alignment counts are exposed for each interval. Unavailable evidence limits these comparisons. No current DNS lookup supplies historical evidence.

## Coverage and limits

See the [coverage report](../../results/cyberdynamics_handoff/authentication_coverage_blob3.json) for a strict-time recount of existing canonical Parquet, alongside historical parser totals. Run `python -m experiments.report_authentication_coverage <snapshot-directory> --dataset <id> --snapshot <id>` with the checkout installed or its src on the import path. Existing snapshots generally lack header instance and evaluated-identity metadata added here, so they cannot establish complete receiver-compatible joint tuples without a new materialization. This layer exposes descriptive inputs for downstream trajectories and keeps protocol outcomes separate.
