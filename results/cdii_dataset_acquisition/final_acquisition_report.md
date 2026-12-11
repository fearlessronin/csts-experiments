# Cyber Dynamics II email portfolio acquisition

Three publisher files totaling **841,548,187 bytes** were downloaded successfully and frozen in the local checkout. Both Zenodo releases passed full canonical validation. Enron's complete archive passed integrity checks and contains 517,401 mail files. The Enron canonical measurements in this checkpoint cover a separately versioned sample of 2,000 records.

## Dataset results

| Dataset | Connectivity and acquisition | Canonical evidence and research use |
|---|---|---|
| EPVME | GitHub metadata HTTP 200. Reused the frozen GPL-3.0 release `git-f559178d-20260903` with all artifact hashes verified | 49,136 synthetic messages, 15,922 strict-eligible events, 84 authentication observations, and zero repeated eligible sequences under the corpus identity policy. Suitable for controlled scenarios |
| MeAJOR | Hugging Face metadata HTTP 200. Reused the frozen LGPL-3.0 release `hf-34085a0-20260903` with all artifact hashes verified | 18,650 canonical messages. Static labels and text support supervised baselines. Structured times, persistent mailbox identities, and authentication are absent |
| Enron | CMU archive HTTP 200. Downloaded 443,254,787 bytes, closure-checked gzip and tar, and recorded local SHA-256. CMU provides a research distribution and privacy notice | 2,000 canonical messages in the validated sample, all time-eligible. 132 senders and 761 recipients. 89 sender, 547 recipient, and 1,599 directed-pair groups have repeated observations. Authentication and reply edges were absent in the sample |
| 2025 merged phishing | Zenodo v2 file HTTP 200. Downloaded 391,009,420 bytes and verified publisher MD5 and local SHA-256. Publisher metadata lists CC BY 4.0 | 213,189 canonical records, including 4,897 retained exact duplicates. Static text and labels support overlap-aware baselines. Structured timestamps, persistent identities, and authentication are absent |
| 2026 LLM phishing | Zenodo record 20250116 file HTTP 200. Downloaded 7,283,980 bytes and verified publisher MD5, local SHA-256, and ZIP CRC. Publisher data terms are CC BY 4.0 with defensive academic use guidance | 9,986 canonical message records across 5,000 observed and 4,986 synthetic examples, all positive labels. Supports defensive origin comparisons. Structured timestamps, persistent identities, and authentication are absent. The accompanying feature table remains separate |
| Phishing Pot | Pinned GitHub archive HTTP 200. CC BY-NC 4.0 use confirmation pending. Zero bytes transferred | Honeypot EML schema and observed field coverage remain unverified locally |
| Sting9 | Pinned Git tree HTTP 200. Public tree contains a license file. Payload export requires authorized research API access under noncommercial terms. Zero bytes transferred | Campaign schema and chronology unverified |
| Cambridge phishing, spam, Abusix | Research intake pages HTTP 200. Provider approval and the relevant agreement are required for each authorized export. Zero bytes transferred | Record counts, timestamps, identity coverage and authentication are unverified |
| Avocado | LDC catalog candidate LDC2015T03. Acquisition outside the automated run. Zero bytes transferred | Organization and user agreements required. Full dataset capabilities remain unverified |

Enron generated **9 state objects, 7 traces, and 2 valid temporal adjacency records** in one multi-observation sender trace. Zero adjacency records had verified continuous coverage. No compatible SPF–DKIM tuples or independent episode histories were established. EPVME generated 6 state objects and 6 single-observation traces. EPVME authentication observations break down as 46 SPF, 18 DKIM, 16 DMARC, and 4 ARC. Of those, 50 occur on strict-eligible messages. Compatible tuples could not be established from the available context.

## Reports and costs

- [Endpoint probes](endpoint_probe_results.csv), [acquisition status](acquisition_status.csv), [snapshot inventory](snapshot_inventory.csv), and [schema inventory](source_schema_inventory.json) record endpoint status, release, terms, and publisher artifact checksums.
- [Canonical counts](canonical_ingestion_summary.csv), [authentication](authentication_coverage.csv), [longitudinal capability](longitudinal_capability.csv), [trajectory feasibility](trajectory_feasibility.csv), and [state smoke](state_smoke_test_summary.csv) contain aggregate outcomes. Empty metrics mean unevaluated or unsupported. Explicit zeroes are measured within the stated scope.
- [Overlap audit](dataset_overlap_audit.csv) counts 4,403 exact normalized text matches between the LLM corpus and 2025 merged, 280 between MeAJOR and 2025 merged, and zero between MeAJOR and the LLM corpus. Candidate template overlap replaces URLs, addresses, and numbers in text with at least 13 tokens, then counts shared templates representing distinct normalized texts. This heuristic covers template substitutions.
- [Machine-readable manifest](acquisition_manifest.json) records the latest recheck timings, available disk space, and canonical payload sizes. The successful initial full canonical runs took approximately 264 seconds for 2025 merged and 13 seconds for the LLM corpus. The complete Enron canonical run was pending when the bounded checkpoint was measured.
- [Outstanding access requirements](outstanding_access_requirements.md) identifies the specific confirmations, licenses and export steps for each gated source.

Raw archives, canonical Parquet, and state samples stay in ignored local data directories. Published checksums and aggregate measurements are included in Git.

## Reproduction

From the repository root, install the project in your environment and point the runner at any existing pinned EPVME and MeAJOR snapshots.

```powershell
python -m pip install -e .
python -m experiments.acquire_cdii_email_portfolio --all-public --probe-only --report-dir data/staged/cdii-probe
python -m experiments.acquire_cdii_email_portfolio --all-public --resume --ingest --profile --snapshot-root "<prior checkout>"
python -m experiments.acquire_cdii_email_portfolio --dataset enron --resume --ingest --profile --limit 2000 --report-dir data/staged/cdii-enron-sample
python -m pytest -q
```

The regression suite passed **84 tests**. For subsequent analysis, use EPVME for controlled inputs, Enron for descriptive longitudinal structure after full validation, MeAJOR and the 2025 merged release for overlap-aware static experiments, and the 2026 LLM release for defensive origin comparisons. Reassess authentication trajectories after obtaining authorized data with stable identity and compatible authentication context.
