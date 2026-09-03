# Email-CSTS handoff for Cyber Dynamics II

Available local substrates are EPVME `git-f559178d-20260903` and MeAJOR `hf-34085a0-20260903`. EPVME is suitable for controlled authentication/malformed-email strata; MeAJOR is suitable for snapshot detection. Neither alone supports persistent human behavioral dynamics. Enron remains the recommended corpus for relational and temporal dynamics after deliberate local acquisition.

The substrate exposes EntityState, InteractionState, SubgraphState, MotifState, authentication observations, timestamp-quality observations, provenance, observability, and tabular/graph/sequence/trace projections.

Recommended scopes:

- snapshot detection: MeAJOR;
- authentication dynamics: EPVME, while respecting sparse evidence;
- behavioral and relational dynamics: Enron after acquisition;
- distribution shift: 2026 LLM corpus after acquisition, using origin only as evaluation metadata.

Required masks include timestamp quality, observability, evidence class, source snapshot, and mailbox privacy policy. EPVME's controlled/synthetic evidence must not be treated as natural prevalence. MeAJOR lacks reliable event time and persistent identities.

No downstream model should reread or reparse raw sources when the needed semantics already exist in CSTS. Cyber Dynamics may define a downstream coarse-graining `Phi` and macrostates `X_t`; none are implemented here.
