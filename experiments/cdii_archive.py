"""Bounded, data-only extraction of publisher archives."""
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat
import tarfile
import zipfile
import gzip

MAX_EXPANSION = 12 * 1024**3
MAX_MEMBER = 64 * 1024**2
MAX_MEMBERS = 1_000_000


def safe_member(name):
    parts = PurePosixPath(name).parts
    if (not parts or name.startswith("/") or "\\" in name or ":" in name or "\x00" in name
            or any(part in {".", ".."} or part.endswith((" ", "."))
                   or PureWindowsPath(part).is_reserved() for part in parts)):
        raise ValueError("unsafe archive path")
    return Path(*parts)


def extract_data(archive_path, destination, kind):
    destination.mkdir(parents=True, exist_ok=False)
    names = set()
    size = count = 0

    def write(name, declared, stream, selected, *, maildir=False):
        nonlocal size, count
        # CMU names messages "1.", "2.", etc. Append the staging
        # suffix before validating the Windows destination.
        path = safe_member(name + ".eml" if maildir else name)
        count += 1
        size += declared
        if count > MAX_MEMBERS or size > MAX_EXPANSION or declared > MAX_MEMBER:
            raise ValueError("archive limits exceeded")
        if not selected:
            return
        key = str(path).casefold()
        if key in names:
            raise ValueError("duplicate archive destination")
        names.add(key)
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with stream() as source, target.open("xb") as output:
            shutil.copyfileobj(source, output)
        if target.stat().st_size != declared:
            raise ValueError("archive member length mismatch")

    if kind == "enron":
        with tarfile.open(archive_path, "r|gz") as archive:
            for member in archive:
                if member.isdir():
                    safe_member(member.name)
                    continue
                if not member.isfile():
                    raise ValueError("archive contains a link or special file")
                write(member.name, member.size, lambda: archive.extractfile(member),
                      member.name.startswith("maildir/"), maildir=True)
        # Drain gzip to validate its trailer and CRC, even after the tar end marker.
        with gzip.open(archive_path, "rb") as stream:
            expanded = 0
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                expanded += len(block)
                if expanded > MAX_EXPANSION:
                    raise ValueError("gzip expansion limit exceeded")
    else:
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.infolist():
                safe_member(member.filename)
                mode = (member.external_attr >> 16) & 0o170000
                if mode not in (0, stat.S_IFDIR, stat.S_IFREG):
                    raise ValueError("archive contains a link or special file")
                if member.is_dir():
                    continue
                selected = (member.filename.startswith("data/") and member.filename.endswith(".csv")
                            if kind == "llm_phishing_2026" else
                            member.filename.endswith((".eml", "/LICENSE", "/DATASET_CARD.md")))
                write(member.filename, member.file_size, lambda: archive.open(member), selected)
            if archive.testzip() is not None:
                raise ValueError("ZIP integrity check failed")
    if not names:
        raise ValueError("archive has no expected data files")
    return len(names)
