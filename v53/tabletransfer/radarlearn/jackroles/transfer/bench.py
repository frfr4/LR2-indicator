"""양쪽 Etterna 버전의 4키 방향을 보존한 원곡·구절 매칭과 7키 단사 배치 진단."""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import unicodedata
from collections import Counter, defaultdict
from fractions import Fraction

import numpy as np
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).resolve().parent
FOURKEY = HERE.parents[3] / "etterna/fourkey"
ROLES = ("short_handoff","chord_core","long_anchor")
PLACES = ("1234","7654","1247","7641","1357","7531")
SKILLS = ("Overall","Stream","Jumpstream","Handstream","Stamina","JackSpeed","Chordjack","Technical")


def read(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f,delimiter="\t"))


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def title_family(value):
    value = unicodedata.normalize("NFKC",value.casefold())
    value = re.sub(r"\[[^\]]*\]|\([^)]*\)|\b\d+(?:\.\d+)?\s*(?:x|bpm)\b","",value)
    return "".join(x for x in value if x.isalnum())


def high(upper,lower):
    return upper>=20 and upper-lower>=5 and lower<=.8*upper


def grouped(data):
    root = list(range(len(data)))
    def idx(x):
        while x!=root[x]:
            root[x]=root[root[x]]
            x=root[x]
        return x
    known={}
    for i,r in enumerate(data):
        for kind,key in (("key",r["key"]),("source",r["sha"]),("title",title_family(r["title"]))):
            if key:
                old=known.setdefault((kind,key),i)
                root[idx(i)]=idx(old)
    rows=defaultdict(list)
    for i,r in enumerate(data):
        rows[idx(i)].append(r)
    samples=[]
    conflicts=0
    for group in rows.values():
        sides={r["direction"] for r in group if r["direction"]}
        if len(sides)!=1:
            conflicts += int(len(sides)>1)
            continue
        side,=sides
        named=[r for r in group if r["direction"]==side]
        candidate=min(named,key=lambda r:(r["key"],r["sha"],r["pack"],r["index"]))
        candidate["family"]=min(r["key"] for r in group)
        samples.append(candidate)
    return samples,conflicts


def load_rows(archive, runner):
    table=archive/"metadata"
    public=read(FOURKEY/"ratings.tsv")
    native={r["timed_rows_sha256"]:r for r in read(FOURKEY/"native515.tsv")}
    extra={r["chartkey"]:r for r in read(table/"extra4850.tsv")}
    by_time={r["timed_rows_sha256"]:r for r in public}
    data=[]
    for r in read(table/"timed-index.tsv"):
        raw=gzip.decompress((archive/r["timed_file"]).read_bytes())
        if sha(raw)!=r["timed_sha256"]:
            raise ValueError("타건 입력 SHA 불일치")
        rows=[(float(t),int(m)) for t,m in (line.split() for line in raw.splitlines())]
        if any(t>=u for (t,_),(u,_) in zip(rows,rows[1:])) or any(not 1<=m<16 for t,m in rows):
            raise ValueError("4키 시각/마스크 오류")
        if r["source"]=="eo:4850":
            m=extra[r["chartkey"]]
            a,b=float(m["chordjack"]),float(m["jackspeed"])
            val=subprocess.check_output([runner,"--official-1x"],input=raw).split()
            if len(val)!=8:raise ValueError("515 검산 열수")
            c,d=float(val[6]),float(val[5])
            strength=float(m["overall"]);fp=m["source_sha256"]
        else:
            m=by_time[r["timed_sha256"]]
            n=native[r["timed_sha256"]]
            a,b,c,d=map(float,(m["Chordjack"],m["JackSpeed"],n["Chordjack"],n["JackSpeed"]))
            strength=float(m["Overall"]);fp=m["sha256"]
        direction="cj" if high(a,b) and high(c,d) else "jack" if a<b and c<d else None
        data.append(dict(key=r["chartkey"],pack=r["source"],sha=fp,title=m["title"],index=int(r["chart_index"]),
                         source=archive/r["source_file"],rows=rows,direction=direction,strong_jack=high(b,a) and high(d,c),
                         overall=strength,cj527=a,jack527=b,cj515=c,jack515=d,timing=r["timed_sha256"]))
    return data


