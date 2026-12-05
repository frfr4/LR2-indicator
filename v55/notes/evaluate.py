"""Audit saved fits without refitting; publish aggregates, not personal targets.

The exact 72-solve source is train_executed.py. train.py now adds fail-closed
contracts and the declared but originally omitted unknown-band group. This
script verifies all pre-existing outputs and computes the additional reports.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import numpy as np

import train as training
from contracts import finite_array,require_ids,require_family_folds,require_prediction_bundle

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
EPS=1.e-9
LAYOUTS=("1234567","7654321","1357246","6427531","1324657","7564231")
DEVICES=("keyboard","controller")
RATES=(.98,1.,1.02)
ZERO=("single_js_order","single_hs_order","single_jack","fixed_pair_chordjack","short_rehit_handoff")
POSITIVE=("jumpstream_2_1","handstream_3_1","wide_chords_2_3")
AMBIGUOUS=("paired_two_note_roll","cyclic_two_note_roll","paired_offset_singles",
           "js_split_near","js_split_offset","hs_split_near","hs_split_offset","hs_then_delay")
SYNTHETIC=set(ZERO+POSITIVE+AMBIGUOUS+("hs_then_blank","hs_then_singles","hs_then_jack","js_plus_scratch"))
QUALIA="3544024ea5deff997deb4ce2ce5dbfc2"
UNDER=("c2ac802983ea02860d72b154b95bb89f","f4e281917921e455059a2c17c9d3cfc7")


def sha(raw):return hashlib.sha256(raw).hexdigest()


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def read(path):return json.loads(path.read_text())


def jsonl(path):return [json.loads(x) for x in gzip.open(path,"rt")]


def maximum_error(a,b):
    if np.asarray(a).shape!=np.asarray(b).shape:raise ValueError("Replayed output shape differs")
    value=float(np.max(np.abs(np.asarray(a)-np.asarray(b))))
    if not np.isfinite(value) or value>EPS:raise ValueError("Saved prediction is not reproduced")
    return value


def displayed(raw):return np.floor(raw*100.+.5)/100.


def speed_report(index,values,base_field):
    differences=[];new_inversions=0
    for case,layout,device in itertools.product(sorted({x[0] for x in index}),LAYOUTS,DEVICES):
        for first,last in zip(RATES,RATES[1:]):
            a=index[case,layout,first,device];b=index[case,layout,last,device]
            delta=values[b]-values[a];differences.append(delta)
            old=index.rows[b][base_field]-index.rows[a][base_field]
            new_inversions+=int(delta < -EPS and old >= -EPS)
    return {"adjacent_condition_pairs":len(differences),"decreases":int(sum(d < -EPS for d in differences)),
            "new_inversions_vs_v54":new_inversions,"minimum_change":float(min(differences)),
            "maximum_change":float(max(differences))}


class MatrixIndex(dict):
    def __init__(self,rows):
        super().__init__({(r["case"],r["layout"],r["rate"],r["device"]):i for i,r in enumerate(rows)})
        self.rows=rows


def physical_report(matrix,index,raw):
    view=displayed(raw)
    def positions(cases):return [i for i,r in enumerate(matrix) if r["case"] in cases]
    zero=positions(ZERO);positive=positions(POSITIVE);ambiguous=positions(AMBIGUOUS)
    comparisons={}
    for label,before,after in (("scratch_only_addition","jumpstream_2_1",("js_plus_scratch",)),
                               ("separate_pure_suffix","hs_then_blank",("hs_then_singles","hs_then_jack"))):
        deltas=[];cent=[]
        for a,layout,rate,device in itertools.product(after,LAYOUTS,RATES,DEVICES):
            i=index[before,layout,rate,device];j=index[a,layout,rate,device]
            deltas.append(raw[j]-raw[i]);cent.append(view[j]-view[i])
        comparisons[label]={"pairs":len(deltas),"raw_changes_over_epsilon":int(sum(abs(x)>EPS for x in deltas)),
                            "raw_maximum_absolute_change":float(max(map(abs,deltas))),
                            "display_changes":int(sum(abs(x)>EPS for x in cent))}
    for r in matrix:r["baseline_notes_display"]=r["baseline"][0]
    out={"conditions":len(matrix),"pure_zero":{"conditions":len(zero),"nonzero":int((raw[zero]>EPS).sum()),
        "maximum_raw":float(raw[zero].max())},
        "canonical_positive":{"conditions":len(positive),"not_positive":int((raw[positive]<=EPS).sum()),
                              "minimum_raw":float(raw[positive].min())},
        "unresolved_patterns":{"conditions":len(ambiguous),"positive":int((raw[ambiguous]>EPS).sum()),
                               "not_a_negative_label_or_accuracy_test":True},
        **comparisons,"notes_speed_raw":speed_report(index,raw,"baseline_notes_raw"),
        "notes_speed_display":speed_report(index,view,"baseline_notes_display")}
    out["measured_motion_gates_passed"]=not(out["pure_zero"]["nonzero"] or out["canonical_positive"]["not_positive"]
        or any(comparisons[x]["raw_changes_over_epsilon"] for x in comparisons)
        or out["notes_speed_raw"]["new_inversions_vs_v54"] or out["notes_speed_display"]["new_inversions_vs_v54"])
    return out


def main(args):
    private=args.private.resolve();model_dir=private/"models"
    if private.is_relative_to(REPO):raise ValueError("Private evidence must remain outside Git")
    lock=read(HERE/"training-lock.json");evidence=read(HERE/"evidence.json");extraction=read(HERE/"extraction.json")
    if sha((HERE/"train_executed.py").read_bytes())!=lock["train_code_sha256"]:raise ValueError("Executed source lost")
    for name,expected in read(HERE/"lock.json")["files_sha256"].items():
        if sha((HERE/name).read_bytes())!=expected:raise ValueError("Frozen observation or protocol changed")
    if sha((private/"role-regression.json").read_bytes())!=lock["human_regression_private_sha256"]:raise ValueError("Role input changed")
    if sha((private/"clock-features.jsonl.gz").read_bytes())!=lock["features_sha256"]:raise ValueError("Fit feature input changed")
    for name,expected in (("clock-features",extraction["clock_features_raw_sha256"]),("matrix-features",extraction["matrix_features_raw_sha256"])):
        if sha(gzip.decompress((private/(name+".jsonl.gz")).read_bytes()))!=expected:raise ValueError("Extracted rows changed")
    data=read(private/"role-regression.json")["rows"];ids=np.array([r["md5"] for r in data])
    require_ids("role identities",ids,ids)
    features=training.pooled(jsonl(private/"clock-features.jsonl.gz"))
    if len(data)!=91 or len(features)!=2835:raise ValueError("Frozen role/clock denominator differs")
    x=finite_array("role features",[features[md] for md in ids],(91,60),nonnegative=True)
    base=finite_array("role baseline",[r["baseline"] for r in data],(91,8),nonnegative=True)
    primary=training.primary_mask(data);families=np.array([r["family"] for r in data])
    folds=require_family_folds(ids,families,[r["fold"] for r in data])
    if len(set(families))!=87:raise ValueError("Frozen family denominator differs")
    metadata={}
    for name in ("insane","satellite","stella"):
        path=args.gauge_private/"metadata"/(name+".json")
        if sha(path.read_bytes())!=evidence["source_metadata"][name+".json"]["sha256"]:raise ValueError("Stratum source changed")
        metadata[name]=read(path)
    groups=training.group_masks(data,metadata)
    base_report=training.evaluate(base,data,groups);_,base_hits=training.metrics(base,primary,families)
    original_base=read(HERE/"baseline-role-regression.json")["groups"]
    if any(base_report[g]!=m for g,m in original_base.items()):raise ValueError("Original baseline metric changed")
    catalogue_raw=gzip.decompress((REPO/"v54/results/charts-v54.tsv.gz").read_bytes())
    if sha(catalogue_raw)!=evidence["baseline_catalog_sha256"]:raise ValueError("Baseline catalogue changed")
    catalogue={r[0]:np.array(r[1:9],float) for line in catalogue_raw.decode().splitlines() if (r:=line.split("\t"))}
    cat_ids=np.array(sorted(catalogue));require_ids("catalogue identities",cat_ids,cat_ids)
    if len(cat_ids)!=2640:raise ValueError("Frozen catalogue denominator differs")
    all_x=finite_array("catalogue features",[features[md] for md in cat_ids],(2640,60),nonnegative=True)
    all_base=finite_array("catalogue baseline",[catalogue[md] for md in cat_ids],(2640,8),nonnegative=True)
    matrix=jsonl(private/"matrix-features.jsonl.gz");index=MatrixIndex(matrix)
    representatives={r["md5"] for r in read(HERE/"representatives.json")["originals"]}
    expected=set(itertools.product(representatives|SYNTHETIC,LAYOUTS,RATES,DEVICES))
    if len(matrix)!=1008 or set(index)!=expected:raise ValueError("Physical condition denominator differs")
    matrix_x=finite_array("physical features",[r["features"] for r in matrix],(1008,60),nonnegative=True)
    matrix_base=finite_array("native matrix scores",[r["baseline"] for r in matrix],(1008,8),nonnegative=True)
    for name in ("baseline_notes_raw","baseline_jack_raw"):
        finite_array(name,[r[name] for r in matrix],(1008,),nonnegative=True)
    # Native gauge outputs include finite negative values for these controls;
    # unlike nonnegative radar features, their existing unit has no zero floor.
    finite_array("native matrix lamps",[r["lamps"] for r in matrix],(1008,2))
    # Baseline native computation is repeated in the output for the two devices,
    # not independently measured twice; count only keyboard for native gates.
    jack_deltas=[];jack_cents=[]
    for case,layout in itertools.product(sorted(representatives|SYNTHETIC),LAYOUTS):
        for rate in RATES:
            a=matrix[index[case,layout,rate,"keyboard"]];b=matrix[index[case,layout,rate,"controller"]]
            if a["baseline"]!=b["baseline"] or a["baseline_jack_raw"]!=b["baseline_jack_raw"] or a["lamps"]!=b["lamps"]:
                raise ValueError("Duplicated native baseline disagrees between device feature rows")
        for first,last in zip(RATES,RATES[1:]):
            a=matrix[index[case,layout,first,"keyboard"]];b=matrix[index[case,layout,last,"keyboard"]]
            jack_deltas.append(b["baseline_jack_raw"]-a["baseline_jack_raw"])
            jack_cents.append(b["baseline"][3]-a["baseline"][3])
    recovery=jsonl(private/"recovery-features.jsonl.gz")
    recovery_keys=[(r["bpm"],r["layout"],r["rest_seconds"],r["prefix"],r["device"]) for r in recovery]
    if len(recovery)!=288 or len(set(recovery_keys))!=288:raise ValueError("Prefix denominator differs")
    recovery_without=finite_array("prefix without",[r["without"] for r in recovery],(288,60),nonnegative=True)
    recovery_with=finite_array("prefix with",[r["with"] for r in recovery],(288,60),nonnegative=True)
    baseline_prefix=finite_array("prefix baseline with",[r["baseline_with"] for r in recovery],(288,),nonnegative=True)-finite_array(
        "prefix baseline without",[r["baseline_without"] for r in recovery],(288,),nonnegative=True)
    direct_replay_error=0.;catalogue_replay_error=0.;settings_checked=0;rounds=[]
    under_index=np.array([int(np.flatnonzero(ids==md)[0]) for md in UNDER])
    if base_hits[under_index].any():raise ValueError("Frozen representative mismatch definition changed")
    prefix_report={"scope":"Post-fit structural diagnosis of frozen features, not a new fit or human label",
        "device_feature_comparisons":288,"native_baseline_comparisons":144,"native_helper_evaluations":216,
        "original_source":"v54 actual-second rest fixture; body clocks preserved, preceding single masks legitimately change its first transition",
        "baseline_by_actual_rest_seconds":{}}
    for rest in (.5,1.5,4.,16.):
        use=np.array([r["rest_seconds"]==rest and r["device"]=="keyboard" for r in recovery])
        values=baseline_prefix[use]
        prefix_report["baseline_by_actual_rest_seconds"][str(rest)]={"unique_native_pairs":int(use.sum()),
            "positive":int((values>EPS).sum()),"minimum_raw_change":float(values.min()),"maximum_raw_change":float(values.max())}
    for stage in ("R1","R2","R3","R4"):
        original=read(HERE/(stage+"-training.json"));selected=original["selected"];selected_values=None
        for setting in original["settings"]:
            key=setting["key"];model_path=model_dir/(key+".json");model=read(model_path)
            if sha(model_path.read_bytes())!=setting["model_sha256"]:raise ValueError("Saved coefficient changed")
            columns=np.asarray(model["columns"])
            if columns.ndim!=1 or columns.dtype.kind not in "iu" or len(set(columns.tolist()))!=len(columns) or np.any((columns<0)|(columns>=60)):
                raise ValueError("Model feature columns invalid")
            coef=finite_array("fitted coefficient",model["coefficient"],(len(columns),),nonnegative=True)
            if model["intercept"]!=0 or model["product_accepted"]:raise ValueError("Frozen model contract differs")
            with np.load(model_dir/(key+"-predictions.npz")) as bundle:
                require_prediction_bundle(bundle,ids)
                raw=x[:,columns]@coef
                direct_replay_error=max(direct_replay_error,maximum_error(raw,bundle["direct_raw"]))
                scores=training.predictions(base,raw)
                if not np.array_equal(scores,bundle["direct_scores"]):raise ValueError("Displayed direct replay changed")
                if not np.array_equal(training.predictions(base,bundle["oof_raw"]),bundle["oof_scores"]):raise ValueError("OOF rounding changed")
                for name,field in (("direct_scores","historical_direct"),("oof_scores","family_OOF_development")):
                    now=training.evaluate(bundle[name],data,groups)
                    if any(now[g]!=m for g,m in setting[field].items()):raise ValueError("Saved group metric is not reproduced")
                if key==selected:selected_values=(model,columns,coef,raw.copy(),scores.copy(),bundle["oof_scores"].copy())
            settings_checked+=1
        model,columns,coef,raw,scores,oof=selected_values
        _,hit=training.metrics(scores,primary,families)
        direct_report=training.evaluate(scores,data,groups);oof_report=training.evaluate(oof,data,groups)
        gate_failures=training.gates(base_report,direct_report,base_hits,hit)
        all_raw=all_x[:,columns]@coef
        with np.load(model_dir/(stage+"-catalogue.npz")) as bundle:
            require_prediction_bundle(bundle,cat_ids,catalogue=True)
            catalogue_replay_error=max(catalogue_replay_error,maximum_error(all_raw,bundle["notes_raw"]))
            if not np.array_equal(training.predictions(all_base,all_raw),bundle["scores"]):raise ValueError("Displayed catalogue replay changed")
        mraw=finite_array("matrix candidate NOTES",matrix_x[:,columns]@coef,(1008,),nonnegative=True)
        physical=physical_report(matrix,index,mraw)
        prefix_raw=(recovery_with[:,columns]@coef)-(recovery_without[:,columns]@coef)
        lost=(baseline_prefix>EPS)&(prefix_raw<=EPS)
        prefix={"conditions":288,"baseline_positive_conditions":int((baseline_prefix>EPS).sum()),
            "positive_baseline_but_candidate_nonpositive":int(lost.sum()),
            "candidate_negative_changes":int((prefix_raw < -EPS).sum()),
            "minimum_candidate_raw_change":float(prefix_raw.min()),"maximum_candidate_raw_change":float(prefix_raw.max()),
            "physical_prior_recovery_gate_passed":not lost.any(),"by_actual_rest_seconds":{}}
        for rest in (.5,1.5,4.,16.):
            use=np.array([r["rest_seconds"]==rest for r in recovery]);delta=prefix_raw[use]
            prefix["by_actual_rest_seconds"][str(rest)]={"conditions":int(use.sum()),
                "lost_positive_prior_response":int(lost[use].sum()),"minimum_raw_change":float(delta.min()),"maximum_raw_change":float(delta.max())}
        q=np.array([index[QUALIA,"1234567",1.,device] for device in DEVICES])
        qualia_raw=float(np.mean(mraw[q]));qualia_baseline=float(matrix_base[q[0],0])
        result={"round":stage,"selected":selected,"actual_fits":18,
            "two_underrepresented_examples":{"charts":2,"baseline_fixed":0,"candidate_fixed":int(hit[under_index].sum()),
                "scope":"historical primary ordering in selected full-91 fitted model; aggregate only, development examples"},
            "historical_direct":direct_report,"family_OOF_development":oof_report,
            "new_failures_among_baseline_89_matches":int((base_hits&~hit).sum()),
            "formerly_failed_now_fixed":int((~base_hits&hit).sum()),
            "historical_gate_failures_including_unknown":gate_failures,
            "unknown_stratum_gate_failures":[f for f in gate_failures if f.get("group")=="source_band_unknown"],
            "whole_timed_catalogue":{**original["full_timed_catalogue"],
                "other_seven_axes_scope":"copied unchanged offline columns, not a native candidate integration test",
                "lamps_scope":"no candidate gauge calculation or product change"},
            "Qualia_diagnostic":{"baseline_NOTES_display":qualia_baseline,"candidate_NOTES_raw":qualia_raw,
                "candidate_NOTES_display":float(displayed(qualia_raw)),"NOTES_display_change":float(displayed(qualia_raw)-qualia_baseline),
                "unchanged_DELAY_display":float(matrix_base[q[0],2]),"role_resolved":False,"absolute_score_target_available":False},
            "physical_matrix":physical,"prior_hand_recovery":prefix,
            "accepted":False,"reason":"historical whole/group/tail regressions and prior physical-recovery failure; no product integration performed"}
        rounds.append(result);save(HERE/(stage+"-evaluation.json"),result)
        np.savez_compressed(private/(stage+"-physical-predictions.npz"),matrix_raw=mraw,prefix_raw_change=prefix_raw)
        print(json.dumps({"round":stage,"representative_fixed":result["two_underrepresented_examples"]["candidate_fixed"],
            "new_historical_failures":result["new_failures_among_baseline_89_matches"],"Qualia":result["Qualia_diagnostic"],
            "physical":physical,"prefix":prefix},ensure_ascii=False),flush=True)
    ledger=read(HERE/"fit-ledger.json")
    if ledger["actual_fits"]!=72 or len(ledger["runs"])!=72:raise ValueError("Fit ledger denominator changed")
    count=Counter((r["round"],r["ridge"],r["held_family_fold"]) for r in ledger["runs"])
    expected={(stage,ridge,fold) for stage,ridge,fold in itertools.product(("R1","R2","R3","R4"),(.001,.01,.1),(-1,0,1,2,3,4))}
    if set(count)!=expected or any(v!=1 for v in count.values()):raise ValueError("Fit ledger repeats or misses a solver call")
    for r in ledger["runs"]:
        use=folds!=r["held_family_fold"] if r["held_family_fold"]>=0 else np.ones(91,bool)
        if r["training_charts"]!=int(use.sum()) or r["training_families"]!=len(set(families[use])):raise ValueError("Fit ledger boundary differs")
        finite_array("fit objective/time",[r["objective"],r["elapsed_seconds"]],(2,),nonnegative=True)
    validation={"schema":"v55-notes-postfit-contract-audit-1","checked_utc":datetime.now(timezone.utc).isoformat(),
        "executed_source":"train_executed.py","executed_source_sha256":lock["train_code_sha256"],
        "checked_entrypoint":"train.py","checked_entrypoint_sha256":sha((HERE/"train.py").read_bytes()),
        "contract_code_sha256":sha((HERE/"contracts.py").read_bytes()),"audit_code_sha256":sha(Path(__file__).read_bytes()),
        "original_training_lock_preserved":True,"checks_added_after_72_solves":True,"additional_fits":0,
        "fit_calls":72,"family_OOF_fits":60,"whole_regression_fits":12,"settings_checked":settings_checked,
        "feature_conditions_checked":5670+1008+2*288,"all_checked_arrays_finite":True,
        "role_identity_order_exact":91,"catalogue_identity_order_exact":2640,"confirmed_families":87,
        "family_folds_disjoint":True,"duplicate_fit_ledger_calls":0,
        "direct_raw_replay_maximum_absolute_difference":direct_replay_error,
        "catalogue_raw_replay_maximum_absolute_difference":catalogue_replay_error,
        "direct_and_catalogue_display_replay_exact":True,
        "OOF_scope":"stored values finite/shape/order/rounding/metrics checked; fold assignment and original call ledger checked; fold coefficients were not separately saved and 60 fits were not repeated",
        "unknown_source_band":{"charts":base_report["source_band_unknown"]["charts"],
            "definition":"complement of membership in any frozen insane/satellite/stella low-middle-high band",
            "in_original_all_group_and_fits":True,"missing_only_from_original_group_report":True,
            "baseline":base_report["source_band_unknown"],"models_predictions_selection_unchanged":True},
        "known_original_group_metrics_reproduced_exactly":True,"product_sources_changed":False}
    validation["audit_implementation_correction"]="First audit run rejected finite negative native gauge outputs under an overbroad nonnegative assertion; gauge contract corrected to finite shape only. No observations, fits, predictions, or gates were changed."
    save(HERE/"validation.json",validation);save(HERE/"recovery-evaluation.json",prefix_report)
    jack={"scope":"unchanged native v54 measurement; candidate has no JACK path",
        "native_chart_measurements":504,"unique_adjacent_speed_pairs":len(jack_deltas),
        "raw_decreases":sum(x < -EPS for x in jack_deltas),"display_decreases":sum(x < -EPS for x in jack_cents),
        "raw_minimum_change":float(min(jack_deltas)),"display_minimum_change":float(min(jack_cents)),
        "native_candidate_integration_performed":False}
    summary={"schema":"v55-notes-final-evaluation-1","actual_fits":72,"rounds":4,"settings":12,
        "selected":[r["selected"] for r in rounds],"product_changed":False,"adopted_candidates":0,
        "historical_role_regression":{"charts":91,"families":87,"baseline_winner_agreement":89,
            "historically_exposed":91,"unknown_play_conditions":91,"new_human_evaluations":0,"independent_accuracy_claim":False},
        "unknown_stratum":validation["unknown_source_band"],"baseline_jack_speed":jack,
        "physical_matrix":{"exact_originals":8,"synthetic_originals":20,"feature_conditions":1008,"native_measurements":504,
            "representatives_shared_with_archive":5,"representatives_only_fresh_native_matrix":3},
        "additional_prefix_diagnosis":{"native_helper_evaluations":216,"device_feature_comparisons":288,"fits":0},
        "whole_timed_catalogue_per_round":2640,"catalogue_other_axes_invariance_is_offline_copy":True,
        "round_results":[{"round":r["round"],"representatives_fixed_of_two":r["two_underrepresented_examples"]["candidate_fixed"],
            "historical_winner_agreement":r["historical_direct"]["all"]["winner_agreement"],
            "family_OOF_winner_agreement":r["family_OOF_development"]["all"]["winner_agreement"],
            "new_historical_failures":r["new_failures_among_baseline_89_matches"],
            "all_gate_failure_entries":len(r["historical_gate_failures_including_unknown"]),
            "unknown_gate_failure_entries":len(r["unknown_stratum_gate_failures"]),
            "Qualia_NOTES_display":r["Qualia_diagnostic"]["candidate_NOTES_display"],
            "physical_matrix_passed":r["physical_matrix"]["measured_motion_gates_passed"],
            "lost_prior_positive_conditions":r["prior_hand_recovery"]["positive_baseline_but_candidate_nonpositive"],
            "accepted":False} for r in rounds],
        "unexecuted":["new human gameplay/phrase review","new absolute NOTES calibration","native candidate product integration",
                      "candidate cache rebuild","new Windows build or release","outside808 target evaluation"],
        "limitations":["Historical chart-level primary labels do not determine absolute scores or every phrase/layout/device",
            "Qualia 2-to-2 and offset role semantics remain unresolved",
            "NOTES-only feature memory misses preceding non-NOTES physical fatigue",
            "microsecond source-time canonicalization with 1ms gap guard differs from other native observation time constants",
            "Feature bank observes original keyboard onsets, without dedicated LN-tail or offset grouping observations",
            "Ranking loss comparison coordinates remain the unchanged v54 skill score scale"]}
    save(HERE/"evaluation-summary.json",summary)
    print(json.dumps({"all_saved_outputs_validated":True,"unknown_charts":validation["unknown_source_band"]["charts"],
                      "baseline_jack_speed":jack,"summary":summary["round_results"]},ensure_ascii=False),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path);p.add_argument("gauge_private",type=Path)
    main(p.parse_args())
