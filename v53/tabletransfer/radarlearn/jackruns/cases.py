"""실제 원본의 레인 재타, 동반 그립, 동시 축 너비, 짧은 레인 교대의 측정 및 보호패널 집계."""
import argparse
import bisect
import csv
import hashlib
import io
import itertools
import json
import statistics
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
V53 = HERE.parents[2]
IDS = (12, 14, 16, 18, 22, 23, 25)
BINS = ("2", "3", "4", "5+")
AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")


def read(path, delimiter="\t"):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def median(data):
    return statistics.median(data) if data else None


def fraction(numerator, denominator):
    return numerator / denominator if denominator else None


def run_bin(n):
    return str(n) if n < 5 else "5+"


def chart_path(private, md5):
    for folder in ("tabletransfer/charts", "identifiability-sources/charts", "identifiability-sources/external"):
        p = private / folder / (md5 + ".bms")
        if p.is_file():
            if hashlib.md5(p.read_bytes()).hexdigest() != md5:
                raise ValueError(f"원본 MD5 오류 {md5}")
            return p
    raise FileNotFoundError(md5)


def frames(events, path):
    data = json.loads(subprocess.check_output([events, path]))
    if data["md5"] != path.stem or data["mode"] != 7:
        raise ValueError("다른 차분 또는 모드")
    active = [(t, heads & 127) for t, heads, *_ in data["edges"] if heads & 127]
    times, masks = zip(*active)
    if any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("시계 순서")
    return times, masks, [row[0] for row in data["edges"] if row[1]]


def row_at(times, t):
    pos = bisect.bisect_left(times, t)
    k = min(range(max(0, pos-1), min(len(times), pos+1)), key=lambda j: abs(t-times[j]))
    if abs(t-times[k]) > 1e-6:
        raise ValueError(f"원본 시각 불일치 {t=}, {times[k]=}")
    return k


def chains(exe, path, times, masks):
    output = subprocess.check_output([exe, "--detail", path], text=True)
    by_lane = defaultdict(list)
    geometry = {}
    for r in csv.DictReader(io.StringIO(output), delimiter="\t"):
        if r["md5"] != path.stem:
            raise ValueError("detail의 다른 MD5")
        lane = int(r["lane"])
        a, b = row_at(times, float(r["start_s"])), row_at(times, float(r["end_s"]))
        if a >= b or masks[a] != int(r["prev_mask"]) or masks[b] != int(r["mask"]):
            raise ValueError("원본 건반/시각과 체인 불일치")
        if not ((masks[a] & masks[b]) & (1 << (lane-1))):
            raise ValueError("재타 레인 불일치")
        by_lane[lane].append((a, b, int(r["step"]), int(r["run_hits"])))
        geometry[lane,a,b] = (float(r["kb_samehand"]),float(r["pad_samehand"]),int(r["cyclic"]))
    runs, strict = [], []
    for lane, entries in by_lane.items():
        seq = []
        for a, b, step, hits in sorted(entries):
            if step == 1:
                if seq:
                    raise ValueError("서로 다른 체인이 겹칩니다")
                seq = [a]
            if not seq or len(seq) != step or seq[-1] != a:
                raise ValueError("공통 체인 연결 오류")
            seq.append(b)
            if hits < len(seq):
                raise ValueError("타수 불일치")
            if len(seq) == hits:
                runs.append((lane, tuple(seq)))
                seq = []
        if seq:
            raise ValueError("불완전한 체인")
    for lane, seq in runs:
        for _, group in itertools.groupby(enumerate(seq), key=lambda pair: pair[1]-pair[0]):
            piece = tuple(row for _, row in group)
            if len(piece) >= 2:
                strict.append((lane, piece))
    return runs, strict, geometry


