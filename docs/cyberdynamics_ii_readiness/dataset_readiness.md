# Email dataset readiness

The audit verifies pinned local raw bytes against SHA-256 and compares the local manifest to its committed copy. It checks the schemas of all seven existing canonical tables and reports aggregates from the frozen materializations. The adapter and mapping versions refer to those historical snapshots. Run the audit from this checkout with CSTS installed here or with its `src` on Python's import path.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
python -m experiments.audit_email_readiness --snapshot-root 'C:\Users\fearl\AppData\Roaming\Code\User\workspaceStorage\bf9d8daa6e081457a62075d910b75b5a\openai.chatgpt\virtual-workspaces\5c2af856d635a33e'
```

## Validated snapshots

| Dataset | Messages | Strict eligible time | Sender / recipient message coverage | Supported use |
|---|---:|---:|---:|---|
| EPVME | 49,136 | 15,922 | 45,666 / 45,794 | Controlled authentication and schema perturbations under synthetic scenario evidence |
| MeAJOR | 18,650 | 0 | 0 / 0 | Static classification with 11,322 safe and 7,328 phishing annotations |

EPVME has 10 verified artifacts including the GPL-3.0 license text. MeAJOR has two verified artifacts and pinned LGPL-3.0 metadata. MeAJOR has no separately hashed license text. The materialization records its source evidence as observed. This does not independently establish the real-world origin of every text.

EPVME contains 57 messages with a recognized authentication report header. Frozen SPF/DKIM/DMARC/ARC observation totals are 46/18/16/4, of which 32/9/9/0 belong to messages with strict eligible time. No default receiver trust applies. Legacy header context is insufficient to measure compatible joint reports. Some raw messages have reply-related headers, while the frozen graph has no REPLY_TO edges. Evidence quality, attachment and URL counts, and the sparse infrastructure associations are in the machine-readable reports.

The longitudinal audit groups distinct eligible messages by canonical sender, recipient and directed pair. It measures repeated sequences, UTC-day occupancy, spans, elapsed gaps and authentication evidence when present. Neither snapshot produced a repeated eligible canonical identity or pair. EPVME uses record-scoped mailbox IDs and its dated evidence is synthetic scenario chronology. MeAJOR has no structured event time or persistent identities. Neither validates continuity, independently annotated episodes, post-episode coverage, recovery or first passage.

## Acquisition and usage

- **Enron.** CMU distributes the May 7, 2015 Maildir corpus for research and asks users to respect privacy. The distribution page does not specify an explicit reusable license. Maildir messages typically have extensionless filenames. The existing adapter expects EML filenames, parses RFC dates, retains normalized mailbox addresses and records authentication as unavailable. Identical valid Message-IDs share identity when bytes agree, while conflicting bytes trigger fallback identity. Folder copies without valid IDs can still appear separately. Thread headers do not produce canonical reply edges today. Evaluate deduplication and timestamp/identity coverage before treating it as an organizational baseline. Security labels are unavailable. [CMU distribution](https://www.cs.cmu.edu/~enron/)
- **Sting9.** Use the official export documentation after confirming noncommercial terms and access. Inspect the approved structured export before mapping it to CSV. Campaign observations may be usable, while identity persistence, timestamps, authentication and episode support remain unverified. [API documentation](https://sting9.org/research/api-docs) · [Terms](https://sting9.org/terms)
- **Phishing Pot.** The source offers EML honeypot samples under CC BY-NC 4.0. After confirming noncommercial use, pin a revision and stage its email directory for local inspection. The adapter redacts mailbox identities. Validate report and campaign evidence before using collection dates as chronology. [Repository](https://github.com/rf-peixoto/phishing_pot) · [License](https://github.com/rf-peixoto/phishing_pot/blob/main/LICENSE)
- **2025 merged corpus.** Zenodo v2 provides merged and balanced CSVs under CC BY 4.0. Start with the merged file, verify the published MD5, then freeze its SHA-256. It is a candidate for static label evaluation. Check the actual schema, constituent-source overlap and label meanings before use. Longitudinal fields and source-specific terms remain unverified. [Release](https://zenodo.org/records/17314806)
- **2026 LLM corpus.** Zenodo describes stylometric feature CSVs with human-written and generated phishing data under CC BY 4.0 and code under MIT. Inspect the archive offline to determine whether it includes supported message records. Use model origin only for evaluation. Generated examples are controlled evidence with no natural campaign chronology. [Release](https://zenodo.org/records/20250116)
- **Cambridge phishing, spam and Abusix.** Obtain project approval and an authorized export under provider conditions. The public description establishes collection scope, while schema, labels, time/identity fields, authentication and privacy permissions must be confirmed for each release. All three local contracts deny routine ingestion. [Provider dataset list](https://www.cambridgecybercrime.uk/datasets.html)

Any use not supported or identified as a candidate above remains unvalidated. In particular, no current corpus validates natural authentication or infrastructure trajectories, BEC/ATO recovery, or post-episode behavior.

### Enron staging commands

Run after confirming local research handling for private communications. The official endpoint reported 443,254,787 compressed bytes during the audit. Reserve at least 10 GB as a working estimate for archive, extracted mail, frozen copy and derived tables. Full-corpus memory requirements remain unmeasured. Use a fresh staging directory under ignored `data/staged`.

```powershell
$stage = New-Item -ItemType Directory -Path ("data/staged/enron-" + [guid]::NewGuid())
$archive = Join-Path $stage.FullName 'enron_mail_20150507.tar.gz'
curl.exe --fail --location 'https://www.cs.cmu.edu/~enron/enron_mail_20150507.tar.gz' --output $archive
if ($LASTEXITCODE -ne 0) { throw 'Enron download failed' }
Get-FileHash -LiteralPath $archive -Algorithm SHA256
tar.exe -xzf $archive -C $stage.FullName
if ($LASTEXITCODE -ne 0) { throw 'Enron extraction failed' }
$maildir = Join-Path $stage.FullName 'maildir'
Get-ChildItem -LiteralPath $maildir -Recurse -File | Where-Object Name -NotLike '*.eml' |
    ForEach-Object { Rename-Item -LiteralPath $_.FullName -NewName ($_.Name + '.eml') }
python -m experiments.acquire_email_dataset --dataset enron --snapshot cmu-20150507-maildir-eml-v1 --source $maildir --source-uri https://www.cs.cmu.edu/~enron/ --release 20150507 --license-name 'CMU research distribution; see privacy notice' --license-uri https://www.cs.cmu.edu/~enron/
python -m experiments.ingest_email_dataset --dataset enron --snapshot cmu-20150507-maildir-eml-v1 --derived-version readiness-v1
```

Keep the archive hash with local acquisition notes and verify the materialized schema and date/identity coverage before analysis. Use a new derived version for each re-materialization. Canonical Enron outputs can themselves contain private information and belong in ignored local storage.

## Additional candidates

- Avocado offers organizational email from 279 accounts with XML metadata and extracted items. It is a candidate relational baseline pending both LDC agreements, schema review and scope validation. [LDC2015T03](https://catalog.ldc.upenn.edu/LDC2015T03)
- For receiver authentication trajectories and BEC, ATO, hijacking or benign migration episodes, seek approved organizational telemetry with timestamped gateway results, persistent pseudonymous identities, independently recorded events, and pre/post recording coverage. No public source reviewed here establishes that combination.
- Cambridge and the two honeypot sources are candidates for campaign-level observation chronology. Audit collection coverage and origin before drawing conclusions about continuity.
