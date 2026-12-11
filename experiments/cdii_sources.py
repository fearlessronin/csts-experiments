"""Publisher endpoints and checksums reviewed for the CD-II portfolio."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    publisher: str
    endpoint: str
    release: str
    license: str
    filename: str = ""
    size: int = 0
    md5: str = ""
    gate: str = ""


SOURCES = {
    "epvme": Source("https://github.com/sunknighteric/EPVME-Dataset",
                    "https://api.github.com/repos/sunknighteric/EPVME-Dataset", "git-f559178d-20260903", "GPL-3.0"),
    "major": Source("https://huggingface.co/datasets/zefang-liu/phishing-email-dataset",
                    "https://huggingface.co/api/datasets/zefang-liu/phishing-email-dataset",
                    "hf-34085a0-20260903", "LGPL-3.0"),
    "enron": Source("https://www.cs.cmu.edu/~enron/",
                    "https://www.cs.cmu.edu/~enron/enron_mail_20150507.tar.gz",
                    "cmu-20150507", "CMU research distribution and privacy notice",
                    "enron_mail_20150507.tar.gz", 443254787),
    "phishing_merged_2025": Source("https://zenodo.org/records/17314806",
                    "https://zenodo.org/records/17314806/files/Merged_Dataset.csv?download=1",
                    "zenodo-17314806-v2", "CC BY 4.0 publisher metadata",
                    "Merged_Dataset.csv", 391009420, "a692ca69ffd7dbc9df991292035d29a9"),
    "llm_phishing_2026": Source("https://zenodo.org/records/20250116",
                    "https://zenodo.org/records/20250116/files/cross-model-phishing.zip?download=1",
                    "zenodo-20250116-v1", "CC BY 4.0 data, defensive academic use",
                    "cross-model-phishing.zip", 7283980, "7bd6097768e0f44e433a153a77b374f5"),
    "phishing_pot": Source("https://github.com/rf-peixoto/phishing_pot",
                    "https://codeload.github.com/rf-peixoto/phishing_pot/zip/78be141545ed9e56eefb857808ac78e83eb81b81",
                    "78be141545ed9e56eefb857808ac78e83eb81b81", "CC BY-NC 4.0",
                    "phishing-pot.zip", gate="LICENSE_CONFIRMATION_REQUIRED"),
    "sting9": Source("https://sting9.org/research/api-docs",
                    "https://api.github.com/repos/sting9-research/dataset/git/trees/22f0f0f6d84ceefc2fa6d42510591f0f916d18e8",
                    "22f0f0f6d84ceefc2fa6d42510591f0f916d18e8", "ODC-BY-NC with clarifications",
                    gate="AUTHORIZATION_REQUIRED"),
}
for identifier in ("cambridge_phishing", "cambridge_spam", "cambridge_abusix"):
    SOURCES[identifier] = Source("https://www.cambridgecybercrime.uk/datasets.html",
                                 "https://www.cambridgecybercrime.uk/process.html",
                                 "", "Provider agreement", gate="AUTHORIZATION_REQUIRED")
