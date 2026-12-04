"""정답 열을 쓰지 않고 7키 원본의 구간별 건반 처리량·엇갈림·짧은 연타 인계를 비교한다."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE=Path(__file__).resolve().parent
RL=HERE.parents[2]/'radarlearn'
sys.path.insert(0,str(RL/'jackruns/sources'))
from build import groups
sys.path.insert(0,str(RL/'jackruns'))
import importlib.util
spec=importlib.util.spec_from_file_location('existing_chart_paths',RL/'jackruns/extract.py')
known=importlib.util.module_from_spec(spec);spec.loader.exec_module(known)

TARGETS=('0d1128a834e2aeb4dc0b31fa9d2dbbc2','fb311b248584d57fbff14299d8dcfd47')
ORDERS=('1234567','7654321','1357246','6427531','1324657','7564231')
SETTING=[(8,0,18,75),(4,0,18,75),(12,0,18,75),(8,4,18,75),(8,0,15,75),(8,0,21,75),(8,0,18,55),(8,0,18,95)]


def read(p):
    with p.open() as f:return list(csv.DictReader(f,delimiter='\t'))


def strict_set(p):
    d=p/'radarlearn-20261204/data';sp=read(p/'tabletransfer/splits.tsv')
    old=read(d/'external/old-crosswalk.tsv');ext=read(d/'external/charts.tsv')
    train=groups(d)['train']
    parent={}
    def find(x):
        parent.setdefault(x,x)
        while x!=parent[x]:parent[x]=parent[parent[x]];x=parent[x]
        return x
    for tag,rows in [('T',sp),('R',old+ext)]:
        for r in rows:
            a=find('M'+r['md5']);b=find(tag+r['family'])
            if a!=b:parent[b]=a
    exclude={find('M'+r['md5']) for r in sp if r['role'] not in ('historical_train','new_train') or '4' in r['blocked_folds'].split(',')}
    exclude.update(find('M'+r['md5']) for r in old if r['md5'] not in train)
    exclude.update(find('M'+r['md5']) for r in ext)
    eligible={r['md5']:find('M'+r['md5']) for r in sp if r['md5'] in train and r['old_fold'] in ('0','1','2','3') and find('M'+r['md5']) not in exclude}
    # The presentation order file contains only chart identifiers, without lamp answers.
    pairs=json.loads((p/'gauge-blind-pairs-20261204/presented.json').read_text())['order']
    assert tuple(pairs[1])==TARGETS and len(pairs)==3
    exp={find('M'+k) for ab in pairs for k in ab}
    assert all(k in eligible for k in TARGETS)
    return eligible,{k:f for k,f in eligible.items() if f not in exp}


def q(x,f):return float(np.quantile(x,f))


def summarize(a,detail=False):
    t=a[:,0];beat=a[:,1];m=a[:,2].astype('i4');elapsed=t-t[0];duration=float(elapsed[-1])
    n=np.array([int(k).bit_count() for k in m]);projected=a[:,18]>0;recurring=a[:,19].astype(bool)
    short,core,anchor=a[:,3:6].astype('i4').T
    dt=np.r_[np.inf,np.diff(t)];db=np.r_[np.inf,np.diff(beat)]
    last=np.r_[0,m[:-1]];lastn=np.r_[0,n[:-1]]
    apart=((last&m)==0)&((lastn==1)|(n==1))&(db>=-1.e-8)&(db<=.25+1.e-8)&(dt>0)
    def flow(ms):return apart&(dt<=ms/1000+1.e-10)
    fast=flow(75);sing=fast&(n==1)&(lastn==1)
    triples=sing&np.r_[False,sing[:-1]]
    per={}
    primary=[]
    for w,off,hps,ms in SETTING if detail else SETTING[:1]:
        width=math.floor((duration-off)/w+1e-12)
        if width<1:continue
        left=off+np.arange(width)*w;right=left+w
        l=np.searchsorted(elapsed,left);r=np.searchsorted(elapsed,right)
        def binned(v):
            cum=np.r_[0,np.cumsum(v,dtype='i8')];return cum[r]-cum[l]
        heads=binned(n);fl=binned(flow(ms));sh=binned(short);co=binned(core);an=binned(anchor)
        dense=heads>=hps*w;do=fl>=.5*w;te=sh>=.25*w
        projected_count=binned(projected);recurring_count=binned(recurring)
        mixed=dense&do&te
        longest=run=0;start=end=0
        for idx,hit in enumerate(mixed):
            run=run+1 if hit else 0
            if run>longest:longest=run;end=idx+1;start=end-run
        name=f'{w}/{off}/{hps}/{ms}'
        per[name]=dict(bins=width,dense=int(dense.sum()),split=int(do.sum()),handoff=int(te.sum()),both=int((do&te).sum()),
                        mixed=int(mixed.sum()),dense_split=int((dense&do).sum()),projected_mixed=int((dense&do&(projected_count>=.25*w)).sum()),recurring_mixed=int((dense&do&(recurring_count>=.25*w)).sum()),dense_neither=int((dense&~(do|te)).sum()),mixed_fraction=float(mixed.mean()),
                        longest_mixed_s=longest*w,span=([float(t[0]+left[start]),float(t[0]+right[end-1])] if longest else []))
        if (w,off,hps,ms)==SETTING[0]:
            p90=q(heads/w,.90)
            if detail:
                primary=[dict(from_s=round(float(t[0]+l0),5),to_s=round(float(t[0]+r0),5),heads=int(h),split=int(f0),
                              handoff=int(s),chord_core=int(c),anchor=int(an0),projected=int(pr),recurring=int(rc)) for l0,r0,h,f0,s,c,an0,pr,rc in zip(left,right,heads,fl,sh,co,an,projected_count,recurring_count)]
    if not per:raise ValueError('원본이 기본 구간 길이보다 짧음')
    first=per['8/0/18/75']
    out=dict(heads=int(n.sum()),seconds=duration,heads_s=float(n.sum()/duration),p90_heads_s=p90,rows=len(m),
             chord_head_share=float(n[n>1].sum()/n.sum()),split75=int(fast.sum()),split_s=float(fast.sum()/duration),
             short=int(short.sum()),short_s=float(short.sum()/duration),core=int(core.sum()),anchor=int(anchor.sum()),
             projected=int(projected.sum()),recurring=int(recurring.sum()),projected_s=float(projected.sum()/duration),recurring_s=float(recurring.sum()/duration),
             triple=int(triples.sum()),split20=int(flow(20).sum()),mixed=first['mixed_fraction'],dense=first['dense']/first['bins'])
    if detail:
        hand={}
        for i,s in enumerate(ORDERS):
            leftmask=sum(1<<(int(k)-1) for k in s[:3]);rightmask=127^leftmask
            same=((m&leftmask)!=0)&((last&leftmask)!=0)|((m&rightmask)!=0)&((last&rightmask)!=0)
            hand[s]=dict(solo_fast=int(sing.sum()),solo_same_hand=int((sing&same).sum()),
                short_hand_keyboard=int(a[:,6+2*i].sum()),short_hand_controller=int(a[:,7+2*i].sum()))
        phases=[]
        edge=np.linspace(0,duration,4)
        for i in range(3):
            use=(elapsed>=edge[i])&((elapsed<edge[i+1]) if i<2 else (elapsed<=edge[i+1]))
            phases.append(dict(heads_s=float(n[use].sum()/(duration/3)),split_s=float(fast[use].sum()/(duration/3)),short_s=float(short[use].sum()/(duration/3))))
        fast_counts={str(ms):int(flow(ms).sum()) for ms in (20,55,75,95)}
        intervals=np.round(1000*dt[flow(95)&~flow(75)],1)
        unique,count=np.unique(intervals,return_counts=True)
        band={str(float(u)):int(v) for u,v in zip(unique,count)}
        out.update(fast_counts=fast_counts,ms75to95=band,absolute_first_s=float(t[0]),absolute_last_s=float(t[-1]),windows=primary,conditions=per,layouts=hand,
                   time_thirds=phases)
    return out


def run(p,out):
    allmembers,controls=strict_set(p);paths=known.input_paths(p)
    ids=sorted(set(controls)|set(TARGETS));data={}
    with tempfile.TemporaryFile(mode='w+') as feed:
        for k in ids:
            if hashlib.md5(paths[k].read_bytes()).hexdigest()!=k:raise ValueError('원본 지문 불일치')
            feed.write(str(paths[k])+'\n')
        feed.seek(0)
        with subprocess.Popen([out/'rows'],stdin=feed,stdout=subprocess.PIPE,text=True) as child:
            for k in ids:
                marker,md,n=child.stdout.readline().split();assert marker=='@' and md==k
                matrix=np.array([np.fromstring(child.stdout.readline(),sep=' ') for _ in range(int(n))])
                assert matrix.shape==(int(n),20)
                data[k]=summarize(matrix,k in TARGETS)
            if child.stdout.read() or child.wait()!=0:raise ValueError('추출 오류')
    metrics=('heads_s','p90_heads_s','split_s','short_s','chord_head_share','dense','mixed','projected_s','recurring_s')
    result={'strict_eligible_charts':len(allmembers),'strict_eligible_families':len(set(allmembers.values())),
            'peer_pool_charts':len(controls),'peer_pool_families':len(set(controls.values())),
            'peer_pool_sha256':hashlib.sha256('\n'.join(sorted(controls)).encode()).hexdigest(),'targets':{}}
    for role,k in zip('AB',TARGETS):
        item=data[k]
        def distance(m):
            other=data[m]
            return sum(abs(math.log(item[name]/other[name])) for name in ('heads','seconds','p90_heads_s'))
        used=set();selected=[]
        for m in sorted(controls,key=lambda v:(distance(v),v)):
            if controls[m] in used:continue
            used.add(controls[m]);selected.append(m)
            if len(used)==12:break
        ref={x:{'p25':q([data[m][x] for m in selected],.25),'median':q([data[m][x] for m in selected],.5),
                'p75':q([data[m][x] for m in selected],.75),'at_or_below_target':sum(data[m][x]<=item[x] for m in selected)} for x in metrics}
        result['targets'][role]=dict(md5=k,chart=item,matched=ref,
                matched_ids=selected,nearest={m:{x:data[m][x] for x in metrics} for m in selected[:3]})
    result['peer_reuse']=len(set(result['targets']['A']['matched_ids'])&set(result['targets']['B']['matched_ids']))
    result['family_reuse']=len({controls[k] for k in result['targets']['A']['matched_ids']}&{controls[k] for k in result['targets']['B']['matched_ids']})
    (out/'charts.json').write_text(json.dumps(data,ensure_ascii=False)+'\n')
    (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('private',type=Path);ap.add_argument('out',type=Path)
    a=ap.parse_args();r=run(a.private.resolve(),a.out.resolve())
    print('원본',r['peer_pool_charts']+2)