def record(times, masks, all_heads, lane, seq):
    edges = list(zip(seq, seq[1:]))
    gaps = [(times[b]-times[a])*1000 for a,b in edges]
    start=seq[0]
    prev=next((j for j in range(start-1,-1,-1) if masks[j]&(1<<(lane-1))),None)
    i=bisect.bisect_left(all_heads,times[start])-1
    persistent=127
    for j in seq:
        persistent &= masks[j]
    return {"lane":lane, "persistent_lanes":[k+1 for k in range(7) if persistent&(1<<k)],
            "min_chord_keys":min(masks[j].bit_count() for j in seq),
            "max_chord_keys":max(masks[j].bit_count() for j in seq),
            "prior_same_lane_head_ms":(times[start]-times[prev])*1000 if prev is not None else None,
            "prior_any_key_or_scratch_head_ms":(times[start]-all_heads[i])*1000 if i>=0 else None, "hits":len(seq), "start_s":times[seq[0]], "end_s":times[seq[-1]],
            "median_ms":median(gaps), "min_ms":min(gaps), "max_ms":max(gaps),
            "grip_changed":sum(masks[a] != masks[b] for a,b in edges),
            "grip_at_either_end":sum((masks[a] | masks[b]).bit_count() >= 2 for a,b in edges),
            "intervening_key_rows":sum(b-a-1 for a,b in edges)}


def inventory(runs, times, masks, geometry):
    groups = defaultdict(list)
    for lane, seq in runs:
        groups[run_bin(len(seq))].append((lane, seq))
    summary = {}
    for key in BINS:
        rs = groups[key]
        edges = [(a,b) for _,seq in rs for a,b in zip(seq,seq[1:])]
        dts = [(times[b]-times[a])*1000 for a,b in edges]
        hand = [geometry[lane,a,b] for lane,seq in rs for a,b in zip(seq,seq[1:])]
        summary[key] = {"runs":len(rs), "steps":len(edges), "median_step_ms":median(dts),
                        "min_step_ms":min(dts, default=None), "max_step_ms":max(dts, default=None),
                        "steps_ge_500ms":sum(x>=500-1e-7 for x in dts),
                        "hz_fourth_sum":sum((1000/x)**4 for x in dts),
                        "noncyclic_hz_fourth_sum":sum((1000/x)**4 for x,(_,_,cyc) in zip(dts,hand) if not cyc),
                        "keyboard_samehand_mean":fraction(sum(x for x,_,_ in hand),len(hand)),
                        "controller_samehand_mean":fraction(sum(y for _,y,_ in hand),len(hand)),
                        "cyclic_steps_in_common_chain":sum(c for _,_,c in hand),
                        "changed_steps":sum(masks[a] != masks[b] for a,b in edges),
                        "companion_steps":sum((masks[a] | masks[b]).bit_count() >= 2 for a,b in edges),
                        "with_intermediate_key_row":sum(b > a+1 for a,b in edges)}
    # 같은 끝 행의 여러 축 중 직전 재입력 시각까지 같은 경우만 묶는다.
    same_edge = Counter()
    end_lanes = Counter()
    for lane,seq in runs:
        for a,b in zip(seq,seq[1:]):
            same_edge[a,b] += 1
            end_lanes[b] += 1
    n = sum(end_lanes.values())
    widths = lambda c: {str(k):v for k,v in sorted(Counter(c.values()).items())}
    if n != sum(same_edge.values()) or any(v > 7 for v in end_lanes.values()):
        raise ValueError("동시 재타 폭")
    cuts = [times[0] + q*(times[-1]-times[0])/4 for q in range(1,4)]
    quarters = [dict(steps_2_3=0,steps_4plus=0,key_heads=0) for _ in range(4)]
    for t,mask in zip(times,masks):
        quarters[bisect.bisect_right(cuts,t)]["key_heads"] += mask.bit_count()
    for _,seq in runs:
        for b in seq[1:]:
            quarters[bisect.bisect_right(cuts,times[b])]["steps_2_3" if len(seq)<4 else "steps_4plus"] += 1
    energy = sum(g["hz_fourth_sum"] for g in summary.values())
    return {"bins":summary, "elapsed_time_quarters":quarters,
            "long_fraction_of_hz_fourth":fraction(summary["4"]["hz_fourth_sum"]+summary["5+"]["hz_fourth_sum"],energy), "long_step_fraction":fraction(summary["4"]["steps"]+summary["5+"]["steps"], n),
            "steps":n, "same_start_and_end_rows_by_number_of_lanes":widths(same_edge),
            "same_end_rows_by_number_of_lanes":widths(end_lanes)}


