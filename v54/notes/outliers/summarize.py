"""Summarize already measured outlier conditions; no additional native runs."""
import gzip
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(name):
    return json.loads((HERE/name).read_text())


def main():
    verification=load("verification.json")
    source=load("sources.json")
    clocks=load("clock-scores.json")
    measured={}
    for name in ("S","v54"):
        raw=gzip.decompress((HERE/(name+"-conditions.jsonl.gz")).read_bytes())
        if sha(raw)!=verification["artifacts"][name]["raw_sha256"]:
            raise ValueError("Native observations changed")
        measured[name]={(r["md5"],r["layout"],r["rate"]):r for line in raw.decode().splitlines()
                        if (r:=json.loads(line))}
    original_clock=[]
    for name in ("S","v54"):
        for row in source["charts"]:
            md=row["md5"]
            native=measured[name][md,"1234567",1.]
            stage="original" if name=="S" else "load"
            actual=[native["stages"][stage]["unrounded"],native["scores"][0],
                    native["jack_unrounded"],native["scores"][3]]
            expected=clocks[name][md]
            original_clock.append({"version":name,"md5":md,
                "notes_raw_delta":actual[0]-expected[0],
                "notes_display_delta":actual[1]-expected[1],
                "jack_raw_delta":actual[2]-expected[2],
                "jack_display_delta":actual[3]-expected[3],"exact":actual==expected})
    speed={}
    for name in ("S","v54"):
        pairs=[]
        for md in sorted(r["md5"] for r in source["charts"]):
            for layout in ("1234567","7654321","1357246","6427531","1324657","7564231"):
                rows=[measured[name][md,layout,rate] for rate in (.98,1.,1.02)]
                for a,b in zip(rows,rows[1:]):
                    stage="original" if name=="S" else "load"
                    values={"jack_effort":b["jack_effort"]-a["jack_effort"],
                            "jack_raw":b["jack_unrounded"]-a["jack_unrounded"],
                            "jack_display":b["scores"][3]-a["scores"][3],
                            "notes_raw":b["stages"][stage]["unrounded"]-a["stages"][stage]["unrounded"],
                            "notes_display":b["scores"][0]-a["scores"][0]}
                    pairs.append({"md5":md,"layout":layout,"rate_from":a["rate"],"rate_to":b["rate"],**values})
        speed[name]={"adjacent_pairs":len(pairs),"fields":{
            field:{"decreases":sum(r[field]<-1.e-10 for r in pairs),
                   "minimum_step":min(r[field] for r in pairs),
                   "maximum_step":max(r[field] for r in pairs)}
            for field in ("jack_effort","jack_raw","jack_display","notes_raw","notes_display")},
            "pairs":pairs}
    key=lambda r:(r["md5"],r["layout"],r["rate_from"],r["rate_to"])
    old={key(r):r for r in speed["S"]["pairs"]}
    largest_extra=max(speed["v54"]["pairs"],key=lambda r:r["notes_raw"]-old[key(r)]["notes_raw"])
    largest_extra={**largest_extra,"S_notes_raw_step":old[key(largest_extra)]["notes_raw"],
                   "additional_step":largest_extra["notes_raw"]-old[key(largest_extra)]["notes_raw"]}
    original_summary=[]
    for source_row in source["charts"]:
        r=measured["v54"][source_row["md5"],"1234567",1.]
        order=("original","assist","pressure","unit","load")
        stages=r["stages"]
        original_summary.append({"md5":source_row["md5"],"title":source_row["title"],
            "subtitle":source_row.get("subtitle",""),
            "display_stages":{name:stages[name]["display"] for name in order},
            "sequential_raw_steps":{b:stages[b]["unrounded"]-stages[a]["unrounded"]
                                    for a,b in zip(order,order[1:])},
            "pressure":[stages["original"]["pressure"],stages["load"]["pressure"]],
            "unit":[stages["original"]["unit"],stages["load"]["unit"]],
            "motor_unchanged":stages["original"]["motor"]==stages["load"]["motor"],
            "support":r["support"]})
    report={"schema":"v54-posthoc-outlier-summary-1","unique_charts":6,
            "native_conditions":216,"paired_conditions":108,"new_model_fits":0,
            "duplicate_priority_replays":len(load("priority-replays.json")["replays"]),
            "native_condition_executions_including_priority_replays":218,
            "new_human_evaluations":0,"posthoc_selection":True,
            "catalog_parity_all_eight_axes":verification["mismatches"]==[],
            "native_clock_raw_and_display_all_exact":all(r["exact"] for r in original_clock),
            "native_clock_values_compared":len(original_clock)*4,
            "native_clock_detail":original_clock,
            "original_Flow_and_unchanged_six_axes_and_lamps_all_exact":verification["mismatches"]==[],
            "original_Flow_coordinate_count":len(next(iter(measured["v54"].values()))["flow_original"]),
            "frozen_notes_sha256":verification["frozen_notes_sha256"],
            "production_header_unchanged":sha((HERE.parent/"notes_display.hpp").read_bytes())==verification["frozen_notes_sha256"],
            "speed":{name:{k:v for k,v in data.items() if k!="pairs"} for name,data in speed.items()},
            "largest_additional_absolute_speed_step":largest_extra,
            "originals":original_summary,
            "limits":["Selection was made after seeing score changes; these are regression fixtures.",
                      "Finite rate samples do not prove mathematical continuity or all-chart monotonicity.",
                      "Sequential feature substitutions are order dependent.",
                      "The unchanged Unit coefficients receive a new attributed profile; the increased Stomachache score has no new human validation."]}
    (HERE/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    (HERE/"speed-display.json").write_text(json.dumps(speed,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("native_clock_detail","originals","limits")},ensure_ascii=False,indent=2))
    if not report["production_header_unchanged"] or not report["native_clock_raw_and_display_all_exact"]:
        raise ValueError("Frozen production input or raw clock parity failed")


if __name__=="__main__":
    main()