def describe(rows):
    duration=rows[-1][0]-rows[0][0]
    heads=sum(m.bit_count() for _,m in rows)
    dt=statistics.median(u-t for (t,_),(u,_) in zip(rows,rows[1:]))
    return dict(duration=duration,heads=heads,nps=heads/duration,median=dt,
                chords=sum(m.bit_count()>1 for _,m in rows),width=heads/len(rows))


def windows(r,span):
    n=len(r["rows"])
    if span=="whole":
        return [(0,n,describe(r["rows"]))]
    count=n//32
    starts=sorted({int(i)*32 for i in np.linspace(0,count-1,min(count,8)).round()})
    return [(i,i+32,describe(r["rows"][i:i+32])) for i in starts]


def cost(p,q,a,b,scale):
    ratio=lambda x,limit: abs(math.log(a[x]/b[x]))/math.log(limit)
    if scale=="whole":
        terms=[abs(p["overall"]-q["overall"])/3,ratio("duration",1.5),ratio("heads",1.5),
               ratio("nps",1.25),ratio("median",1.25),abs(a["width"]-b["width"])/.35]
    else:
        terms=[abs(a["heads"]-b["heads"])/2,abs(a["chords"]-b["chords"])/2,
               ratio("duration",1.2),ratio("median",1.2)]
    return sum(t*t for t in terms) if max(terms)<=1+1e-9 else None


def match(selected,scale,used):
    left,right=([r for r in selected if r["direction"]==direction and r["family"] not in used] for direction in ("cj","jack"))
    starts={r["key"]:windows(r,scale) for r in [*left,*right]}
    output=[]
    for same_pack in (True,False):
        pos=sorted([r for r in left if r["family"] not in used],key=lambda r:r["family"])
        neg=sorted([r for r in right if r["family"] not in used],key=lambda r:r["family"])
        # 불가능한 쌍 대신 더미 열을 고를 수 있다. 1e4는 모집단의 합산 거리보다 크다.
        distances=np.full((len(pos),len(neg)+len(pos)),1e4,dtype=float)
        distances[:,:len(neg)]=1e6
        options={}
        for i,p in enumerate(pos):
            for j,q in enumerate(neg):
                if (p["pack"]==q["pack"])!=same_pack:continue
                matches=[]
                for *px,a in starts[p["key"]]:
                    for *qx,b in starts[q["key"]]:
                        distance=cost(p,q,a,b,scale)
                        if distance is not None:matches.append((distance,px,qx))
                if matches:
                    best=min(matches)
                    distances[i,j]=best[0]
                    options[i,j]=best
        for i,j in zip(*linear_sum_assignment(distances)):
            if (i,j) not in options:continue
            p,q=pos[i],neg[j]
            val,px,qx=options[i,j]
            used.update((p["family"],q["family"]))
            output.append((scale,same_pack,val,p,q,px,qx))
    return output


def beats(r):
    import simfile
    from simfile.notes import NoteData
    from simfile.timing import TimingData,BeatValues,timing_source
    from simfile.timing.engine import TimingEngine
    import bisect
    song=simfile.open(str(r["source"]));chart=song.charts[r["index"]]
    timing=TimingData(song,chart);eng=TimingEngine(timing)
    bpms=sorted((b.beat,float(b.value)) for b in timing.bpms)
    marks=[b for b,v in bpms]
    pauses=[]
    for tag,events in (("stop",timing.stops),("delay",timing.delays)):
        for e in events:
            bpm=bpms[max(0,bisect.bisect_right(marks,e.beat)-1)][1]
            if float(e.value)<0 or bpm<=0 or not eng.hittable(e.beat):
                raise ValueError("선택 구절 원본에 해석 범위 밖의 정지가 있음")
            pauses.append((e.beat,tag,float(e.value)*bpm/60.))
    fakes=[(e.beat,e.beat+Fraction(e.value)) for e in BeatValues.from_str(timing_source(song,chart).get("FAKES"))]
    out=[]
    for beat,notes in itertools.groupby(NoteData(chart),key=lambda n:n.beat):
        mask=0
        for note in notes:
            if note.note_type.value in ("1","2","4"):
                mask|=1<<note.column
        if mask and eng.hittable(beat) and not any(a<=beat<b for a,b in fakes):
            stop=sum(delta for loc,tag,delta in pauses if loc<beat or loc==beat and tag=="delay")
            out.append((float(beat),stop,mask))
    if len(out)!=len(r["rows"]) or any(m!=n for (_,_,m),(_,n) in zip(out,r["rows"])):
        raise ValueError("원본 박자와 보관 발음행 불일치")
    return [(t,b,s,m) for (t,_),(b,s,m) in zip(r["rows"],out)]


