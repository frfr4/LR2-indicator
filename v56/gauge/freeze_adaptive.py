"""Freeze one adaptive representation after the four prespecified failures."""
from datetime import datetime,timezone,timedelta
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
sys.path.insert(0,str(REPO / "v54/gauge"))
from train_corrected import load_development
from search import design as old_design
from fit_s import MODEL
sys.path.insert(0,str(HERE))
import adaptive_features

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+"\n")

def main(args):
    target=HERE / "adaptive-protocol.json"
    if target.exists():raise ValueError("Adaptive protocol already frozen")
    source=[]; failures={}
    for name in ("RETURN_GRIP","HAND_SKEW","PERSIST_RECOVERY","MOTION_ALL"):
        reports=[json.loads((HERE / "results" / f"{name}_split{s}.json").read_text()) for s in (0,1)]
        assert all(not r["adoption_gate_passed"] for r in reports)
        failures[name]=dict(failed_metric_conditions=sum(len(r["development_gate"]["failures"]) for r in reports),
            causal_raises=sum(r["causal_controls"]["raises"] for r in reports),
            mean_MAE={g:float(np.mean([r["metrics"][g]["all"]["mae"] for r in reports])) for g in ("easy","hard","gap")})
        source.extend(HERE / "results" / f"{name}_split{s}.json" for s in (0,1))
    geometry=[]
    for split in (0,1):
        report=json.loads((HERE / "results" / f"MOTION_ALL_split{split}.json").read_text())
        for fold in range(5):
            checkpoint=args.private / "fits" / report["digest"] / f"fold_{fold}.npz"
            with np.load(checkpoint,allow_pickle=False) as a:
                for gauge in (0,1):
                    centers=a[f"S_{gauge}_center"]
                    rng=np.random.default_rng(56000+100*split+10*fold+gauge)
                    pair=rng.integers(0,len(centers),(2,1024)); delta=(centers[pair[0]]-centers[pair[1]])**2
                    old=delta[:,:163].sum(1); hand=delta[:,73:115].sum(1); new=delta[:,163:].sum(1)
                    geometry.append(dict(split=split,fold=fold,gauge=gauge,training_center_pairs=1024,
                        extra_to_existing_hand_mean_squared_distance=float(new.mean()/hand.mean()),
                        extra_to_entire_existing_mean_squared_distance=float(new.mean()/old.mean()),
                        hand_extra_pair_distance_correlation=float(np.corrcoef(hand,new)[0,1]),
                        checkpoint_sha256=sha(checkpoint)))
    d=load_development(args.dataset / "development.npz")
    order=[]
    for j in (0,1):
        z,w=old_design(d,j,MODEL)
        assert np.array_equal(z,d["X"][j]) and np.array_equal(w,d["S_input_weight"][j])
        adapted, aw=adaptive_features.design(d,j,np.ones(len(d["md"]),bool))
        assert adapted.shape==(2023,301)
        assert np.array_equal(adapted[:,:73],z[:,:73]) and np.array_equal(adapted[:,-48:],z[:,115:])
        assert np.isclose(np.sum(aw[73:-48]**2),np.sum(w[73:115]**2))
        order.append(dict(gauge=j,S_design_exact=True,old_hand_columns=[73,115],sequence_columns=[115,163],
            old_hand_squared_weight=float(np.sum(w[73:115]**2)),new_hand_squared_weight=float(np.sum(aw[73:-48]**2)),
            old_dimensions=163,new_dimensions=301))
    diagnosis=dict(schema="v56-adaptive-hand-representation-diagnosis-1",initial_results=failures,
        training_only_geometry=geometry,block_identity=order,
        interpretation="All four additions failed whole gates and causal controls. Adding a second hand group contributes81.5..88.2% of oldhand pairdistance and12.9..15.7% of entireold pairdistance on fixed training-center pairs. Correlation.543..717 is partial overlap, not exact duplicate features. This motivates testing replacement at matched group energy; it does not prove a causal explanation of every prediction error.",
        truth_policy="No targets/control labels used in geometricdiagnostic or pairselection. Initial repeateddevelopment results motivate this adaptive candidate; not independent validation.",
        source_reports_sha256={p.name:sha(p) for p in source},new_fits=0,outside808_opened=False)
    dump(HERE / "adaptive-diagnosis.json",diagnosis)
    protocol=dict(schema="v56-adaptive-neutral-hand-protocol-1",model="HAND_REPLACEMENT",
        locked_KST=datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),candidate_fits_before_lock=0,
        initial_protocol_sha256=sha(HERE / "protocol.json"),diagnosis_sha256=sha(HERE / "adaptive-diagnosis.json"),
        feature_source="v56/gauge/adaptive_features.py",feature_source_sha256=sha(HERE / "adaptive_features.py"),
        freezer_source_sha256=sha(Path(__file__)),
        hypothesis="New motion view may need to replace old hand projection instead of adding another hand-sensitive block to the kernel. Preserve absolute base73 and sequence48 information and original hand squaredweight. This tests representation conditioning, not a manual prediction blend.",
        change="X[:73] + RETURN_GRIP60 + HAND_SKEW48 + PERSIST_RECOVERY72 + X[115:163] =301. New180 columns share originalhand .55 squaredenergy equally across3groups. No newstrength/otherhyperparameter.",
        unchanged="Full2023/1394/twofamilyOOFs, legacyconditionaltargets, R prior, frozenSfoldprices, originalS adoptionbaseline, allwhole/band/tail/strictandcausalguards, sourceTOTAL/JACK conditions.",
        planned_lamp_fits=20,source_statistics="All fit means/scales/centers remain trainfoldonly. Feature mapping has no fitted preprocessingparameters, labelinputs, identity exceptions or density targets.")
    dump(target,protocol)
    print(json.dumps(dict(model=protocol["model"],protocol_sha256=sha(target),dimensions=301,new_fits=0)))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("dataset",type=Path);p.add_argument("private",type=Path);main(p.parse_args())
