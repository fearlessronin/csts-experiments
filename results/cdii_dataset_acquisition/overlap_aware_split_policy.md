# Overlap-aware evaluation splits

Keep the frozen publisher records and their original labels. Derive split assignments separately. The private group manifests are under `data/staged/cdii-acquisition/duplicate-groups/`. They identify records by dataset, publisher file, and zero-based ordinal in the reader's documented order. Never publish the individual record locators or fingerprints.

## Group construction

- Within each EML corpus, group identical source bytes. Within each CSV corpus, group identical literal message bodies. Labels and source metadata remain available for separate audits.
- Across available corpora, group nonempty bodies after case folding and whitespace normalization. For EML, decode non-attachment plain-text and HTML MIME parts and concatenate them in MIME order. HTML remains literal text.
- Flag shared templates after replacing URLs, email addresses, and standalone numbers. Require at least 13 tokens and at least two distinct normalized texts sharing a template. Record these as candidates because the normalization may group unrelated messages.
- Compare MIME and CSV text conservatively. Literal HTML and alternative representations can reduce recall. Archived attachments and remote content are excluded.

## Evaluation assignment

1. Use each connected component of exact groups as the assignment unit. Use a fixed seed, sorted group keys, and a versioned split manifest.
2. Review label disagreement within groups before assigning components to evaluation. Record how ambiguous groups were handled.
3. For cross-source transfer, hold out the intended target source. Exclude source-training components that intersect it. Run a sensitivity analysis that also groups candidate templates and record the resulting coverage.
4. Assign temporal train, validation, and test ranges using strict timestamps when supported. Keep complete identity histories or overlapping components together when needed for the estimand, and record boundary exclusions. Empty windows have unknown recording coverage.
5. Measure class and origin distribution after assignment. Use corpus membership and human or model origin for auditing or defining held-out groups. Keep them out of the predictor inputs for this checkpoint.

## Reproduction

```powershell
python -m experiments.prepare_cdii_overlap_groups --snapshot-root "<prior checkout>" --report-dir data/staged/cdii-overlap --include-enron
```

The six-corpus audit adds Phishing Pot from the verified pinned ZIP. Reuse the private five-corpus fingerprint index with `--base-index <ignored index> --phishing-pot <frozen ZIP>`. Six-corpus group files are written separately in the ignored `duplicate-groups-six` directory. Label disagreements across Phishing Pot and the CSV corpora are unavailable because the honeypot release provides corpus membership rather than comparable per-message ground truth.

The previous acquisition measurements and methods remain accessible at commit `78e7a45ad8af802e20dd7596d43b1fa5b664d721`.