def short_blocks(runs, times, masks, regular=False):
    # 각 블록의 모든 행에서 공통으로 남는 레인은 정확히 하나. 다른 손가락의 반주는 허용.
    unique = []
    for lane, seq in runs:
        if len(seq) not in (2,3):
            continue
        common = 127
        for j in seq:
            common &= masks[j]
        if common == (1 << (lane-1)):
            unique.append((lane, seq))
    by_start = defaultdict(list)
    for i,(_,seq) in enumerate(unique):
        by_start[seq[0]].append(i)
    best = {}
    for i in sorted(range(len(unique)), key=lambda i: unique[i][1][0], reverse=True):
        lane, seq = unique[i]
        opts = []
        for j in by_start[seq[-1]+1]:
            lane2, nxt = unique[j]
            if lane2 == lane:
                continue
            if regular:
                step_times = [times[b]-times[a] for a,b in zip((*seq,*nxt),(*seq,*nxt)[1:])]
                if max(step_times) > 1.10 * min(step_times) + 1e-8:
                    continue
            sizes = [(times[z[-1]]-times[z[0]])/(len(z)-1) for z in (seq,nxt)]
            if times[nxt[0]]-times[seq[-1]] <= 1.25*max(sizes) + 1e-8:
                opts.append(best[j])
        tail = max(opts, key=lambda s:(len(s), -unique[s[-1]][1][-1], tuple(-j for j in s)), default=())
        best[i] = (i, *tail)
    # 최장 사슬 및 실제로 겹치지 않는 3블록 구절 수(최소 확인 수).
    full = sorted((s for s in best.values() if len(s)>=3),
                  key=lambda s:(-len(s),unique[s[0]][1][0],unique[s[0]][0]))
    triples = sorted((s[:3] for s in full),key=lambda s:(unique[s[-1]][1][-1],unique[s[0]][1][0]))
    n, last = 0, -1
    for s in triples:
        if unique[s[0]][1][0] > last:
            n += 1
            last = unique[s[-1]][1][-1]
    return n, [[unique[i] for i in s] for s in full]


def projected_short(runs, times, masks):
    """두 대상 레인의 발음 순서가 보존된 2/3타의 등간격 3블록. 반주의 건반행을 건너뛸 수 있다."""
    member = {(lane,a,b):len(seq) for lane,seq in runs for a,b in zip(seq,seq[1:])}
    found = []
    for left,right in itertools.combinations(range(1,8), 2):
        bits = (1<<(left-1)) | (1<<(right-1))
        seq = [(i,mask&bits) for i,mask in enumerate(masks) if mask&bits]
        pieces = [(v,tuple(i for i,_ in rows)) for v,rows in itertools.groupby(seq,key=lambda x:x[1])]
        for trio in zip(pieces,pieces[1:],pieces[2:]):
            if any(v==bits or len(rows) not in (2,3) for v,rows in trio):
                continue
            blocks = [(v.bit_length(),rows) for v,rows in trio]
            edges = [(lane,a,b) for lane,rows in blocks for a,b in zip(rows,rows[1:])]
            if any(key not in member for key in edges):
                continue
            used = tuple(i for _,rows in blocks for i in rows)
            gaps = [times[b]-times[a] for a,b in zip(used,used[1:])]
            if max(gaps)>1.10*min(gaps)+1e-8:
                continue
            found.append((blocks,used[-1]-used[0]+1-len(used),[member[k] for k in edges]))
    count,last=0,-1
    for blocks,_,_ in sorted(found,key=lambda it:(it[0][-1][1][-1],it[0][0][1][0])):
        start,end = blocks[0][1][0],blocks[-1][1][-1]
        if start>last:
            count+=1
            last=end
    return count, sorted(found,key=lambda it: (it[1]==0,it[0][0][1][0],it[0][0][0],it[0][1][0]))


