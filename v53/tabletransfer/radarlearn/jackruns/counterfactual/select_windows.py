"""점수·정답을 열지 않고 엄격 훈련 원곡에서 12타 실제 구절 하나씩 고정한다."""
import argparse
from collections import defaultdict
import csv
import hashlib
import itertools
import json
from pathlib import Path
import subprocess

def table(path):
    with path.open() as f:return list(csv.DictReader(f,delimiter='\t'))
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def rank(*parts):
    return hashlib.sha256(('/'.join(map(str,('OpenLR2-jackrun-controls-v1',*parts)))).encode()).hexdigest()
def windows(edges):
    keys=[i for i,e in enumerate(edges) if e[1]&127]
    # 한 행 안의 LN 시작/해제·지속과 사이의 스크래치 단독행도 제외한다.
    bad=[0]
    for _,m,on,off,before,after in edges:
        bad.append(bad[-1]+bool(m&128 or on or off or before or after))
    for i in range(1,len(keys)-12):
        lo,hi=keys[i],keys[i+11]
        if bad[hi+1]!=bad[lo]:continue
        ts=[edges[j][0] for j in keys[i:i+12]]
        gaps=[b-a for a,b in zip(ts,ts[1:])]
        if min(gaps)<=0 or max(gaps)>1.03*min(gaps):continue
        masks=[edges[j][1]&127 for j in keys[i:i+12]]
        usage=[sum(((m>>k)&1)<<j for j,m in enumerate(masks)) for k in range(7)]
        border=edges[keys[i-1]][1]|edges[keys[i+12]][1]
        for a in range(7):
            if border&(1<<a) or usage[a].bit_count()!=6:continue
            for b in range(a+1,7):
                if border&(1<<b) or usage[a]^usage[b]!=4095:continue
                yield i,a,b,ts[0],ts[-1],min(gaps),max(gaps)
def select(private,n):
    d=private/'radarlearn-20261204/data'
    work=private/'jackruns-20261204/counterfactual';work.mkdir(parents=True,exist_ok=True)
    cross=d/'external/old-crosswalk.tsv';ext=d/'external/charts.tsv'
    candidate=defaultdict(list);roles=defaultdict(set)
    external={r['family'] for r in table(ext)}
    for r in table(cross):
        roles[r['family']].add(r['old_role'])
        if r['old_role']=='train':candidate[r['family']].append(r['md5'])
    families=sorted((g for g in candidate if g not in external and roles[g]=={'train'}),key=lambda g:rank('family',g))
    dirs=[private/'tabletransfer/charts',private/'identifiability-sources/charts',private/'identifiability-sources/external']
    probe=private/'identifiability-events/extract'
    chosen=[];screened=0
    for g in families:
        # 원곡에서 해시로 차분 하나를 먼저 정하고, 구절 부재 시 해당 원곡을 건너뛴다.
        k=min(candidate[g],key=lambda k:rank('chart',g,k))
        source=next(folder/(k+'.bms') for folder in dirs if (folder/(k+'.bms')).exists())
        raw=source.read_bytes()
        if hashlib.md5(raw).hexdigest()!=k:raise ValueError('원본 MD5 불일치')
        dchart=json.loads(subprocess.check_output([probe,source]))
        screened+=1
        found=list(windows(dchart['edges']))
        if not found:continue
        i,a,b,start,end,gmin,gmax=min(found,key=lambda item:rank('window',g,k,*item[:3]))
        chosen.append(dict(md5=k,family=g,path=str(source),sha256=hashlib.sha256(raw).hexdigest(),
                           row=i,a=a,b=b,start=start,end=end,min_gap=gmin,max_gap=gmax,
                           qualifying_windows_pairs=len(found)))
        if len(chosen)==n:break
    if len(chosen)!=n:raise ValueError('요청한 원곡 수보다 적음')
    out=dict(target=n,eligible_families=len(families),screened_families=screened,old_sha=digest(cross),
             external_sha=digest(ext),probe_sha=digest(probe),selected=chosen)
    saved=work/'windows.json';content=json.dumps(out,indent=2)+'\n'
    if saved.exists() and saved.read_text()!=content:raise ValueError('다른 표본이 이미 동결됨')
    saved.write_text(content);print(n,'원곡 고정, 검토 원곡',screened,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path)
    p.add_argument('--families',type=int,default=48);args=p.parse_args();select(args.private,args.families)
