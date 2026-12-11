# Cyber Dynamics II email portfolio acquisition

Full Enron ingestion passed for **517,401 canonical messages** with zero exact-byte duplicates, parser failures, or conflicting Message-IDs. Thirty-one messages were retained with parser warnings. The 443,254,787-byte archive produced 328,902,137 bytes of canonical output. Acquisition and initial validation took 3,186.693 seconds, followed by 360.629 seconds for the detailed validation.

Three publisher files totaling **841,548,187 bytes** were downloaded successfully and frozen in the local checkout. Both Zenodo releases passed full canonical validation. Enron's complete archive passed integrity checks and contains 517,401 mail files. The Enron canonical measurements in this checkpoint cover a separately versioned sample of 2,000 records.

## Initial acquisition checkpoint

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

## Final validation checkpoint

The historical acquisition measurements above are preserved at Git commit
`78e7a45ad8af802e20dd7596d43b1fa5b664d721`. The refreshed aggregate files describe
the current validation scope. [Enron validation](enron_full_validation.json)
distinguishes source records, parser warnings, successful canonical materialization,
and distinct source checksums. There were 517,397 strict-eligible time observations and four implausible observations. Among eligible messages, 524 date before 1997 and six after 2005. The 522 observations dated January 1, 1980 form a concentration worth separating in sensitivity analyses. [History lengths](enron_history_length_distribution.csv)
include all measured identities within the input scope. [Temporal scale feasibility](enron_temporal_scale_feasibility.csv)
uses up to three identities per scope and the first ten occupied windows per identity.
The event scale coalesces coincident messages into one state. Fixed windows align to
UTC, with weeks starting Monday. Empty windows have unknown coverage. The full-input smoke produced 600 sampled states, 60 multi-observation histories across the tested combinations, and 540 adjacencies. Zero had verified continuity.

| Scope | Measured identities | Repeated histories | Histories with distinct times | Zero-time successive gaps |
|---|---:|---:|---:|---:|
| Sender | 20,324 | 13,122 | 10,032 | 269,295 |
| Recipient | 78,475 | 59,365 | 41,092 | 2,294,228 |
| Directed pair | 363,362 | 271,309 | 154,160 | 2,289,132 |
| Domain | 13,952 | 11,021 | 7,731 | 498,472 |

Zero-time gaps are between distinct canonical messages with the same timestamp within a scope. Exact source-byte duplication accounts for none of them. The distributions count the same message in each applicable scope. Use Enron for descriptive structural and timing analysis, EPVME for controlled scenarios, MeAJOR and the merged corpus for overlap-aware static evaluation, and the LLM corpus for held-out origin comparisons.

[Authentication coverage](authentication_coverage.csv) separates explicit reports,
unclassified legacy results, and independently validated outcomes. EPVME contains
84 unclassified legacy observations across 38 messages, including 50 time-eligible
observations. Its frozen records lack verification-basis metadata. The other
currently measured inputs contain no observed authentication results. No complete
SPF–DKIM–DMARC receiver context or independently validated outcome was established.

[Overlap-aware split policy](overlap_aware_split_policy.md) documents the separate
private manifests and evaluation rules. The original CSV pairwise overlap estimates
remain in the refreshed aggregate alongside the private-manifest group totals. The five indexed corpora share 30,906 exact normalized text groups and 1,232 candidate template groups across corpus boundaries. The independent source-byte audit found zero exact EML duplicates in Enron.

```powershell
python -m experiments.validate_cdii_email_checkpoint --enron --canonical data/csts/email/enron/cmu-20150507--portfolio-v1 --archive-message-count 517401 --report-dir data/staged/cdii-final
python -m experiments.prepare_cdii_overlap_groups --snapshot-root "<prior checkout>" --include-enron --report-dir data/staged/cdii-overlap
python -m experiments.refresh_cdii_checkpoint_reports --snapshot-root "<prior checkout>" --enron-reports data/staged/cdii-final --overlap-summary data/staged/cdii-overlap/duplicate_group_summary.csv
```

