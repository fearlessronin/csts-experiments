# Implementation plan

Use the baseline on the dedicated readiness branch. Gate each blob with targeted checks and the existing suite. Preserve source evidence, backward-compatible readers and existing experimental results.

| Blob | Work and validation |
|---|---|
| 1. Temporal correctness and timestamp quality | Define event-time eligibility, handling of naive and malformed timestamps, chronological ordering and half-open boundaries. Test windows, history, joins and prior-only evidence across offsets and boundary cases. |
| 2. Sender, recipient, mailbox and relationship states | Join canonical sender and recipient edges by message, then scope counts to the focal identity and eligible time window. Test direction, privacy policy, generator inputs and cross-window isolation. |
| 3. Authentication observations and state summaries | Aggregate supported mechanisms by subject and window with evidence provenance. Test unknown and unavailable observations separately from explicit outcomes. |
| 4. Email structural and temporal motifs | Define motif-specific typed patterns, recurrence conditions and temporal support. Test positive, near-miss and out-of-window fixtures. |
| 5. Temporal traces and learning-object exports | Preserve chronological order, window support, observability and missing-window semantics through tabular, graph, sequence and trace exports. Validate label exclusion and compatibility. |
| 6. Dataset acquisition and capability validation | Verify frozen snapshots, manifests and checksums. Confirm event-time and identity continuity before selecting longitudinal corpora. Keep payloads outside Git. |
| 7. Real-corpus validation and final handoff | Exercise supported scopes, document blocked analyses and deliver reproducible state exports and coverage evidence for downstream research. |

CSTS owns semantic mapping, observation lineage and state projections. Cyber Dynamics II owns the mathematical analysis of those projections.
