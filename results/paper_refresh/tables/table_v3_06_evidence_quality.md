# table_v3_06_evidence_quality

- Source: `results/tables/table_email_authentication.csv`
- Placement: `table`
- Validation: exact source values checked by `python -m experiments.generate_paper_tables --verify-only`

Authentication recovery is conservative: 39 additional results are recovered, raw evidence is preserved, and zero ambiguous results become assertions. Timestamp quality is derived metadata and never rewrites source time.
