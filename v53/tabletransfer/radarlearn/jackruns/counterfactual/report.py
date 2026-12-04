"""원곡당 하나의 대칭 평균 차이를 집계하고 입력 불변량과 원배치 S 재현을 검산한다."""
import argparse
from collections import Counter
import csv
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import numpy as np

ORDERS=('1234567','7654321','1357246','6427531','1324657','7564231')
PATTERNS=('3333','4224','5115')
AXES=('JACK','TECH','CHORD')
SECTIONS=('piece','whole')
EPS=1e-8
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def metrics(vals):
    x=np.asarray(vals,dtype=float)
    if not len(x):return {'n':0}
    return {'n':len(x),'lower':int(sum(x< -EPS)),'equal':int(sum(abs(x)<=EPS)),'higher':int(sum(x>EPS)),
            'abs_change_at_least_one_point':int((abs(x)>=1.).sum()),'abs_change_under_half_cent':int((abs(x)<.005).sum()),
            'p10':float(np.quantile(x,.1)),'median':float(np.median(x)),'p90':float(np.quantile(x,.9)),
            'min':float(x.min()),'max':float(x.max()),'mean':float(x.mean())}
def verify_pattern(edges,chart,win):
    heads=[(t,m) for t,m,*_ in edges if m&127]
    i,a,b=win['row'],win['a'],win['b']
    t,m=zip(*heads[i:i+12]);which=(1<<a)|(1<<b)
    assert t[0]==win['start'] and t[-1]==win['end']
    assert not ((heads[i-1][1]|heads[i+12][1])&which)
    assert all((v&which).bit_count()==1 for v in m) and sum(bool(v&(1<<a)) for v in m)==6
    assert not any((mask&128 or started or off or before or after) for time,mask,started,off,before,after in edges if t[0]<=time<=t[-1])
    notes=chart['notes']
    wanted=[n for n in notes if t[0]<=n[1]<=t[-1] and n[0] in (a,b)]
    assert len(wanted)==12 and all(n[4] and n[1]==n[2] for n in wanted)
    assert all(v==time for v,time in zip(sorted(n[1] for n in wanted),t))
    for code in PATTERNS:
        for flip in (0,1):
            slots=[(a,b)[(j+flip)%2] for j,s in enumerate(code) for _ in range(int(s))]
            assert len(slots)==12 and slots.count(a)==slots.count(b)==6
            assert sum(l==r for l,r in zip(slots,slots[1:]))==8
            changed=[(v&~which)|(1<<s) for v,s in zip(m,slots)]
            assert all(p.bit_count()==q.bit_count() and p&~which==q&~which for p,q in zip(m,changed))
    other=[v&~which for v in m]
    return {'other_heads':sum(v.bit_count() for v in other),'accompanied_rows':sum(bool(v) for v in other),
            'other_changes':sum(a!=b for a,b in zip(other,other[1:])),
            'gap_spread_us':(win['max_gap']-win['min_gap'])*1e6}
