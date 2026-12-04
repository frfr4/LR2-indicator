"""개발 원곡군에서 동일·미러 동작의 필요조건과 공개 난도 충돌 여부를 전수 검사한다."""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import combinations
import json
from math import comb
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
CLOCK_SHA="848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7"
MIRROR=np.array([int(f"{k:07b}"[::-1],2) for k in range(128)],dtype=np.uint8)


def digest(data):
    return hashlib.sha256(data).digest()


def pairs(buckets, families, folds, labels):
    counts=Counter({k:0 for k in ("pairs","within_family","across_family","across_fold",
                                   "easy_rated","hard_rated","easy_disagree","hard_disagree")})
    for group in buckets.values():
        for i,j in combinations(group,2):
            counts["pairs"]+=1
            counts["within_family" if families[i]==families[j] else "across_family"]+=1
            counts["across_fold"]+=int(folds[i]!=folds[j])
            for k,lamp in enumerate(("easy","hard")):
                if np.isfinite(labels[[i,j],k]).all():
                    counts[lamp+"_rated"]+=1
                    counts[lamp+"_disagree"]+=int(labels[i,k]!=labels[j,k])
    return dict(counts)


def physical_maps():
    # v53/fingering/hands_s.hpp의 Map. 0번 손은 스크래치 덱 쪽 손이다.
    orders=("1234567","7654321","1357246","6427531","1324657","7564231")
    out={}
    for instrument,fingers in (("keyboard",(8,4,2,1,2,4,8)),("controller",(1,4,2,2,1,4,8))):
        checked={}
        for order in orders:
            for exchange in (False, True):
                result=[]
                for mask in range(128):
                    hands=[0,0]
                    for pos in range(7):
                        original=int(order[6-pos if exchange else pos])-1
                        if mask & (1<<original): hands[int(pos>=3)] |= fingers[pos]
                    if sum(h.bit_count() for h in hands)!=mask.bit_count():
                        raise ValueError("물리 손가락 배치가 키 입력 수를 보존하지 않습니다.")
                    result.append(tuple(hands))
                checked[order,exchange]=result
        for order in orders:
            if checked[order,True]!=checked[order[::-1],False]:
                raise ValueError("덱 기준 좌표의 전체 반전 대조 실패")
        out[instrument]=dict(layouts=len(orders),orientations=2,checked_key_masks=len(checked)*128)
    return out

