"""S 이벤트와 기존 박자 경계에서 동시 다키 재타·고정 레인·2/3타 인계를 대조한다."""
import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
from statistics import median
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
RUNS = HERE.parents[1] / 'jackruns'
spec = importlib.util.spec_from_file_location('prior_runs_cases', RUNS / 'cases.py')
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
IDS = (12, 14, 16, 18, 22, 23, 25)


def lanes(mask):
    return ''.join(str(i+1) for i in range(7) if mask & (1 << i))


def category(left, right):
    if left == right:
        return 'same'
    if (left & ~right) and (right & ~left):
        return 'replacement'
    return 'add_or_remove'


def streaks(edges):
    for _, group in itertools.groupby(enumerate(edges), key=lambda pair: pair[1]-pair[0]):
        starts = [i for _, i in group]
        yield starts[0], starts[-1]+1


def regular(t, lo, hi):
    gaps = [t[j+1]-t[j] for j in range(lo,hi)]
    return max(gaps) <= 1.10 * min(gaps) + 1.e-8


def rates(t, indices):
    intervals = [t[i+1]-t[i] for i in indices]
    if not intervals:
        return {}
    return {'median_ms': round(1000*median(intervals),3), 'median_hz': round(median(1/d for d in intervals),3),
            'min_ms': round(1000*min(intervals),3), 'max_ms': round(1000*max(intervals),3)}


def snippet(t, m, lo, hi):
    # 전체 시계/채보는 게시하지 않고 시작의 최대 여섯 행으로 확인한다.
    return {'start_s':round(t[lo],6), 'end_s':round(t[hi],6), 'rows':hi-lo+1,
            'first_rows':[[round(t[i],6),lanes(m[i])] for i in range(lo,min(lo+6,hi+1))],
            'intervals':rates(t, range(lo,hi))}


def count_transfers(t, m, strict):
    blocks = defaultdict(list)
    for lane, indices in strict:
        if len(indices) not in (2,3):
            continue
        common = 127
        for i in indices:
            common &= m[i]
        if common == 1 << (lane-1):
            blocks[indices[0]].append((lane,indices))
    pairs = []
    for choices in blocks.values():
        for lane,idx in choices:
            for lane2,next_idx in blocks.get(idx[-1]+1, []):
                if lane == lane2 or not regular(t,idx[0],next_idx[-1]):
                    continue
                rows = (*idx,*next_idx)
                kind = 'solo_both' if all(m[j].bit_count()==1 for j in rows) else 'with_companions'
                pairs.append((idx[0],next_idx[-1],lane,len(idx),lane2,len(next_idx),kind))
    result = {}
    for kind in ('solo_both','with_companions'):
        group = sorted([x for x in pairs if x[-1]==kind],key=lambda x:(x[1],x[0],x[2],x[4]))
        disjoint = []
        for x in group:
            if not disjoint or x[0] > disjoint[-1][1]:
                disjoint.append(x)
        result[kind] = {'all_pairs':len(group),'nonoverlap_within_kind':len(disjoint)}
        if group:
            lo,hi,a,n,b,nn,_ = min(group,key=lambda x:(round(1.e6*(t[x[1]]-t[x[0]])/(x[1]-x[0])),x[0],x[2],x[4]))
            result[kind]['fastest'] = dict(snippet(t,m,lo,hi),blocks=[[a,n],[b,nn]])
    return result


