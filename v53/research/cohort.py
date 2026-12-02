"""Verified inputs and a fixed family split for the v53 attribution study."""
import csv
import gzip
import hashlib
import re
import unicodedata
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import numpy as np

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "v53/recovery/data"
AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")
PRIMARY = (0, 1, 2, 3, 4, 6)


def lines(name):
    with gzip.open(DATA / (name + ".gz"), "rt", encoding="utf-8-sig") as reader:
        return reader.read().splitlines()


def keyed(rows):
    result = {}
    for row in rows:
        key, *values = row.split("\t")
        if key in result:
            raise ValueError(f"duplicate key {key}")
        result[key] = values
    return result


def verify():
    for line in (DATA / "SHA256SUMS.txt").read_text().splitlines():
        checksum, name = line.split(None, 1)
        if hashlib.sha256((DATA / name).read_bytes()).hexdigest() != checksum:
            raise ValueError(f"recovery checksum mismatch for {name}")


def archive_rows(suffix):
    with ZipFile(REPO / "OpenLR2_SelectRadar_Addon.zip") as archive:
        name, = [n for n in archive.namelist() if n.endswith("/" + suffix)]
        return keyed(archive.read(name).decode("utf-8-sig").splitlines())


def title_keys(title):
    title = unicodedata.normalize("NFKC", title).casefold().strip()
    # Include the original v52 family token AND a punctuation/difficulty-insensitive alias.
    prefix = re.split(r"\[|\(|～|\s[-~]", title)[0].strip() or title
    broad = re.split(r"[【「『]|\s+(?:another|insane|lunatic|hyper|mania[cx]?|ex(?:tra)?|hard|mx)\b", prefix)[0]
    compact = "".join(c for c in broad if c.isalnum())
    return {token for token in (prefix, compact) if token}


def families(keys, titles, reference):
    parents = {k: k for k in keys}
    aliases = {}
    unnamed = set()

    def root(k):
        while parents[k] != k:
            parents[k] = parents[parents[k]]
            k = parents[k]
        return k

    legacy = archive_rows("personal-titles.tsv")
    for k in keys:
        tokens = title_keys(titles[k][0]) | title_keys(legacy.get(k, [""])[0])
        if not tokens:
            unnamed.add(k)
        for token in sorted(tokens):
            a, b = sorted((root(k), root(aliases.setdefault(token, k))))
            parents[b] = a

    family = [root(k) for k in keys]
    former_test = {root(k) for k, row in reference.items() if row["group"] == "held-out"}
    former_reference = {root(k) for k in reference}
    controls = {root(k) for k in keyed(lines("radar-v53-source/v51/screens.tsv"))}
    split = []
    for k, f in zip(keys, family):
        if f in former_test or f in controls or k in unnamed:
            split.append("reserved")
        elif f not in former_reference and int(hashlib.sha256(("v53/pattern/" + f).encode()).hexdigest()[:8], 16) % 5 == 0:
            split.append("holdout")
        else:
            split.append("development")
    assert len(set(zip(family, split))) == len(set(family))
    assert not former_reference.intersection(f for f, s in zip(family, split) if s == "holdout")
    return np.array(family), np.array(split)


class Cohort:
    def __init__(self):
        verify()
        catalog = keyed(lines("radar-v53-source/v52/charts-v52.tsv"))
        motion = keyed(lines("motions.tsv"))
        titles = keyed(lines("original-titles.tsv"))
        assert len(catalog) == 6238 and catalog.keys() == motion.keys() == titles.keys()
        self.keys = sorted(catalog)
        self.titles = [titles[k][0] for k in self.keys]
        self.base = np.array([catalog[k] for k in self.keys], dtype=float)
        self.motion = np.array([motion[k] for k in self.keys], dtype=float)
        assert self.base.shape == (6238, 13) and self.motion.shape == (6238, 365)
        assert np.isfinite(self.base).all() and np.isfinite(self.motion).all()
        ref = csv.DictReader(lines("radar-v53-source/v52/validation.tsv"), delimiter="\t")
        self.reference = {r["md5"]: r for r in ref}
        self.family, self.split = families(self.keys, titles, self.reference)
        labels = {k: set() for k in self.keys}
        for line in lines("v53-primary-membership/primary.tsv"):
            k, axis, _ = line.split("\t")
            if k in labels:
                labels[k].add(axis.upper())
        for name, path in (("CHORD", "radar-v53-source/v51/screens.tsv"),
                           ("SCRATCH", "v53-primary-membership/scramble.tsv")):
            for k in labels.keys() & keyed(lines(path)).keys():
                labels[k].add(name)
        self.labels = [labels[k] for k in self.keys]


if __name__ == "__main__":
    c = Cohort()
    manifest = "".join(f"{k}\t{f}\t{s}\n" for k, f, s in zip(c.keys, c.family, c.split))
    print(Counter(c.split), len(set(c.family)), hashlib.sha256(manifest.encode()).hexdigest())
