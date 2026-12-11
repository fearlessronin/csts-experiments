import csv
from datetime import datetime, timezone

import polars as pl

from experiments.prepare_cdii_overlap_groups import duplicate_groups, eml_fingerprints, fingerprints
from experiments.validate_cdii_email_checkpoint import summarize_events, window_start


def test_enron_same_instant_counts_distinct_messages():
    stamp = datetime(2001, 1, 1, 2, 30, tzinfo=timezone.utc)
    later = datetime(2001, 1, 1, 3, 30, tzinfo=timezone.utc)
    frame = pl.DataFrame({"identity": ["a"] * 3, "message": ["x", "y", "z"],
                          "instant": [stamp, stamp, later]})
    profile, lengths = summarize_events(frame, "sender")
    assert profile["zero_time_adjacencies"] == 1
    assert profile["distinct_time_histories"] == 1
    assert profile["interarrival_seconds"]["max"] == 3600
    assert lengths.rows() == [(3, 1)]
    assert window_start(stamp, 3600).hour == 2
    assert window_start(stamp, 604800).weekday() == 0


def test_private_duplicate_groups_preserve_original_members(tmp_path):
    index = tmp_path / "index.csv"
    fixture = "one two three four five six seven eight nine ten eleven twelve {}"
    first, template = fingerprints(fixture.format(1))
    second, same_template = fingerprints(fixture.format(2))
    assert first != second and template == same_template
    with index.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["dataset", "source_file", "record_ordinal", "exact", "normalized", "template"])
        writer.writerows([["a", "one.csv", 0, first, first, template],
                          ["a", "one.csv", 1, first, first, template],
                          ["b", "two.csv", 0, first, first, template],
                          ["b", "two.csv", 1, second, second, template]])
    summary = {row["comparison"]: row for row in duplicate_groups(index, tmp_path)
               if row["dataset"] != "b"}
    assert summary["within_corpus_exact"]["record_memberships"] == 2
    assert summary["cross_corpus_normalized"]["record_memberships"] == 3
    assert summary["cross_corpus_template"]["record_memberships"] == 4

def test_mime_fingerprints_decode_body_without_attachment_text():
    raw = (
        b"Content-Type: multipart/mixed; boundary=test\r\n\r\n"
        b"--test\r\nContent-Type: text/plain\r\nContent-Transfer-Encoding: base64\r\n\r\nQUJD\r\n"
        b"--test\r\nContent-Type: text/plain\r\nContent-Disposition: attachment\r\n\r\nextra\r\n--test--\r\n"
    )
    assert eml_fingerprints(raw) == fingerprints("abc")

def test_phishing_pot_has_stable_sender_and_redacted_recipient(tmp_path):
    from experiments.cdii_ingestion import ingest_batches
    staging = tmp_path / "raw"
    staging.mkdir()
    for index in range(2):
        (staging / f"{index}.eml").write_bytes(
            f"From: sender@example.test\nTo: hidden@example.test\nMessage-ID: <{index}@example.test>\n\nFixture".encode())
    target = tmp_path / "canonical"
    ingest_batches("phishing_pot", "fixture", staging, target)
    edges = pl.read_parquet(target / "edges.parquet")
    assert edges.filter(pl.col("rel_type") == "SENT_BY")["dst_id"].n_unique() == 1
    assert edges.filter(pl.col("rel_type") == "SENT_TO").is_empty()
    entities = pl.read_parquet(target / "entities.parquet")
    assert entities.filter(pl.col("entity_type") == "Mailbox")["attrs_json"].unique().to_list() == [
        '{"address": "HASHED"}']

def test_phishing_pot_zip_streams_eml_only(tmp_path):
    import zipfile
    from experiments.cdii_ingestion import records

    archive = tmp_path / "fixture.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("email/a.eml", b"Subject: fixture\n\nMessage")
        handle.writestr("script.py", b"raise AssertionError")
    assert list(records("phishing_pot", archive)) == [
        ("email/a.eml", b"Subject: fixture\n\nMessage", {}, None)]