def describe(t, m, strict):
    # 하나의 실제 행쌍은 폭과 관계없이 한 번. 원래 레인별 연결 양끝이
    # 모두 같은 경우만 포함하므로 비동기 재타를 동시 그립으로 만들지 않는다.
    edge = defaultdict(int)
    for lane,idx in strict:
        for i,j in zip(idx, idx[1:]):
            assert j==i+1 and m[i]&m[j]&(1<<(lane-1))
            edge[i] |= 1 << (lane-1)
    ordered = sorted(edge)
    multi = [i for i in ordered if edge[i].bit_count() >= 2]
    exact = {kind:[i for i in multi if category(m[i],m[i+1])==kind]
             for kind in ('same','add_or_remove','replacement')}
    width = Counter(edge[i].bit_count() for i in ordered)
    # 동일한 두 레인이 한 구절 내내 반복되는지 따로 점검한다.
    persistent = []
    for a,b in itertools.combinations(range(7),2):
        bits = (1<<a)|(1<<b)
        for lo,hi in streaks([i for i in multi if edge[i] & bits == bits]):
            persistent.append((lo,hi,bits))
    result = {'keyboard_rows':len(t),'adjacent_rows':len(t)-1,
              'native_restrike_rowpairs':len(edge),'rowpairs_by_repeat_width':dict(sorted(width.items())),
              'multikey_core_rowpairs':len(multi),
              'multikey_by_grip':{k:{'rowpairs':len(v),**rates(t,v)} for k,v in exact.items()},
              'single_shared_companion_replacement':sum(edge[i].bit_count()==1 and category(m[i],m[i+1])=='replacement' for i in ordered)}
    if persistent:
        lo,hi,bits=min(persistent,key=lambda x:(-(x[1]-x[0]),x[0],x[2]))
        shared = 127
        for i in range(lo,hi):
            shared &= edge[i]
        result['longest_repeated_multikey_core'] = dict(snippet(t,m,lo,hi),stable_core=lanes(shared),
            grip_changes=sum(m[i]!=m[i+1] for i in range(lo,hi)),
            replacements=sum(category(m[i],m[i+1])=='replacement' for i in range(lo,hi)))
    multichanged = exact['replacement']
    if multichanged:
        i = min(multichanged,key=lambda i:(-edge[i].bit_count(),round(1.e6*(t[i+1]-t[i])),i))
        result['widest_core_with_replacement'] = dict(snippet(t,m,i,i+1),core=lanes(edge[i]))
    long = [(l,idx) for l,idx in strict if len(idx)>=4]
    longrows = {i for _,idx in long for i in idx[:-1]}
    result['anchored_4plus'] = {'lane_runs':len(long),'distinct_rowpairs':len(longrows),
          'overlap_multikey':sum(edge[i].bit_count()>=2 for i in longrows),
          'only_one_repeating':sum(edge[i].bit_count()==1 for i in longrows),
          **rates(t,longrows)}
    if long:
        lane,idx = min(long,key=lambda x:(-len(x[1]),x[1][0],x[0]))
        lo,hi=idx[0],idx[-1]
        result['anchored_4plus']['longest'] = dict(snippet(t,m,lo,hi),lane=lane,
            grip_changes=sum(m[i]!=m[i+1] for i in idx[:-1]),
            overlap_multikey=sum(edge[i].bit_count()>=2 for i in idx[:-1]))
    result['short_transfers'] = count_transfers(t,m,strict)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    parser.add_argument('--out',type=Path,default=HERE/'cases.json')
    args=parser.parse_args()
    p=args.private
    event=p/'identifiability-events/extract'
    runs=p/'jackruns-20261204/extract'
    blind=HERE.parents[2]/'blind30/blind.csv'
    report={}
    for r in prior.read(blind,delimiter=','):
        number=int(r['번호'])
        if number not in IDS:
            continue
        md5=parse_qs(urlparse(r['채보 보기']).query)['md5'][0]
        source=prior.chart_path(p,md5)
        t,m,_=prior.frames(event,source)
        _,strict,_=prior.chains(runs,source,t,m)
        report[number]=dict(md5=md5,title=r['곡명과 차분'],**describe(t,m,strict))
    assert set(report)==set(IDS)
    digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    output={'schema':1,'script_sha256':digest(Path(__file__)), 'prior_cases_sha256':digest(RUNS/'cases.py'),
            'run_header_sha256':digest(RUNS/'runs.hpp'),'event_cpp_sha256':digest(HERE.parents[3]/'identifiability/events/extract.cpp'),
            'charts':report}
    args.out.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