The checkpoint regression suite passed **87 tests**.

## Six-corpus integration

Phishing Pot revision `78be141545ed9e56eefb857808ac78e83eb81b81` was acquired for authorized noncommercial academic research. Credit Rafael Peixoto and the Phishing Pot project under CC BY-NC 4.0. [Dataset and attribution](outstanding_access_requirements.md)

The verified archive is 1,059,562,534 bytes. All 12,864 EML records parsed, and provenance and artifacts preserve all source records. The materialization has 12,857 unique canonical messages, seven exact-byte duplicates, 261 conflicting Message-ID candidates, and 203 canonical message rows with parser warnings. Referential integrity passed. The complete portfolio contains **821,219 canonical messages** across six corpora. These counts include overlapping evidence.

Phishing Pot contains 32,783 SPF, 20,330 DKIM, 18,249 DMARC, and 8,931 ARC reported observations. There are 12,841 messages with evidence, 79,658 strict time-eligible observations, 5,202 messages with receiver metadata, and zero explicit alignment observations. The compatibility audit found 7,311 SPF–DKIM, 6,697 SPF–DMARC, 6,678 DKIM–DMARC, and 6,675 three-mechanism contexts. Twenty contexts contain conflicts. No receiver trust policy was applied and no outcomes were independently validated. [Authentication summary](phishing_pot_authentication_summary.csv)

The 12,706 eligible message timestamps support 952 repeated sender and 1,078 repeated domain histories. Of these, 905 sender and 1,039 domain histories contain distinct times. The multi-scale smoke generated 300 sample states, 30 multi-observation histories across sampled scope-scale combinations, and 270 adjacencies with zero verified continuous adjacencies. The neighborhood smoke also exercised message and authentication states and a structural motif. Recipient and directed-pair scopes are unsupported under redaction. Collection times and verified campaign progression remain unavailable. [Full validation](phishing_pot_validation.json) · [History lengths](phishing_pot_history_length_distribution.csv) · [Temporal scales](phishing_pot_temporal_scale_feasibility.csv)

The six-corpus audit found 30,906 shared normalized text groups and 1,232 candidate template groups. Phishing Pot had zero measured text or template matches with either Zenodo corpus. The historical five-corpus measurement remains in the audit. [Overlap audit](dataset_overlap_audit.csv)

```powershell
python -m experiments.acquire_cdii_email_portfolio --dataset phishing_pot --confirm-noncommercial --resume --ingest --profile --report-dir data/staged/pot-acquisition
python -m experiments.validate_phishing_pot --canonical data/csts/email/phishing_pot/78be141545ed9e56eefb857808ac78e83eb81b81--portfolio-v2 --staging data/raw/phishing_pot/78be141545ed9e56eefb857808ac78e83eb81b81/phishing-pot.zip --acquisition data/staged/pot-acquisition --report-dir data/staged/pot-validation
python -m experiments.prepare_cdii_overlap_groups --base-index data/staged/cdii-acquisition/duplicate-groups/fingerprints.csv --phishing-pot data/raw/phishing_pot/78be141545ed9e56eefb857808ac78e83eb81b81/phishing-pot.zip --report-dir data/staged/pot-overlap
python -m experiments.integrate_cdii_phishing_pot --acquisition data/staged/pot-acquisition --validation data/staged/pot-validation --overlap data/staged/pot-overlap/duplicate_group_summary.csv
```

Enron supplies behavioral macrostate histories and descriptive adjacency for random-walk, coupled-dynamics, regime, and forecasting experiments. Phishing Pot supplies partial reported authentication evidence and repeated sender and domain contexts for coherence analysis. Stability, metastability, large deviations, and first-passage or recovery analyses require an explicit observation model and justified trajectory and episode definitions. Control and intervention experiments require intervention evidence or explicit simulation assumptions. EPVME supplies controlled scenarios. The static corpora support overlap-aware classification and origin-shift benchmarks. These are acquisition and validation results. Scientific computations follow this checkpoint.
