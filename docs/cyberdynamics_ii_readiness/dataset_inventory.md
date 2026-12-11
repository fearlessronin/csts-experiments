# Local dataset inventory

Read-only inventory across the primary checkout, the original VS Code checkout and sibling projects under `C:\fearlessronin`. Both email corpora below reside in the VS Code checkout, under `data/raw/<dataset>/<snapshot>` and `data/csts/email/<dataset>/<snapshot>`. All seven expected canonical Parquet files are present for the two pinned snapshots. Capability statements use committed profiles and the previous handoff. Availability is based on file presence.

| Dataset / snapshot | Raw | Canonical | Manifest | Checksums | Event time | Persistent identity | Authentication | Ground truth / annotations | Longitudinal continuity |
|---|---|---|---|---|---|---|---|---|---|
| EPVME / `git-f559178d-20260903` | Eight ZIPs | Present | Snapshot | Present | Partial, 15,922 plausible of 49,136 | Source-scoped mailboxes | Sparse SPF/DKIM/DMARC/ARC | Controlled attack-scenario annotations | Human continuity unestablished |
| MeAJOR / `hf-34085a0-20260903` | CSV | Present | Snapshot | Present | Missing | Unavailable | Unavailable | Safe/phishing labels | Unavailable |
| MeAJOR / `hf-main-20260903` | CSV | Absent | Local snapshot | Present | Unverified | Unverified | Unverified | Unverified | Unverified |
| Enron / none found | Absent | Absent | Manual status | Absent | Unverified | Unverified | Unverified | Unverified | Unverified |
| Sting9 / none found | Absent | Absent | Capability only | Absent | Unverified | Unverified | Unverified | Unverified | Unverified |
| Phishing Pot / none found | Absent | Absent | Capability only | Absent | Unverified | Unverified | Unverified | Unverified | Unverified |
| 2025 merged phishing / none found | Absent | Absent | Capability only | Absent | Unverified | Unverified | Unverified | Unverified | Unverified |
| 2026 LLM phishing / none found | Absent | Absent | Capability only | Absent | Unverified | Unverified | Unverified | Unverified | Unverified |
| Cambridge phishing, spam and Abusix / none found | Absent | Absent | Restricted capability contracts | Absent | Unverified | Unverified | Unverified | Unverified | Unverified |
| UNSW-NB15 / Paper I snapshot unverified | Candidate CSV in sibling `csts_zdt/data/raw/CIC UNSW NB15/` | Unverified | Sibling ingestion config | Unverified | Unverified | Unverified | Unverified | Unverified | Unverified |
| CIC-IDS2017 / none identified | Not found | Not found | Not found | Not found | Unverified | Unverified | Unverified | Unverified | Unverified |

Tracked synthetic EnvA/EnvB inputs, build artifacts and small EML fixtures are present in the primary checkout. The UNSW-NB15 filename and sibling adapter establish a candidate source for follow-up. Paper I lineage still needs verification. No new acquisition or materialization ran during this inventory.
