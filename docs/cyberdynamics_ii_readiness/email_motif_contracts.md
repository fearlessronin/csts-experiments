# Email motif contracts

Previously, the six named policies delegated to a generic focal-entity relation counter. Email motif construction version 2 uses message-centered canonical queries and still returns MotifState. Generic motif construction remains available for other domains.

All motifs apply the selected timestamp policy inside the half-open UTC observation interval and honor EmailWindow dataset and snapshot scoping. Supply provenance for mixed snapshots. Pass separate prior records with `prior_start` to enable history on `[prior_start, start)`. A prior interval without eligible evidence is identified separately from unavailable history. Any novelty is relative to supplied history.

Each state carries stable identifiers, canonical entity and relation membership, provenance, and observability and timestamp-quality summaries for the selected message evidence. Current and historical message IDs are separate. Occurrence count is the number of distinct eligible supporting messages, including single occurrences. Where a statistic has no supported denominator it is null. Evidence counts describe this materialization and cannot establish population-level inactivity. Domain links describe observed association. Only canonical edges or stored observations drive the computations.

| Motif | Focal scope and evidence | Occurrence, coverage and summary |
|---|---|---|
| `sender_fan_out` | Sender. SENT_BY then SENT_TO on the same messages, with optional recipient USES_DOMAIN | Distinct sent messages, distinct recipients and recipient domains. Histogram counts messages by observed recipient count and reports messages lacking recipient evidence separately. Concentration sums squared recipient shares of distinct message-recipient pairs. |
| `repeated_sender_recipient` | Directed sender and explicit recipient_id. Join SENT_BY and SENT_TO on message | Message occurrences, consecutive timed gaps, and recurrence across disjoint caller-attested covered windows. Occupied windows divided by eligible windows. Uncovered windows are outside the denominator. Persistence requires occurrences in both current and historical supports. |
| `domain_many_mailboxes` | Domain. USES_DOMAIN on identities seen as sender or recipient | Distinct mailbox identities and de-duplicated USES_DOMAIN records. A message associated through several mailboxes counts once. Concentration uses the distribution of message-mailbox incidences. Novelty and persistence compare mailbox sets against the supplied past. |
| `repeated_url_domain` | Domain. CONTAINS_URL followed by canonical USES_DOMAIN | Distinct messages and sender and recipient identities, covered-window recurrence and prior-window presence. URL domains require recorded canonical links. |
| `authentication_instability` | Sender and explicit protocol mechanism, SPF by default. SENT_BY and Blob 3 mechanism observations | Consecutive distinct timestamps with a single message and a single deduplicated result are comparable if receiver, context family, verification basis and identity type match. Same-time messages, missing receivers and multiple candidate reports are ambiguous. Compare each field only when populated on both sides. Availability transitions have separate counts. |
| `repeated_message_domain` | Domain. Sender/recipient USES_DOMAIN paths, canonical URL paths, explicit evaluated-domain observations, or caller-specified typed message-to-domain edges | Distinct supporting messages overall, with separate message sets and counts by domain role. A message may occupy more than one role. Historical role counts use the same predicates. |

For interarrival calculations, a unique eligible canonical message timestamp takes precedence. Otherwise the timestamp must agree across the available message edges or authentication observations used as fallback. Messages lacking a unique timestamp can support structural counts and are excluded from temporal denominators.

## Supporting motifs

- `reply_chain_continuity` records canonical REPLY_TO pairs among a sender's messages or around a focal message and identifies which targets are inside the window. Absence of reply edges leaves continuity unsupported.
- `new_sender_recipient` uses the directed pair join and reports whether a present pair was previously unseen in the provided history.
- `repeated_conversation_participants` lists recipients participating in multiple messages from the focal sender. This is a recurring participant projection without a thread identity claim.
- `sender_infrastructure_change` compares canonical infrastructure targets for the focal sender across the two intervals. Observed set differences require evidence on both sides.
- `authentication_identity_change` uses compatible consecutive pairs and compares evaluated domains, identities and selectors.

## Controlled fixture results

Both graphs contain four messages, two senders and two recipients. In the grouped graph, sender A reaches one recipient twice. In the crossed graph, sender A reaches two recipients once each. Concentrations are 1.0 and 0.5. The grouped A→X pair occurs in two of three covered windows and has a one-hour interarrival. The third covered window is empty.

A shared domain has two associated mailbox identities and two messages. Its URL role occurs in two covered windows. The authentication fixture has one compatible SPF result change and two availability transitions. The unrelated sender, right-boundary message and label observation do not contribute.