def enrich(r,span,native,old_calc,current_calc):
    full=beats(r)
    a,b=span; win=full[a:b]
    # 32행 독립 입력으로 만드는 경우 시작 이전의 경과와 피로를 초기화한다.
    begin=win[0][0] if len(win)<len(full) else 0.
    clocks="".join(f"{t-begin:.9g}\t{m}\n" for t,_,_,m in win).encode()
    excerpt_msd={}
    for version,exe in (("515",old_calc),("527",current_calc)):
        scores=list(map(float,subprocess.check_output([exe,"--official-1x"],input=clocks).split()))
        if len(scores)!=8:raise ValueError("4키 대조 열 수")
        excerpt_msd[version]=dict(cj=scores[6],jack=scores[5])
    placement={}
    events={}
    for places in PLACES:
        mapping={m:sum(1<<(int(k)-1) for i,k in enumerate(places) if m&(1<<i)) for m in range(1,16)}
        raw="".join(f"{t:.17g} {bt:.17g} {s:.17g} {mapping[m]}\n" for t,bt,s,m in win)
        values=subprocess.check_output([native,"--rows","1"],input=raw,text=True)
        lines=values.strip().splitlines()
        fields=lines[0].split()
        last=dict(zip(fields,lines[-1].split(),strict=True))
        placement[places]=[float(last[k]) for k in ROLES]
        if any(not math.isfinite(v) for v in placement[places]): raise ValueError("수치 범위 오류")
        events[places]=[int(last[k]) for k in ("short_events","chord_events","anchor_events")]
    if any(events[p]!=events[PLACES[0]] or abs(placement[p][2]-placement[PLACES[0]][2])>1e-8 for p in PLACES):
        raise ValueError("단사 사상의 횟수·긴 축 불변성 실패")
    return dict(chartkey=r["key"],source=r["pack"],family=r["family"],source_sha=r["sha"],chart_index=r["index"],
                range_rows=span,start_s=win[0][0],end_s=win[-1][0],description=describe(r["rows"][a:b]),
                local_recalculated=excerpt_msd,title=r["title"],
                same_direction_515_527=True,symmetric_high_jack=r["strong_jack"],
                cj_515=r["cj515"],jack_515=r["jack515"],cj_527=r["cj527"],jack_527=r["jack527"],native=placement,events=events[PLACES[0]])


