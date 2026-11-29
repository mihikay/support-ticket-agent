"""Download, verify, clean and split the Bitext dataset.

The split is done by *normalized ticket text*, not by row. Bitext has 2,237 repeated
instructions, and many more that differ only by a typo-free placeholder, so a plain random
split would put the same ticket in train and test and inflate accuracy.
"""

import hashlib
import re

import httpx
import numpy as np
import pandas as pd

from . import config

NUM_PLACEHOLDERS = {"Order Number", "Invoice Number", "Refund Amount", "Money Amount"}


def download(force: bool = False) -> None:
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    if config.RAW_CSV.exists() and not force:
        verify()
        return
    with httpx.stream("GET", config.DATASET_URL, follow_redirects=True, timeout=120) as r:
        r.raise_for_status()
        with open(config.RAW_CSV, "wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)
    verify()


def verify() -> None:
    digest = hashlib.sha256(config.RAW_CSV.read_bytes()).hexdigest()
    if digest != config.DATASET_SHA256:
        raise RuntimeError(f"Checksum mismatch: got {digest}, expected {config.DATASET_SHA256}")


def normalize(text: str) -> str:
    """Make Bitext's {{placeholders}} look like what real tickets contain.

    Bitext writes "cancel order {{Order Number}}"; a real customer writes "cancel order 40213".
    Both become "cancel order <num>" so the model learns the same thing from each.
    """

    def repl(m):
        return " <num> " if m.group(1).strip() in NUM_PLACEHOLDERS else " <ent> "

    text = re.sub(r"\{\{([^}]+)\}\}", repl, text)
    text = re.sub(r"[#$€£]?\d[\d,.\-]*", " <num> ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def group_key(text: str) -> str:
    return re.sub(r"[^a-z<> ]", "", normalize(text)).strip()


def load() -> pd.DataFrame:
    df = pd.read_csv(config.RAW_CSV)
    df["text"] = df["instruction"].map(normalize)
    df["group"] = df["instruction"].map(group_key)
    return df


def split(df: pd.DataFrame, val: float = 0.15, test: float = 0.15) -> pd.DataFrame:
    """Assign every group to exactly one of train / val / test."""
    groups = np.array(sorted(df["group"].unique()), dtype=object)
    rng = np.random.default_rng(config.SEED)
    rng.shuffle(groups)
    n = len(groups)
    n_test, n_val = int(n * test), int(n * val)
    which = {}
    for g in groups[:n_test]:
        which[g] = "test"
    for g in groups[n_test:n_test + n_val]:
        which[g] = "val"
    for g in groups[n_test + n_val:]:
        which[g] = "train"
    out = df.copy()
    out["split"] = out["group"].map(which)
    return out


def prepare() -> pd.DataFrame:
    download()
    df = split(load())
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(config.PROCESSED_DIR / "bitext_split.csv", index=False)
    return df


def load_split() -> pd.DataFrame:
    path = config.PROCESSED_DIR / "bitext_split.csv"
    if not path.exists():
        return prepare()
    return pd.read_csv(path)

