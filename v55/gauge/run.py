"""Execute one prespecified v55 family-fold fit; original R remains unchanged."""
from __future__ import annotations
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "v53/gaugefit"))
import train
sys.path.insert(0, str(REPO / "v54/gauge"))
from train_corrected import load_development
sys.path.insert(0, str(HERE))
import objectives

PROTOCOL = json.loads((HERE / "protocol.json").read_text())
MODE = sys.argv[sys.argv.index("--name") + 1]
if MODE not in {"S", *[row["name"] for row in PROTOCOL["candidates"]]}:
    raise ValueError("Candidate was not frozen before fitting")
if "--extra" in sys.argv or "--ridge" in sys.argv or "--strength" in sys.argv or "--kernel" in sys.argv:
    raise ValueError("The protocol does not permit a hyperparameter search")

original_load = load_development
def load_checked(path):
    if train.sha(path) != PROTOCOL["development_sha256"]:
        raise ValueError("Frozen development input changed")
    return original_load(path)
train.load_development = load_checked
original_sources = train.sources
train.sources = lambda: [*original_sources(), HERE / "protocol.json", Path(__file__),
                         HERE / "objectives.py", HERE / "evaluation.py",
                         REPO / "v54/gauge/train_corrected.py"]

original_fold = train.fit_fold
def fit_fold(d, design_pair, aux, group, fold, spec, record=None,
             kernel_mode="concat", strength=0.):
    # R's model is a frozen shared comparator and must never receive candidate
    # cost columns, even while training a candidate S component.
    current = d
    if spec.view != "none" and MODE != "S":
        current = dict(d, F=objectives.costs(d, MODE))
    return original_fold(current, design_pair, aux, group, fold, spec, record, kernel_mode, strength)
train.fit_fold = fit_fold

original_learn, original_infer = train.learn, train.infer
if MODE in ("RECOVERY_LINK", "MARGIN_LINK"):
    from search import kernel
    def learn(z, weight, f, j, spec, pop, y, dev, ruler, aux, paired=None):
        if spec.view == "none":
            return original_learn(z, weight, f, j, spec, pop, y, dev, ruler, aux, paired)
        return objectives.learn_link(original_learn, kernel, z, weight, f, j, spec, pop, y, dev, ruler, aux, paired)
    def infer(z, f, model, spec):
        if spec.view == "none":
            return original_infer(z, f, model, spec)
        return objectives.infer_link(original_infer, kernel, z, f, model, spec)
    train.learn, train.infer = learn, infer

train.main()