def analyze(private, common, event, md5, examples=False):
    path = chart_path(private, md5)
    t,m,all_heads = frames(event, path)
    runs, strict, geometry = chains(common, path, t, m)
    blocks, joined = short_blocks(strict, t, m)
    regular_count, regular = short_blocks(strict,t,m,regular=True)
    details = {"original_sha256":digest(path), "key_rows":len(t), "lane_heads":sum(x.bit_count() for x in m),
               "chain":inventory(runs,t,m,geometry), "consecutive_keyboard_rows":inventory(strict,t,m,geometry),
               "locally_regular_nonoverlap_triples":regular_count,
               "max_locally_regular_short_blocks":len(regular[0]) if regular else 0,
               "nonoverlap_short_alternating_triples":blocks, "max_alternating_short_blocks":len(joined[0]) if joined else 0}
    if examples:
        spans=[]
        snippets={}
        def save(name, items):
            if not items:
                return
            lo, hi = items[0][1][0], items[-1][1][-1]
            if any(x<=hi and lo<=y for x,y in spans):
                return
            spans.append((lo,hi))
            snippets[name]=[record(t,m,all_heads,lane,seq) for lane,seq in items]
        showcase = regular or joined
        if showcase:
            # 최장 교대의 처음 3블록만 발췌. 나머지 원본 시각은 다른 검산에 남긴다.
            save("first_three_of_longest_regular_alternation" if regular else "first_three_of_longest_alternation", showcase[0][:3])
        for name, ordered in (("longest_consecutive_4plus",sorted(strict,key=lambda r:(-len(r[1]),r[1][0],r[0]))),
                              ("fastest_nonconsecutive_allowed_4plus",sorted(
                                  runs,key=lambda r:((t[r[1][-1]]-t[r[1][0]])/(len(r[1])-1),-len(r[1]),r[1][0],r[0])))):
            for x in ordered:
                if len(x[1]) >= 4:
                    save(name, [x])
                    if name in snippets:
                        break
        common_endpoints = defaultdict(list)
        for lane,seq in strict:
            for a,b in zip(seq,seq[1:]):
                common_endpoints[a,b].append(lane)
        for edge,lanes in sorted(common_endpoints.items(),key=lambda item:(-len(item[1]),item[0])):
            if len(lanes)>=2:
                save("widest_simultaneous_restrike",[(lane,edge) for lane in sorted(lanes)])
                if "widest_simultaneous_restrike" in snippets:
                    break
        long = [(lane,seq,record(t,m,all_heads,lane,seq)) for lane,seq in strict if len(seq)>=4]
        typical = median([r["median_ms"] for _,_,r in long])
        pause = sorted(((lane,seq,r) for lane,seq,r in long
                        if r["median_ms"]<=typical+1e-6 and r["prior_same_lane_head_ms"] is not None),
                       key=lambda v:(-(v[2]["prior_same_lane_head_ms"]-v[2]["prior_any_key_or_scratch_head_ms"]),v[1][0],v[0]))
        for lane,seq,r in pause:
            if r["prior_same_lane_head_ms"]>r["prior_any_key_or_scratch_head_ms"]+1e-6:
                save("key_return_after_lane_rest",[(lane,seq)])
                if "key_return_after_lane_rest" in snippets:
                    break
        count, projected = projected_short(runs,t,m)
        details["projected_regular_triples"] = {"nonoverlap_in_time_across_21_pairs":count,
                                                "all_lane_pair_triples":len(projected)}
        for blocks,skips,lengths in projected:
            name="two_lane_projection_locally_regular_triple"
            save(name,blocks)
            if name in snippets:
                first,last=blocks[0][1][0],blocks[-1][1][-1]
                common_mask=127
                for j in range(first,last+1):
                    common_mask &= m[j]
                details["projected_regular_triples"]["selected_snippet"] = {
                    "omitted_rows_with_only_other_keys":skips,
                    "original_common_run_lengths_for_within_block_steps":lengths,
                    "lanes_on_every_unprojected_row":[k+1 for k in range(7) if common_mask&(1<<k)]}
                break
        details["disjoint_snippets"]=snippets
    return details


