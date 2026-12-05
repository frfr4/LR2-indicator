"""Lock source-derived neutral candidates and unchanged full-cohort gates."""
import argparse
from dataclasses import asdict
from datetime import datetime,timezone,timedelta
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
sys.path.insert(0,str(REPO / "v54/gauge"))
from train_corrected import load_development
from fit_s import MODEL,BLEND
sys.path.insert(0,str(HERE))
from evaluation import masks,measure,denominators
import features

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+"\n")

def main(args):
    target=HERE / "protocol.json"
    if target.exists():raise ValueError("Protocol is already frozen")
    d=load_development(args.previous / "dataset-corrected/development.npz")
    evidence=json.loads((REPO / "v56/motion/evidence.json").read_text())
    assert evidence["native_profile_maximum_archive_difference"]<1e-9
    assert not evidence["JACK"]["raw_failures"] and not evidence["JACK"]["display_failures"]
    assert features.STRENGTH==MODEL.scale
    metrics={};counts={};baseline=[]
    for split in (0,1):
        path=REPO / f"v54/gauge/corrected-results/S_split{split}.json"
        report=json.loads(path.read_text());oof=args.previous / "fits-corrected" / report["digest"] / "oof.npz"
        assert sha(oof)==report["prediction_sha256"]
        with np.load(oof,allow_pickle=False) as b:
            pred=b["pred"];assert np.array_equal(b["md"],d["md"])
        fixed=masks(d["Y"],pred)
        metrics[str(split)]=measure(pred,d["md"],d["Y"],d["md"],d["family"],fixed)
        counts[str(split)]=denominators(fixed,d["family"])
        baseline.append(dict(split=split,report_sha256=sha(path),prediction_sha256=sha(oof)))
    models=("S","FP_CONTROL","RETURN_GRIP","HAND_SKEW","PERSIST_RECOVERY","MOTION_ALL")
    sources=[HERE/name for name in ("features.py","fixed_price.py","run.py","evaluation.py", "freeze.py")]
    sources += [REPO/name for name in ("v56/protocol.md","v56/baseline.json","v56/motion/source.cpp",
        "v56/motion/run.py","v56/motion/evidence.json","v54/gauge/train_corrected.py",
        "v53/gaugefit/train.py","v53/fingering/search.py","v53/fingering/training.py",
        "v53/fingering/fit_s.py","v53/fingering/select_s.py","v53/balance/fit_r.py","v53/tempo/fit_gauge.py")]
    value=dict(schema="v56-neutral-motion-fixed-price-protocol-1",
        locked_KST=datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        candidate_fits_before_lock=0,prefit_commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=REPO,text=True).strip(),
        common_protocol_sha256=sha(REPO / "v56/protocol.md"),
        product="v54; existing S lamps; no product adoption from development alone",
        development_sha256=sha(args.previous / "dataset-corrected/development.npz"),
        charts=2023,families=1394,reference_targets=[987,977],gap_targets=977,
        original_baseline_sources=baseline,frozen_denominators=counts,
        labels="Unchanged legacy CONDITIONAL lamp anchors and matching fold-only BEST auxiliary targets. They are not newly validated neutral-motion or LN truth. No seed target, new labels, per-song fitting weights, exclusions or numeric directions.",
        LN_scope="The three motion seeds have zero effective LN heads. No LN-specific feature/boost/target. Legacy full-cohort LN mechanics and LN accuracy remain unvalidated; no claim of LN improvement from lamp residuals.",
        seeds=[dict(md5=r["md5"],title=r["title"],sha256=r["original_sha256"]) for r in evidence["seeds"]],
        seed_evidence_sha256=sha(REPO / "v56/motion/evidence.json"),
        seed_hypotheses={
            "RETURN_GRIP":"Sweet has no <=100ms same-lane returns yet substantial same-count/time layout changes in finger separation and chord pressure; preserve device and layout variation beyond aggregated Effort.",
            "HAND_SKEW":"volcanic's controller wheel concurrency and layout-dependent skew differ from keyboard while original timing/head counts stay fixed; preserve device-specific concentration.",
            "PERSIST_RECOVERY":"volcanic and compressed eyes have similar fourth-moment Effort but very different mean/peak persistence; compressed eyes' few late heads do not repay the preceding burst under nominal-gain ending measures.",
            "MOTION_ALL":"Test the prespecified combination of the three observed mechanisms, with equal total feature-group energy and no result-dependent strength change."},
        representation="Retain existing163 neutral inputs. New groups use only existing neutral hand profiles:6layouts×2devices×6moments×10actions. Take per-device mean/std across layouts of log1p values; gauges choose original S relevant temporal moments. Phase group uses signed log contrasts toFourth. No new standalone Rate channel; Effort retains its inherited Rate/Endurance content, Skew derives hand rates. This is not a claim of density-free features.",
        new_group_strength=features.STRENGTH,strength_provenance="Exact active fit_s.MODEL.scale=.55, not search.Spec's .65 default. Combined splits squared input energy equally across three groups.",
        feature_dimensions={name:[features.design(d,j,name)[0].shape[1] for j in (0,1)] for name in models},
        optimizer=dict(spec=asdict(MODEL),existing_blend=list(BLEND),R_share=.2,S_share=.8,
            fixed_price="Reproduce originalS per trainfold; keep its exact3×2/3 cost matrix, including recovery price, forFP_CONTROL and allmotioncandidates. Fit onlyneutral kernel coefficients with same4IRLS/regularization/auxiliary rules.",
            control="FP_CONTROL has original163 inputs and frozenprices. Its refit may differ from originaljoint-priceIRLS; reportit separately. Candidate adoptionbaseline remainsoriginalS. Newfeatures are also compared withFP_CONTROL to isolate representation changes.",
            no_tuning="No grid, newstrength/ridge/kernel search, extraTOTAL cost terms, linkchange, cap, outputsorting or newscoreblend. OriginalR/S assembly retained unchanged; blends are not counted asfits."),
        models=list(models),initial_candidate_order=list(models[2:]),
        split_policy="Same two fivefold family splits asv54/v55. Allvariant/layout/device/speed measurements stayinonechartrow; samefamily nevercrosses train/validation. Means/scales/centers use trainingfoldonly.",
        gate="Exact copied v55/evaluation.py: eachsplit all/bandMAE,p90,max, baselineunder/overMAE, strictlamp andpairedstrict hits cannotworsen. epsilon1e-9 arithmetic only. Emptybandsunverified. No averagesmaskfailures.",
        causal_guard=dict(controls=["adc8062565ea3b203d5953d86c637d1d","90709c02ee7092b30907df62ed3bed40"],
            comparison="Each control×EASY/HARD×split independently: zero-cost assembled OOF lamp value must not rise vs matched originalS OOF zero-cost value.",
            epsilon=1e-9,checks_per_candidate=8,
            private="Perchartpredictionsprivate; publishcounts/maxpositivechange only. These are OOFneutraldiagnostics, not deployedproductvalidation.",
            adoption="Finalfullfit/native comparisonvsdeployedS onthetwooriginals stillrequired ifdevelopmentpasses; do notinfer it fromOOF.",
            model_TOTAL_invariance="Newneutral features depend onnativeTOTAL-invariant hands; costs/rules unchanged. Source5originals×12profilepairs and neutralbasis verifiedexact beforefit.",
            JACK="Gauge-only learning changes noJACK code. Fresh3original×6layouts×3speeds raw/display baseline36adjacentchecks allpass; finalproductintegration required beforeadoption."),
        planned_lamp_fits=dict(S_reproduction=20,R_reproduction=20,fixed_price_control=20,initial_motion_candidates=80,
            adaptive_motion_candidate_minimum=20,total_minimum=160),
        adaptive="Afterinitialfourcompare, freeze an additionalmechanism/conditioninghypothesis from concrete failures beforeits20fits. Keep initialsource/protocolimmutable.",
        independence="Repeateddevelopment/candidate-selectionmaterialonly, notindependenthumanaccuracy; outside808 remainsclosed.",
        source_sha256={str(p.relative_to(REPO)):sha(p) for p in sources})
    dump(target,value);dump(HERE / "baseline-metrics.json",dict(metrics=metrics,new_fits=0,protocol_sha256=sha(target)))
    print(json.dumps(dict(protocol_sha256=sha(target),feature_dimensions=value["feature_dimensions"],candidate_fits=0)))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("previous",type=Path);main(p.parse_args())
