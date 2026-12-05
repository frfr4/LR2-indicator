"""Freeze historical role-regression evidence and eight checksum originals.

Individual user annotations and source-registration labels remain private.
No candidate predictions or fitting are performed by this program.
"""
import argparse
import base64
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import urllib.request

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
AXES=("NOTES","TECH","DELAY","JACK","CHORD","SCRATCH")
COLUMNS=(0,1,2,3,4,6)
QUALIA="3544024ea5deff997deb4ce2ce5dbfc2"
UNDER=("c2ac802983ea02860d72b154b95bb89f","f4e281917921e455059a2c17c9d3cfc7")
CONTROL=("1feb50f44a553fb7bec345e2667ecd86","58814f1e2da1612b57376c8493b7116b",
         "5cd695e773e6760949cb4588a2e6b408","5ed23b440a64ad64c606faf2b0a7047d",
         "88d0011ca533b42d785ff3b305340206")
API="https://bms-score-viewer-backend.sayakaisbaka.workers.dev/bms/score/get?md5="


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()
    if path.exists() and path.read_bytes()!=raw:
        raise ValueError("Frozen file differs: "+str(path))
    path.write_bytes(raw)


def main(args):
    private=args.private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Private evidence must remain outside the repository")
    private.mkdir(parents=True,exist_ok=True)
    label_path=REPO/"v53/field/upper/results/judgments.tsv"
    raw_labels=label_path.read_bytes()
    (private/"historical-user-roles.tsv").write_bytes(raw_labels)
    source=list(csv.DictReader(io.StringIO(raw_labels.decode()),delimiter="\t"))
    raw_catalog=gzip.decompress((REPO/"v54/results/charts-v54.tsv.gz").read_bytes())
    catalog={r[0]:list(map(float,r[1:9])) for line in raw_catalog.decode().splitlines()
             if (r:=line.split("\t"))}
    cross_path=args.gauge_private/"family-audit/confirmed-families.json"
    cross={r["md5"]:r for r in json.loads(cross_path.read_text())["crosswalk"]}
    rows=[]
    omitted=Counter()
    for record in source:
        md=record["md5"]
        if not record["primary"]:
            omitted["no_explicit_primary"]+=1
            continue
        if md not in catalog:
            omitted["not_in_v54_timed_catalog"]+=1
            continue
        primary=record["primary"].replace("+",",").split(",")
        if not set(primary)<=set(AXES):
            raise ValueError("Historical primary axis vocabulary changed")
        family=cross[md]["family"]
        row={"md5":md,"family":family,
             "fold":int(sha(("v55/notes/family/"+family).encode())[:8],16)%5,
             "primary":primary,"secondary":record["secondary"].replace("+",",").split(",") if record["secondary"] else [],
             "memo":record["memo"],"id":record["id"],"baseline":catalog[md],
             "historical_exposure":"previous user-judgment regression; individual prior-fit use unknown",
             "annotation_conditions":{"device":None,"layout":None,"rate":None,"judge":None},
             "source_kind":"historical user chart-level primary/secondary relation"}
        rows.append(row)
    if len(rows)!=91:
        raise ValueError("Expected the same 91 historical timed primary-role records")
    write(private/"role-regression.json",{"source_sha256":sha(raw_labels),"rows":rows})
    hits=[]
    for row in rows:
        value=row["baseline"]
        winner=AXES[max(range(6),key=lambda i:value[COLUMNS[i]])]
        hits.append(winner in row["primary"])
    if sum(hits)!=89:
        raise ValueError("The deployed v54 role regression changed")
    bymd={r["md5"]:r for r in rows}
    if any("NOTES" not in bymd[md]["primary"] for md in UNDER):
        raise ValueError("The frozen under-represented examples lack their stated evidence")
    paths=private/"charts"
    paths.mkdir(exist_ok=True)
    selected=(QUALIA,*UNDER,*CONTROL)
    def restore(md):
        path=paths/(md+".bms")
        reused=args.previous_originals/(md+".bms")
        if path.exists():raw=path.read_bytes()
        elif reused.exists():raw=reused.read_bytes()
        else:
            request=urllib.request.Request(API+md,headers={"User-Agent":"OpenLR2 v55 source-verified role research"})
            with urllib.request.urlopen(request,timeout=30) as response:
                data=response.read(16_000_001)
            if len(data)>16_000_000:raise ValueError("Oversized original")
            raw=base64.b64decode(json.loads(data)["data"],validate=True)
        if hashlib.md5(raw).hexdigest()!=md:raise ValueError("Original MD5 mismatch")
        path.write_bytes(raw)
        try:text=raw.decode("utf-8-sig")
        except UnicodeDecodeError:text=raw.decode("cp932",errors="replace")
        title={}
        for line in text.splitlines():
            parts=line.strip().split(None,1)
            if len(parts)==2 and parts[0].upper() in ("#TITLE","#SUBTITLE","#ARTIST"):
                title[parts[0][1:].lower()]=parts[1]
        return {"md5":md,"sha256":sha(raw),"bytes":len(raw),"source":API+md,**title}
    with ThreadPoolExecutor(max_workers=3) as pool:
        originals=list(pool.map(restore,selected))
    write(HERE/"representatives.json",{"schema":"v55-notes-originals-1","originals":originals,
          "selection_count_by_evidence":{"historical_user_primary_underrepresentation":2,
              "known_user_Qualia_role_concern":1,"previous_original_motion_contrasts_not_proven_errors":5},
          "individual_user_labels_published":False,"selection_uses_v54_change_outliers":False})
    private_selection=[]
    for row in originals:
        md=row["md5"]
        reason="known Qualia concern; no numerical target" if md==QUALIA else (
            "explicit historical NOTES primary below another skill axis" if md in UNDER else
            "preservation of real 7-key JS/HS/variable-grip/sequential context; not an error label")
        private_selection.append(dict(row,reason=reason,family=cross.get(md,{}).get("family",md),
                                      annotation=bymd.get(md)))
    write(private/"representatives.json",{"charts":private_selection})
    clocks=args.gauge_private/"prepared/clocks"
    clock_ids={line.split(None,1)[0] for line in clocks.read_text().splitlines()}
    if not {r["md5"] for r in rows}<=clock_ids:
        raise ValueError("A historical role-regression original clock is missing")
    source_metadata={}
    for name in ("code_stream.current.json","delay_joy.current.json","delay_wrench.json",
                 "insane.json","satellite.json","stella.json"):
        path=args.gauge_private/"metadata"/name
        raw=path.read_bytes()
        source_metadata[name]={"sha256":sha(raw),"rows":len(json.loads(raw)),
            "meaning":"source evidence only; not chart/phrase exclusivity or negative labels"}
    report={"schema":"v55-notes-frozen-evidence-1","baseline_commit":"adc7813da9da20f7093082669356e5b90628e61f",
        "baseline_catalog_sha256":sha(raw_catalog),"baseline_timed_charts":len(catalog),
        "source_user_annotation_sha256":sha(raw_labels),"source_annotation_rows":len(source),
        "role_regression_charts":len(rows),"role_regression_families":len({r["family"] for r in rows}),
        "single_primary":sum(len(r["primary"])==1 for r in rows),
        "multiple_primary":sum(len(r["primary"])>1 for r in rows),"omitted":dict(omitted),
        "primary_memberships":dict(Counter(p for r in rows for p in r["primary"])),
        "baseline_historical_regression_winner_agreement":sum(hits),
        "historically_evaluated_charts":len(rows),"individual_past_fit_membership_unknown":len(rows),
        "annotation_condition_unknown_counts":{k:len(rows) for k in ("device","layout","rate","judge")},
        "family_crosswalk_sha256":sha(cross_path.read_bytes()),
        "fold_rule":"first 8 hex SHA256(v55/notes/family/ + confirmed_family) modulo 5",
        "fold_family_counts":dict(sorted(Counter(r["fold"] for r in {r["family"]:r for r in rows}.values()).items())),
        "clock_sha256":sha(clocks.read_bytes()),"available_original_clocks":len(clock_ids),
        "new_exact_originals":len(originals),"source_metadata":source_metadata,
        "unavailable_previous_private_notesroles":{
            "old_863_original_manifest":True,"old_features_and_split":True,
            "old_18_AI_review_records_and_key":True},
        "old_106_confirm_charts_already_evaluated":True,
        "human_chart_primary_is_not_absolute_score_target":True,
        "human_chart_primary_is_not_copied_to_phrases_or_devices":True,
        "new_human_evaluations":0,"candidate_fits":0,"candidate_predictions":0}
    write(HERE/"evidence.json",report)
    print(json.dumps({k:report[k] for k in ("role_regression_charts","role_regression_families","single_primary","multiple_primary","baseline_historical_regression_winner_agreement","new_exact_originals","candidate_fits")},indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("gauge_private",type=Path)
    p.add_argument("previous_originals",type=Path)
    main(p.parse_args())