def report(private):
    work=private/'jackruns-20261204/counterfactual';manifest=work/'windows.json'
    m=json.loads(manifest.read_text())
    config=hashlib.sha256((sha(manifest)+sha(work/'probe')).encode()).hexdigest()
    folder=work/'scores'/config
    n=len(m['selected']);data=np.full((n,6,3,2,2,3),np.nan);basis=np.empty((n,6,2,3));meta=[]
    with (private/'tabletransfer/native.tsv').open() as f:
        native={r['md5']:[float(r['axis_'+a.lower()]) for a in AXES] for r in csv.DictReader(f,delimiter='\t')}
    for h,r in enumerate(m['selected']):
        chart=json.loads(subprocess.check_output([private/'identifiability-events/extract',r['path']]))
        meta.append(verify_pattern(chart['edges'],chart,r))
        for line in (folder/(r['md5']+'.tsv')).read_text().splitlines():
            key,order,kind,flip,*raw=line.split('\t')
            if key!=r['md5']:raise ValueError('차분 ID 불일치')
            v=np.array(raw,float).reshape(2,3);j=ORDERS.index(order)
            if kind=='source':basis[h,j]=v
            else:data[h,j,PATTERNS.index(kind),int(flip)]=v
        if not np.array_equal(np.floor(100*basis[h,0,1]+.5)/100,native[r['md5']]):
            raise ValueError('전곡 원배치 S 재현 불일치')
    assert np.isfinite(data).all() and np.isfinite(basis).all()
    same_hand=np.array([[(o.index(str(r['a']+1))<3)==(o.index(str(r['b']+1))<3) for o in ORDERS] for r in m['selected']])
    other=np.array([r['other_heads'] for r in meta])
    changes=np.array([r['other_changes'] for r in meta])
    filled=np.array([r['accompanied_rows'] for r in meta])
    out=dict(eligible_families=m['eligible_families'],screened_families=m['screened_families'],charts=n,
             input_files={'strict_crosswalk':m['old_sha'],'external':m['external_sha'],'native':sha(private/'tabletransfer/native.tsv'),
              'edge_extractor':m['probe_sha'],'manifest':sha(manifest),'cpp':sha(work/'probe')},
             physical={'families':len({r['family'] for r in m['selected']}),'unaccompanied':int((other==0).sum()),
                       'constant_accompaniment':int(((other>0)&(changes==0)).sum()),'changing_accompaniment':int((changes>0).sum()),
                       'accompanied_every_row':int((filled==12).sum()),'changing_every_transition':int((changes==11).sum()),
                       'isochronous_within_2us':sum(v['gap_spread_us']<=2.00001 for v in meta),
                       'source_min_gap_ms':min(r['min_gap'] for r in m['selected'])*1000,
                       'source_max_gap_ms':max(r['max_gap'] for r in m['selected'])*1000,
                       'same_hand_original_layout':int(same_hand[:,0].sum()),
                       'whole_original_display_checks':n*3,'scores':int(data.size+basis.size)},
             mean_both_starts={},geometry={},direction_sensitivity={})
    avg=data.mean(axis=3)
    out['original_layout_median_scores']={}
    for label,measures in [('source',basis[:,0]),*[(pat,avg[:,0,pidx]) for pidx,pat in enumerate(PATTERNS)]]:
        out['original_layout_median_scores'][label]={sec:dict(zip(AXES,np.median(measures[:,k,:],axis=0).tolist())) for k,sec in enumerate(SECTIONS)}
    for ref,new in ((0,1),(0,2),(1,2)):
        key=f'{PATTERNS[new]}-{PATTERNS[ref]}'
        delta=avg[:,:,new]-avg[:,:,ref]
        out['mean_both_starts'][key]={
            o:{s:{a:metrics(delta[:,j,k,l]) for l,a in enumerate(AXES)} for k,s in enumerate(SECTIONS)} for j,o in enumerate(ORDERS)}
        diff=data[:,:,new]-data[:,:,ref]
        direct={}
        for k,s in enumerate(SECTIONS):
            direct[s]={}
            for axis,a in enumerate(AXES):
                d=delta[:,:,k,axis]
                start=diff[:,0,:,k,axis]
                direct[s][a]={
                    'opposite_sign_by_start_original':int((((start[:,0]>EPS)&(start[:,1]<-EPS))|((start[:,1]>EPS)&(start[:,0]<-EPS))).sum()),
                    'opposite_sign_by_layout_after_mean':int(((d.max(axis=1)>EPS)&(d.min(axis=1)<-EPS)).sum()),
                    'symmetric_absolute_difference_median':float(np.median(abs(start[:,0]-start[:,1]))),
                    'piece_whole_opposite_original':int(((delta[:,0,0,axis]*delta[:,0,1,axis]<0)&(np.abs(delta[:,0,:,axis]).min(axis=1)>EPS)).sum())}
        out['direction_sensitivity'][key]=direct
        if key=='5115-3333':
            cohorts={'same_hand':same_hand[:,0],'opposite_hands':~same_hand[:,0],
                     'accompaniment_changes':changes>0,'accompaniment_constant_or_absent':changes==0,
                     'all_rows_have_other_keys':filled==12,'some_rows_without_other_keys':filled<12,
                     'all_other_masks_change':changes==11,'some_other_masks_repeat':changes<11}
            out['geometry']={g:{s:{a:metrics(delta[mask,0,k,l]) for l,a in enumerate(AXES)} for k,s in enumerate(SECTIONS)} for g,mask in cohorts.items()}
    # 개별 파생 채보와 MD5별 출력은 private 안에서만 재조립한다.
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path)
    print(json.dumps(report(p.parse_args().private),indent=2,allow_nan=False))
