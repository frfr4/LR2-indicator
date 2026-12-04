"""구간 문맥을 새 디렉터리에서 검산하고 두 기존 전곡 표의 지문을 비교한다."""
import argparse
import csv
import hashlib
import io
import math
from bisect import bisect_left, bisect_right
import json
from pathlib import Path
import subprocess
from collections import Counter
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'jackruns'))
from extract import input_paths, digest

VERSIONS={'v1':'8018c75453ed0d89aa44fc3c2b49f60a216af087cad9fc40dc44b3bd421195d2',
          'v2':'9fe31f07c2b301fa063753805c89ae36369228e40b520fce1f8b4b23d3082af4'}
VIEWS=('features','speed98','speed102')


def call(exe,args):
    return subprocess.check_output([exe,*map(str,args)],text=True)


def full_digest(exe,args,paths):
    data=''.join(str(paths[k])+'\n' for k in sorted(paths))
    with subprocess.Popen([exe,*args,'--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
        # --batch emits rows as it reads the paths. Separate input and
        # output pipes must be drained together to avoid blocking.
        output,_=child.communicate(data.encode())
    if child.returncode:raise RuntimeError('원본 재생 실패')
    lines=output.splitlines(keepends=True)
    expected=b'md5\tview\t'
    if not lines[0].startswith(expected):raise ValueError('전곡 열 변경')
    state={v:hashlib.sha256(lines[0].replace(expected,b'md5\t',1)) for v in VIEWS}
    ids=sorted(paths)
    for i,line in enumerate(lines[1:]):
        md,raw,rest=line.split(b'\t',2)
        v=raw.decode()
        if md.decode()!=ids[i//3] or v!=VIEWS[i%3]:raise ValueError('MD5 순서/종류 불일치')
        state[v].update(md+b'\t'+rest)
    if len(lines)!=1+3*len(ids):raise ValueError('행 부족')
    return {v:s.hexdigest() for v,s in state.items()}


def selected_ledgers(private,dest,exe):
    sys.path.insert(0,str(HERE.parent/'cases'))
    from audit import prior
    from ranges import RANGES
    ids=json.loads((HERE.parent/'cases/cases.json').read_text())['charts']
    verified=Counter()
    crossing=Counter()
    for number,lo,hi in RANGES:
        path=prior.chart_path(private,ids[str(number)]['md5'])
        clock,masks,_=prior.frames(private/'identifiability-events/extract',path)
        first=bisect_left(clock,lo-1.e-6)
        end=bisect_right(clock,hi+1.e-6)
        begin_s=max(0.,math.nextafter(clock[first]-clock[0],-math.inf))
        end_s=math.nextafter(clock[end-1]-clock[0],math.inf)
        result=call(exe,['--events-range',begin_s,end_s,1,path])
        (dest/f'events-{number}-{lo:.6f}.tsv').write_text(result)
        for r in csv.DictReader(io.StringIO(result),delimiter='\t'):
            hit=[int(x)-1 for x in r['hit_rows'].split(',')]
            seconds=[float(x) for x in r['hit_times_s'].split(',')]
            assert all(abs(clock[ix]-clock[0]-t)<1.e-8 for ix,t in zip(hit,seconds,strict=True))
            verified[r['event']]+=1;crossing[r['event']]+=int(r['starts_before_span'])
            assert first<=hit[-1]<end and int(r['starts_before_span'])==(hit[0]<first)
            if r['event']=='long_anchor':
                lane=1<<(int(r['from_lanes'])-1)
                source=[ix for ix,m in enumerate(masks) if m&lane]
                assert source[int(r['lane_first_hit'])-1:int(r['lane_last_hit'])]==hit
            if r['event']=='chord_core':
                common=masks[hit[0]]&masks[hit[-1]]
                assert ''.join(str(i+1) for i in range(7) if common&(1<<i))==r['common_lanes']
            if r['event']=='short_handoff':
                for group,left,right in ((r['from_lanes'],hit[0],int(r['from_end_row'])-1),
                                        (r['to_lanes'],int(r['to_begin_row'])-1,hit[-1])):
                    bits=sum(1<<(int(x)-1) for x in group)
                    assert right-left in (1,2) and all(masks[i]&bits==bits for i in range(left,right+1))
    return dict(selected_ranges=len(RANGES),source_clock_events=dict(verified),started_before=dict(crossing))


def verify(private,dest):
    new=dest/'extract';old=private/'jackroles-20261204'
    paths=input_paths(private)
    ids=json.loads((HERE.parent/'cases/cases.json').read_text())['charts']
    charts=[paths[ids[str(n)]['md5']] for n in (18,22,23,25)]
    results=call(dest/'check',charts)
    (dest/'partitions.tsv').write_text(results)
    partition=list(csv.DictReader(io.StringIO(results),delimiter='\t'))
    assert len(partition)==24
    exact=0;legacy_count=0;whole_count=0;empty_count=0;ledger_count=0
    receipts={}
    for version,expected in VERSIONS.items():
        flags=['--v1'] if version=='v1' else []
        built=dest/('legacy-'+version)
        assert digest(built)==expected==digest(old/version/'extract')
        actual=full_digest(new,flags,paths)
        assert actual=={v:digest(old/version/(v+'.tsv')) for v in VIEWS}
        assert actual==json.loads((old/version/'features.json').read_text())['sha256']
        receipts[version]=actual;exact+=3
        for c in charts:
            for speed in (.98,1.,1.02):
                previous=call(built,['--chart',speed,c])
                updated=call(new,[*flags,'--chart',speed,c])
                assert previous==updated
                for lo,hi in ((0,1),(4.125,7.875),(40.,120.)):
                    assert call(built,['--range',lo,hi,speed,c])==call(new,[*flags,'--range',lo,hi,speed,c])
                    legacy_count+=1
                span=next(csv.DictReader(io.StringIO(call(new,[*flags,'--context-range',0,1e6,speed,c])),delimiter='\t'))
                assert int(span.pop('key_heads'))>0
                assert span==next(csv.DictReader(io.StringIO(previous),delimiter='\t'));whole_count+=1
                empty=next(csv.DictReader(io.StringIO(call(new,[*flags,'--context-range',1e6,1e6+1,speed,c])),delimiter='\t'))
                assert empty.pop('md5')==c.stem and all(float(x)==0. for x in empty.values());empty_count+=1
                lo,hi=8.,21.
                summary=next(csv.DictReader(io.StringIO(call(new,[*flags,'--context-range',lo,hi,speed,c])),delimiter='\t'))
                ledger=list(csv.DictReader(io.StringIO(call(new,[*flags,'--events-range',lo,hi,speed,c])),delimiter='\t'))
                counts=Counter(r['event'] for r in ledger)
                assert all(counts[role]==int(summary[col]) for role,col in (
                    ('short_handoff','short_events'),('chord_core','chord_events'),('long_anchor','anchor_events')))
                for r in ledger:
                    assert r['md5']==c.stem
                    times=[float(v) for v in r['hit_times_s'].split(',')]
                    hits=[int(v) for v in r['hit_rows'].split(',')]
                    assert times==sorted(set(times)) and hits==sorted(set(hits)) and len(times)==len(hits)
                    assert lo<=times[-1]<hi and times[0]==float(r['start_s']) and times[-1]==float(r['end_s'])
                    assert int(r['starts_before_span'])==(times[0]<lo)
                    if r['event']=='long_anchor':
                        assert len(hits)==4 and len(r['from_lanes'])==1 and r['from_lanes']==r['to_lanes']
                        assert int(r['lane_last_hit'])-int(r['lane_first_hit'])==3
                        assert 1<=int(r['chain_first_hit'])==int(r['chain_last_hit'])-3<=int(r['chain_hits'])-3
                    elif r['event']=='chord_core':
                        assert set(r['from_lanes'])&set(r['to_lanes'])==set(r['common_lanes']) and len(r['common_lanes'])>=2
                    else:
                        assert set(r['from_lanes']).isdisjoint(r['to_lanes'])
                        assert int(r['from_end_row'])+1 in (int(r['to_begin_row']),int(r['to_begin_row'])+1)
                ledger_count+=1
    return dict(selected_ledger_check=selected_ledgers(private,dest,new),charts=7188,raw_clock_rate_pairs_per_version=2*len(paths),exact_frozen_tables=exact,
                revisions=receipts,original_binary_sha256=VERSIONS,new_binary_sha256=digest(new),
                actual_examples=[18,22,23,25],real_partition_cases=len(partition),disjoint_intervals_per_chart=11,
                tested_hand_configurations=12,maximum_relative_energy_error=max(float(r['max_energy_rel_error']) for r in partition),
                synthetic_checks=18,ledger_cases=ledger_count,previous_range_exact=legacy_count,whole_range_exact=whole_count,empty_range_zero=empty_count)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path);p.add_argument('context',type=Path)
    a=p.parse_args();r=verify(a.private.resolve(),a.context.resolve())
    (a.context/'summary.json').write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(r,indent=2))