def analyze(prepared, *, time_groups=None):
    inputs=prepared/"s_inputs.npz"
    clocks=prepared/"clocks"
    with np.load(inputs,allow_pickle=False) as z:
        dev=z["dev"]
        if dev.shape!=(2835,) or dev.sum()!=2027:
            raise ValueError("고정 S 개발 차분 수가 다릅니다.")
        md=z["md"][dev]
        family=z["family"][dev]
        fold=z["fold"][dev]
        labels=z["Y"][dev]
        # 노트 수, #TOTAL, 기본 TOTAL, HARD POOR, 판정. 정확 후보가 있을 때만 추가 대조에 사용한다.
        gauges=z["L"][dev][:,[30,34,35,36,37]]
    if len(set(md))!=len(md) or len(set(zip(family,fold)))!=len(set(family)):
        raise ValueError("MD5 중복 또는 원곡군 분할 중복")
    subset={name:i for i,name in enumerate(md)}
    buckets={k:defaultdict(list) for k in ("time_only","key_count_and_scratch_only",
                                            "time_key_count_scratch","time_lanes_scratch",
                                            "time_mirror_keys_scratch","time_mirror_keys_scratch_gauge")}
    summary=Counter(); records={}; seen=set(); h=hashlib.sha256()
    with clocks.open("rb") as src:
        for line in src:
            h.update(line)
            name=line[:32].decode("ascii")
            if name not in subset: continue
            i=subset[name]
            if i in seen: raise ValueError("시계 MD5 중복")
            seen.add(i)
            cols=line.rstrip(b"\r\n").split(b"\t")
            offset=75+int(cols[74])
            table=np.fromstring(b" ".join(cols[offset+1:]),dtype=np.int64,sep=" ")
            frames=table.reshape(-1,3)
            if (len(frames)!=int(cols[offset]) or not len(frames) or np.any(np.diff(frames[:,0])<=0)
                    or frames[:,1].min()<0 or frames[:,1].max()>127
                    or np.any((frames[:,2]!=0)&(frames[:,2]!=1)) or np.any(~frames[:,1:].any(axis=1))):
                # 같은 us에 여러 행이 생기면 이 버전의 엄격한 1행=1시각 가정을 다시 검토한다.
                raise ValueError("시각/물리 입력 그룹 검산 실패")
            times=(frames[:,0]-frames[0,0]).astype("<i8")
            keys=frames[:,1].astype(np.uint8)
            deck=frames[:,2].astype(np.uint8)
            counts=np.bitwise_count(keys)
            shape=np.column_stack((counts,deck)).tobytes()
            ordered=np.column_stack((keys,deck)).tobytes()
            mirrored=np.column_stack((MIRROR[keys],deck)).tobytes()
            t=times.tobytes()
            k=digest(shape)
            # 같은 시각 구성이면 가장 먼저 통과해야 하는 넓은 필요조건.
            # 양수인 해시 버킷에 대해서는 원 배열도 직접 대조한다.
            records[i]=(times,shape)
            ids=(digest(t),k,(digest(t),k),(digest(t),digest(ordered)),
                 (digest(t),min(digest(ordered),digest(mirrored))),
                 (digest(t),min(digest(ordered),digest(mirrored)),tuple(gauges[i])))
            for binmap,idx in zip(buckets.values(),ids):
                binmap[idx].append(i)
            summary["onsets"]+=len(times)
            summary["scratch_charts"]+=int(bool(deck.any()))
            summary["key_heads"]+=int(counts.sum())
            summary["scratch_heads"]+=int(deck.sum())
    if h.hexdigest()!=CLOCK_SHA or seen!=set(range(len(md))):
        raise ValueError("시계 SHA-256 또는 개발 차분 대응 불일치")
    for group in buckets["time_only"].values():
        for i,j in combinations(group,2):
            if not np.array_equal(records[i][0],records[j][0]): raise ValueError("시각 해시 충돌")
    nearby=[]
    shape_deltas=[]
    for group in buckets["key_count_and_scratch_only"].values():
        for i,j in combinations(group,2):
            if records[i][1]!=records[j][1]: raise ValueError("동작 개수 해시 충돌")
            delta=int(np.abs(records[i][0]-records[j][0]).max())
            shape_deltas.append(delta)
            if delta<=1: nearby.append((i,j))
    by={k:pairs(v,family,fold,labels) for k,v in buckets.items()}
    if by["time_key_count_scratch"]["pairs"]:
        raise RuntimeError("필요조건을 통과한 쌍은 BMS 원본의 LN·박자·스크롤·판정과 장비·스크래치를 수동 대조해야 합니다.")
    if time_groups is not None:
        time_groups.extend([indices for indices in buckets["time_only"].values() if len(indices)>1])
    n=len(md); per_family=Counter(family)
    within=sum(comb(v,2) for v in per_family.values())
    with inputs.open("rb") as f: input_hash=hashlib.file_digest(f,"sha256").hexdigest()
    return dict(input_sha256={"s_inputs.npz":input_hash,"clocks":h.hexdigest()},charts=n,
                families=len(per_family),folds=len(set(fold)),easy_rated=int(np.isfinite(labels[:,0]).sum()),
                hard_rated=int(np.isfinite(labels[:,1]).sum()),all_pairs=comb(n,2),
                all_within_family_pairs=within,all_across_family_pairs=comb(n,2)-within,
                measured=dict(summary),device_maps=physical_maps(),checks=by,within_one_us_with_equal_count_sequence=len(nearby),
                max_us_differences_with_equal_count_sequence=sorted(shape_deltas),
                exact_collision_witnesses=0,positive_error_lower_bound_proven=False)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("prepared",type=Path)
    ap.add_argument("--check",action="store_true")
    args=ap.parse_args()
    result=json.dumps(analyze(args.prepared),ensure_ascii=False,indent=2,sort_keys=True)+"\n"
    if args.check:
        if result!=(HERE/"results.json").read_text(): raise SystemExit("보관 결과와 재계산이 다릅니다.")
        print("2,027개 MD5와 5개 곡군 분할의 동등성 집계 일치")
    else: print(result,end="")


if __name__=="__main__":
    main()