def summary(results):
    out={}
    for typ in ("whole","phrase"):
        section=[r for r in results if r["selection"]==typ]
        report=dict(pairs=len(section),same_pack=sum(r["same_pack"] for r in section),
                    strong_reverse_controls=sum(r["jack_control"]["symmetric_high_jack"] for r in section))
        diffs={}
        for i,key in enumerate(ROLES):
            diff=[r["cj"]["native"][PLACES[0]][i]-r["jack_control"]["native"][PLACES[0]][i] for r in section]
            changed=max((max(vals)-min(vals) for r in section for side in ("cj","jack_control")
                         for vals in [[r[side]["native"][places][i] for places in PLACES]]),default=None)
            all_diffs=[[r["cj"]["native"][p][i]-r["jack_control"]["native"][p][i] for p in PLACES] for r in section]
            diffs[key]=dict(placement_sign_changed=sum(min(v)<-1e-9 and max(v)>1e-9 for v in all_diffs),
                            median_event_difference=statistics.median([r["cj"]["events"][i]-r["jack_control"]["events"][i] for r in section]) if section else None,
                            cj_larger=sum(d>1e-9 for d in diff),tied=sum(abs(d)<=1e-9 for d in diff),
                            jack_larger=sum(d< -1e-9 for d in diff),median_difference=statistics.median(diff) if diff else None,
                            max_range_over_placements=changed)
        local={}
        for ver in ("515","527"):
            aligned=[(r["cj"]["local_recalculated"][ver],r["jack_control"]["local_recalculated"][ver]) for r in section]
            local[ver] = dict(cj_side_retains_strong_threshold=sum(high(a["cj"],a["jack"]) for a,b in aligned),
                              jack_side_retains_direction=sum(b["jack"]>b["cj"] for a,b in aligned),
                              both_retain_direction=sum(a["cj"]>a["jack"] and b["jack"]>b["cj"] for a,b in aligned),
                              both_local_strict=sum(high(a["cj"],a["jack"]) and high(b["jack"],b["cj"]) for a,b in aligned),
                              tied_cj_side=sum(a["cj"]==a["jack"] for a,b in aligned),
                              tied_jack_side=sum(b["cj"]==b["jack"] for a,b in aligned))
        report["local_recalculation"]=local
        report["roles"]=diffs
        out[typ]=report
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path,help="복구 묶음의 charts 디렉터리")
    parser.add_argument("mina515",type=Path);parser.add_argument("native",type=Path)
    parser.add_argument("--mina527",type=Path,help="구절 자체의 별도 4키 실측")
    parser.add_argument("--counts-only",action="store_true")
    args=parser.parse_args()
    data=load_rows(args.archive,args.mina515)
    bykey={r["key"]:r for r in data}
    support={}
    for group,keys in (("five_packs",{r["key"] for r in data if r["pack"]!="eo:4850"}),
                       ("official_4850",{r["key"] for r in data if r["pack"]=="eo:4850"})):
        c=[bykey[k] for k in keys]
        support[group]=dict(unique_keys=len(c),strong_cj=sum(r["direction"]=="cj" for r in c),
                            reverse_direction=sum(r["direction"]=="jack" for r in c),
                            symmetric_strong_jack=sum(r["strong_jack"] for r in c))
    selected,conflicts=grouped(data)
    used=set();matched=[]
    # 4850은 원곡 경계는 함께 검사하고 비교는 5팩과 별도 층에서 수행한다.
    for official in (False,True):
        scope=[r for r in selected if (r["pack"]=="eo:4850")==official]
        for kind in ("whole","phrase"):
            matched+=match(scope,kind,used)
    if len(used)!=2*len(matched):
        raise ValueError("선정한 쌍에서 동일 원곡을 재사용했습니다")
    report=dict(support=support,conflicting_direction_families=conflicts,
                eligible_families=dict(Counter(r["direction"] for r in selected)),
                matched_design_counts=dict(Counter(f"{typ}/{same}/{p['pack']=='eo:4850'}" for typ,same,_,p,_,_,_ in matched)))
    if not args.counts_only:
        if args.mina527 is None:parser.error("전체 실험에는 --mina527이 필요합니다")
        identity=[(typ,p["key"],px,q["key"],qx) for typ,same,val,p,q,px,qx in matched]
        frozen=sha(json.dumps(identity,separators=(",",":")).encode())
        if frozen!="f0740acf1d9784849464becb3dd3d0f3966a910d552fd394c7659d092f36139d":
            raise ValueError("사전 고정한 원곡·구절 명세와 다릅니다")
        results=[dict(selection=typ,same_pack=same,distance=val,cj=enrich(p,px,args.native,args.mina515,args.mina527),
                      jack_control=enrich(q,qx,args.native,args.mina515,args.mina527)) for typ,same,val,p,q,px,qx in matched]
        report.update(pair_manifest_sha256=frozen,mina527_sha256=sha(args.mina527.read_bytes()),source_sha256=sha(Path(__file__).read_bytes()),native_sha256=sha(args.native.read_bytes()),
                      mina515_sha256=sha(args.mina515.read_bytes()),
                      five_packs=summary([r for r in results if r["cj"]["source"]!="eo:4850"]),
                      official_4850=summary([r for r in results if r["cj"]["source"]=="eo:4850"]),pairs=results)
    print(json.dumps(report,ensure_ascii=False,indent=1,allow_nan=False))

if __name__=="__main__": main()
