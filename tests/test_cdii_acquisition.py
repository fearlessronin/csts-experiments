from dataclasses import replace
import hashlib
import io
import tarfile
import zipfile

import pytest

from csts.domains.email.catalog import DATASETS
from experiments.acquire_cdii_email_portfolio import download, verify_download
from experiments.cdii_archive import extract_data, safe_member
from experiments.cdii_ingestion import ingest_batches, profile, records, text_overlap
from experiments.cdii_sources import SOURCES


def test_catalog_and_authorization():
    assert set(SOURCES) == set(DATASETS)
    assert SOURCES["sting9"].gate == "AUTHORIZATION_REQUIRED"
    assert SOURCES["phishing_pot"].gate == "LICENSE_CONFIRMATION_REQUIRED"


def test_overlap_counts_exact_and_template_matches(tmp_path):
    first, second = tmp_path / "first.csv", tmp_path / "second.csv"
    template = "This is a long common body of text with a changing value {} in it"
    first.write_text("body\nshared\n" + template.format(123), encoding="utf-8")
    second.write_text("body\nSHARED\n" + template.format(456), encoding="utf-8")
    report, = text_overlap({"first": [first], "second": [second]})
    assert report["exact_normalized_text_overlap"] == 1
    assert report["near_duplicate_template_candidates"] == 1


def test_checksum_size_and_resume_without_network(tmp_path):
    payload = b"body,label\nfixture,0\n"
    source = replace(SOURCES["phishing_merged_2025"], size=len(payload),
                     md5=hashlib.md5(payload, usedforsecurity=False).hexdigest())
    part = tmp_path / "Merged_Dataset.csv.part"
    part.write_bytes(payload[:-1])
    with pytest.raises(ValueError, match="partial"):
        verify_download(part, source)
    part.write_bytes(payload[:-1] + b"x")
    with pytest.raises(ValueError, match="MD5"):
        verify_download(part, source)
    part.write_bytes(payload)
    result, transferred = download(source, tmp_path, resume=True)
    assert result.read_bytes() == payload and transferred == 0
    assert download(source, tmp_path, resume=True) == (result, 0)


@pytest.mark.parametrize("name", ["../a", "/absolute", "C:/absolute", "mail/CON.eml", "mail\\..\\x"])
def test_unsafe_archive_paths(name):
    with pytest.raises(ValueError, match="unsafe"):
        safe_member(name)


def test_archive_skips_code_and_keeps_csv(tmp_path):
    archive = tmp_path / "data.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("code/sample.py", "raise AssertionError")
        handle.writestr("data/human_corpus_sampled.csv", "body,label\nhello,phishing\n")
    dest = tmp_path / "extracted"
    assert extract_data(archive, dest, "llm_phishing_2026") == 1
    assert not (dest / "code").exists()
    ingest_batches("llm_phishing_2026", "fixture", dest, tmp_path / "canonical", batch_size=1)
    output = profile(tmp_path / "canonical")
    assert output["canonical_messages"] == 1
    assert output["strict_eligible_messages"] == 0
    assert output["referential_integrity"] == "PASS"
    with pytest.raises(FileExistsError):
        ingest_batches("llm_phishing_2026", "fixture", dest, tmp_path / "canonical")


def test_enron_trailing_period_and_link_rejection(tmp_path):
    source = tmp_path / "mail.tar.gz"
    with tarfile.open(source, "w:gz") as archive:
        data = b"fixture"
        member = tarfile.TarInfo("maildir/folder/1.")
        member.size = len(data)
        archive.addfile(member, io.BytesIO(data))
    dest = tmp_path / "mail"
    assert extract_data(source, dest, "enron") == 1
    assert (dest / "maildir/folder/1..eml").read_bytes() == b"fixture"
    record, raw, _, _ = next(records("enron", source))
    assert record == "maildir/folder/1..eml" and raw == b"fixture"
    with tarfile.open(source, "w:gz") as archive:
        member = tarfile.TarInfo("maildir/link")
        member.type = tarfile.SYMTYPE
        member.linkname = "../elsewhere"
        archive.addfile(member)
    with pytest.raises(ValueError, match="link"):
        extract_data(source, tmp_path / "blocked", "enron")


def test_failed_download_keeps_partial(tmp_path, monkeypatch):
    from subprocess import CompletedProcess
    import experiments.acquire_cdii_email_portfolio as portfolio

    calls = []
    def fail(command, **options):
        calls.append(command)
        return CompletedProcess(command, 28)

    monkeypatch.setattr(portfolio.subprocess, "run", fail)
    partial = tmp_path / "Merged_Dataset.csv.part"
    partial.write_bytes(b"body,label\n")
    with pytest.raises(OSError, match="curl exit 28"):
        download(SOURCES["phishing_merged_2025"], tmp_path, resume=True)
    assert "--continue-at" in calls[0]
    assert partial.is_file() and not (tmp_path / "Merged_Dataset.csv").exists()
