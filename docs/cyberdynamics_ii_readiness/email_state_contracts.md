# Email behavioral state contracts

The builders consume canonical records through EmailWindow. The input uses message → identity SENT_BY and SENT_TO edges, identity → domain USES_DOMAIN edges, and canonical URL, attachment, selector, IP, ASN and reply edges. A sender-recipient pair joins two edges on their message ID. It represents a derived interaction projection and creates no canonical edge. SENT_TO establishes addressed recipients in source evidence. It does not establish delivery or receiver-side timestamps.

## Scope, coverage and lineage

Each query uses the half-open UTC event-time interval and a configurable Blob 1 timestamp policy. Pass dataset and snapshot with canonical provenance rows to scope a mixed input. Inline dataset and snapshot fields also scope records. Without a provenance index, untagged rows are assumed to come from the caller's single materialization. Use separate indexes for separate snapshots.

EntityState and InteractionState retain focal identity, stable scope-and-policy-based ID, construction version, temporal support, canonical message and endpoint IDs, supporting relation IDs and provenance. Current and historical message IDs are separate. Observability and timestamp quality count distinct selected evidence records across those supports. Authentication and timestamp-quality observations may contribute lineage. Annotation rows and unrecognized observation types never enter these builders. The state only extracts explicitly supported message attributes.

Counts describe eligible recorded messages. A zero message count with unavailable observation coverage does not establish observed inactivity. Optional edge statistics are null when corresponding evidence is missing. Scope and coverage are reported with every state. Provenance includes selected messages, relationships and supported observations. ID-returning queries can be paired with EmailWindow.evidence() to retrieve the supporting rows.

## Summary definitions

| State | Fields and calculation |
|---|---|
| Sender | `message_count` and legacy `send_frequency` count distinct sent messages. `sending_frequency_per_hour` divides by window hours. `unique_recipient_count` and `recipient_fanout` count distinct recipients across those messages. `unique_recipient_domain_count` follows their domain edges. `recipient_concentration` sums squared recipient shares of distinct message-recipient pairs. |
| Sender message evidence | `message_size_samples` counts messages with canonical `size_bytes`; `mean_message_size_bytes` averages them. `unique_url_count`, `unique_attachment_count` and `infrastructure_ids` summarize canonical targets. Message size remains unavailable for releases without the attribute. |
| Recipient and mailbox | `incoming_message_count` and `outgoing_message_count` count distinct addressed and sent messages. `unique_counterpart_count` counts the union. `sender_diversity` and `recipient_diversity` are Shannon entropies of role-specific message-counterpart frequencies. `recurring_counterpart_count` counts counterparts seen on multiple distinct messages. `incoming_ratio` and `outgoing_ratio` divide by the sum of directional counts. `reply_message_count` counts messages with a canonical REPLY_TO edge. `internal_external` is null pending a supported affiliation contract. |
| Domain | `message_count` follows eligible mailbox-domain or URL-domain associations. `sender_ids` and `recipient_ids` list domain-bound identities separately. `sending_infrastructure_ids` includes infrastructure targets associated with messages from domain-bound senders. `associated_url_ids` requires a canonical URL-domain edge. `relationship_type_count` counts types across supporting message paths. `authentication_distribution` counts supported message authentication observations by mechanism and observability. |
| Sender-recipient | `interaction_count` and `historical_interaction_count` count distinct joined messages in current and historical windows. First and most-recent observations use the minimum and maximum sender-edge time across both supports. Mean, minimum and maximum interarrival seconds use consecutive current-window message times and are null for fewer than two messages. `directionality` records the role order. `reply_message_count` requires explicit reply edges. `relationship_persistence` indicates occurrence in both supports. |

## Historical context

`prior_start` and separately supplied canonical prior relations define `[prior_start, start)`. For fixed lookback, set the lower bound to start minus the desired duration. For expanding history, use the beginning of the vetted recording. Training-only analyses must pass prior rows from the training segment. No row at or after the current start contributes to history.

`new_counterpart_count` or `new_recipient_count` is the size of the current set minus the prior set. Previously observed counts measure their intersection. Novelty ratios divide the difference by current set size. Set-based persistence divides the intersection by prior set size. Undefined ratios and metrics without configured history are null. A supplied history interval with zero eligible messages is marked `no_eligible_evidence`. Novelty is relative to that evidence, and first appearance cannot establish objective newness.
