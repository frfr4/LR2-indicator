"""Execute only the timestamp-frozen adaptive MOTION_SUPPORTED candidate."""
from __future__ import annotations
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "v53/gaugefit"))
import train
from search import kernel, latent
sys.path.insert(0, str(REPO / "v54/gauge"))
from train_corrected import load_development
sys.path.insert(0, str(HERE))
import objectives
import supported_cost

protocol = json.loads((HERE / "adaptive-protocol.json").read_text())
assert train.sha(HERE / "protocol.json") == protocol["base_protocol_sha256"]
assert sys.argv[sys.argv.index("--name") + 1] == protocol["candidate"] == "MOTION_SUPPORTED"
if any(arg in sys.argv for arg in ("--extra", "--ridge", "--strength", "--kernel")):
    raise ValueError("No adaptive hyperparameter search is authorized by this protocol")
for name, expected in protocol["source_sha256"].items():
    assert train.sha(HERE / name) == expected
def load_checked(path):
    assert train.sha(path) == protocol["development_sha256"]
    return load_development(path)
train.load_development = load_checked
original_sources = train.sources
train.sources = lambda: [*original_sources(), HERE / "protocol.json", HERE / "adaptive-protocol.json",
                         Path(__file__), HERE / "objectives.py", HERE / "supported_cost.py",
                         HERE / "evaluation.py", REPO / "v54/gauge/train_corrected.py"]
original_fold = train.fit_fold
def fit_fold(d, design_pair, aux, group, fold, spec, record=None,
             kernel_mode="concat", strength=0.):
    current = d if spec.view == "none" else dict(d, F=objectives.costs(d, "MOTION_COST"))
    return original_fold(current, design_pair, aux, group, fold, spec, record, kernel_mode, strength)
train.fit_fold = fit_fold
original_learn = train.learn
def learn(z, weight, f, j, spec, pop, y, dev, ruler, aux, paired=None):
    if spec.view == "none":
        return original_learn(z, weight, f, j, spec, pop, y, dev, ruler, aux, paired)
    return supported_cost.learn(kernel, latent, z, weight, f, j, spec, pop, y, dev, ruler, aux, paired)
train.learn = learn
train.main()
