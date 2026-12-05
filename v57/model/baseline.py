"""Freeze direct v54 comparisons for fixed 91, expanded 97, and 47 positives."""
import argparse
import gzip
import json
from pathlib import Path
import numpy as np
from prepare import save_once,sha
from metrics import AXES,SIX,metric,groups,evaluate,specialist_state

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
PRIOR=np.array([.98739999999999994,.014999999999999999,.98739999999999994,.014999999999999999,
                .97655187470600424,.010758519096271176,.015880892960641331,.0083606991009495014])


def main(args):
    private=args.private.resolve()
    if private.is_relative_to(REPO):raise ValueError("Keep model inputs private")
    inputs=json.loads((private/"inputs.json").read_text());secondary=json.loads((private/"secondary-inputs.json").read_text())
    native={r["id"]:r for line in gzip.open(private/"basis.jsonl.gz","rt") if (r:=json.loads(line))}
    old_catalog={x[0]:list(map(float,x[1:9])) for line in gzip.decompress((REPO/"v53/fingering/results/charts-v53s.tsv.gz").read_bytes()).decode().splitlines() if (x:=line.split("\t"))}
    expanded={}
    for r in secondary["historical97"]+inputs["specialists47"]:
        md=r["md5"];base=np.array(old_catalog[md]);base[list(SIX)]=native[md]["native_display_six"]
        expanded[md]=base.tolist()
    metadata={name:json.loads((args.metadata/(name+".json")).read_text()) for name in ("insane","satellite","stella")}
    rows91=inputs["roles91"];rows97=secondary["historical97"]
    base91=np.array([r["baseline"] for r in rows91]);base97=np.array([expanded[r["md5"]] for r in rows97])
    specs=np.array([expanded[r["md5"]] for r in inputs["specialists47"]])
    state=specialist_state(specs)
    native91=np.array([expanded[r["md5"]] for r in rows91])
    data={"prior_coefficients":PRIOR.tolist(),"historical144_native_six_plus_archived_stamina_soflan":expanded,
          "input_sha256":sha(private/"inputs.json"),"secondary_input_sha256":sha(private/"secondary-inputs.json"),
          "native_basis_sha256":sha(private/"basis.jsonl.gz"),
          "metadata_sha256":{k:sha(args.metadata/(k+".json")) for k in metadata}}
    save_once(private/"baseline.json",data)
    report={"schema":"v57-model-baseline-1","baseline_product":"v54/S","training91_catalogue":evaluate(base91,rows91,groups(rows91,metadata)),
            "historical97_native_clock":evaluate(base97,rows97,groups(rows97,metadata)),
            "specialist47_native_clock":{"charts":47,**{k:int(v.sum()) for k,v in state.items()}},
            "current91_native_six_vs_catalogue_mismatch_counts":{AXES[j]:int((np.abs(native91[:,j]-base91[:,j])>1.e-9).sum()) for j in SIX},
            "extended_97_47_are_known_regression_not_independent_holdout":True,
            "unchanged_STAMINA_SOFLAN_for_extra10":"archived S columns; no whole-BMS reconstruction claim",
            "role_comparison_axes":[AXES[j] for j in SIX],"role_denominator":91,"catalogue_denominator":2640,
            "all_fit_inputs_sha256":sha(private/"baseline.json"),"prior_coefficients":PRIOR.tolist(),
            "explicitly_unknown_absolute_radar_truth":True,"candidate_fits":0}
    save_once(HERE/"baseline.json",report)
    print(json.dumps({"current91":report["training91_catalogue"]["all"],"expanded97":report["historical97_native_clock"]["all"],
                      "specialist47":report["specialist47_native_clock"]},indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("metadata",type=Path);main(p.parse_args())