def panel_labels(private):
    initial = private/"blind30-review-20261204/labels.json"
    revised = json.loads((private/"blind30-followup-20261204/feedback.json").read_bytes())
    if digest(initial) != revised["blind_labels_sha256"]:
        raise ValueError("최초 판정 지문 불일치")
    rows = json.loads(initial.read_bytes())["labels"]
    initial_pairs = [(r["md5"],tuple(r["primary"])) for r in rows if r["scope"] in ("overall","compound")]
    changes = {r["md5"]:r["replace_primary"] for r in revised["changes"] if "replace_primary" in r}
    current = [(md5,changes.get(md5,axes)) for md5,axes in initial_pairs]
    reviewed = {r["md5"] for r in read(V53/"review/round1.tsv")}
    old = [(r["md5"],[name for j,name in enumerate((*AXES[:5],"SCRATCH")) if r["primary"+str(j)] == "1"])
           for r in read(private/"blind30-followup-20261204/techgrip/splits.tsv") if r["md5"] in reviewed]
    old = [(md5,axes) for md5,axes in old if axes]
    if (len(rows), len(initial_pairs), len(old)) != (30,27,97):
        raise ValueError("고정 패널 분모")
    return {"original30":initial_pairs,"revised30":current,"previous97":old}


def evaluate(pairs, shots, families):
    filters = {"tech_without_jack":(True,False),"jack_without_tech":(False,True),"joint":(True,True)}
    sets = {key:[md5 for md5,axes in pairs if ("TECH" in axes,"JACK" in axes) == flags]
            for key,flags in filters.items()}
    out = {"eligible":len(pairs), "counts":{k:len(v) for k,v in sets.items()},
           "expanded_families":{k:len({families[md5] for md5 in v}) for k,v in sets.items()}}
    for label in ("chain", "consecutive_keyboard_rows"):
        values = {key: [shots[k][label]["long_step_fraction"] for k in keys] for key,keys in sets.items()}
        usable = {key:[x for x in arr if x is not None] for key,arr in values.items()}
        diff = [shots[j][label]["long_step_fraction"]-shots[h][label]["long_step_fraction"]
                for j in sets["jack_without_tech"] for h in sets["tech_without_jack"]
                if families[j] != families[h] and None not in (shots[j][label]["long_step_fraction"],
                                                                shots[h][label]["long_step_fraction"])]
        rate = {key:[shots[md5][label]["long_fraction_of_hz_fourth"] for md5 in keys
                     if shots[md5][label]["long_fraction_of_hz_fourth"] is not None] for key,keys in sets.items()}
        by_family = {}
        for key,keys in sets.items():
            grouped = defaultdict(list)
            for md5 in keys:
                val = shots[md5][label]["long_step_fraction"]
                if val is not None:
                    grouped[families[md5]].append(val)
            by_family[key] = {f:median(vals) for f,vals in grouped.items()}
        fam_diff = [j-t for f,j in by_family["jack_without_tech"].items()
                    for g,t in by_family["tech_without_jack"].items() if f!=g]
        # 한두 차분의 정확한 중앙값이 개별 판정을 노출하지 않도록 공개를 생략한다.
        safe_median = lambda v: median(v) if len(v)>=3 else None
        out[label] = {"median_4plus_hz_fourth_fraction":{k:safe_median(v) for k,v in rate.items()},
                      "nonzero_step_charts":{k:len(v) for k,v in usable.items()},
                      "median_4plus_step_fraction":{k:safe_median(v) for k,v in usable.items()},
                      "cross_chart_pairs_distinct_family":len(diff),
                      "jack_greater":sum(d>0 for d in diff), "equal":sum(d==0 for d in diff),
                      "opposite":sum(d<0 for d in diff),
                      "family_median_pairs":{"pair_count":len(fam_diff),"jack_greater":sum(d>0 for d in fam_diff),
                                            "equal":sum(d==0 for d in fam_diff),"opposite":sum(d<0 for d in fam_diff)}}
    out["has_three_alternating_short_blocks"] = {
        key:(sum(shots[k]["nonoverlap_short_alternating_triples"]>0 for k in keys) if len(keys)>=3 else None)
        for key,keys in sets.items()}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path)
    ap.add_argument("--common",type=Path)
    ap.add_argument("--events",type=Path)
    ap.add_argument("--features",type=Path,help="완료된 공통 특징 TSV와 타수별 전이량·속도를 검산")
    ap.add_argument("--panels",action="store_true",help="동결 뒤 과거의 보호패널 집계도 공개")
    args = ap.parse_args()
    private = args.private
    common = args.common or private/"jackruns-20261204/extract"
    event = args.events or private/"identifiability-events/extract"
    selected = [r for r in read(HERE.parents[1]/"blind30/v53s.csv",",") if int(r["번호"]) in IDS]
    shots = {r["MD5"]:analyze(private,common,event,r["MD5"],True) for r in selected}
    samples = []
    for r in selected:
        shot = shots[r["MD5"]]
        values = {a:float(r[a]) for a in AXES}
        top = max(values.values())
        samples.append(dict(id=int(r["번호"]),title=r["곡명과 차분"],md5=r["MD5"],**shot,
                            displayed_s_axes=values,displayed_s_axes_within_80pct=sum(v>=.8*top for v in values.values())))
    result = {"source_sha256":digest(Path(__file__)),"common_sha256":digest(common),"events_sha256":digest(event),
              "cases":samples}
    if args.panels:
        panels = panel_labels(private)
        families = {r["md5"]:r["family"] for r in read(private/"radarlearn-20261204/data/external/old-crosswalk.tsv")}
        for rows in panels.values():
            for md5,axes in rows:
                if md5 not in shots and {"TECH","JACK"}.intersection(axes):
                    shots[md5]=analyze(private,common,event,md5)
        result["protected_panels"] = {k:evaluate(v,shots,families) for k,v in panels.items()}
    if args.features:
        common_rows = {r["md5"]:r for r in read(args.features) if r["md5"] in shots}
        if set(common_rows) != set(shots):
            raise ValueError("공통 특징에서 원본 일부 누락")
        checked = 0
        for md5,shot in shots.items():
            for name,group in zip(("run2","run3","run4","run5p"),BINS):
                b = shot["chain"]["bins"][group]
                native = common_rows[md5]
                for field,value in (("count",b["runs"]),("hits",b["runs"]+b["steps"]),("intervals",b["steps"]),
                                    ("rate",(b["hz_fourth_sum"]/shot["lane_heads"])**.25),
                                    ("noncyclic_rate",(b["noncyclic_hz_fourth_sum"]/shot["lane_heads"])**.25)):
                    reference = float(native[name+"_"+field])
                    if abs(reference-value)>1e-8*max(1,abs(reference)):
                        raise ValueError(f"특징 교차검산 {md5} {name} {field}")
                    checked += 1
        result["common_feature_checks"] = {"charts":len(shots),"scalar_checks":checked,
                                           "sha256":digest(args.features)}
    print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))


if __name__ == "__main__":
    main()
