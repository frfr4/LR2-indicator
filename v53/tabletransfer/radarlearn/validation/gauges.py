"""실제 게임의 게이지 두 열과 BEST 대조를 동결 레이더 네 개의 출력과 분리해 검산한다."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import hashlib
import gzip
import json
import inspect
import os
from pathlib import Path
import subprocess
import sys

for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'

import numpy as np

HERE=Path(__file__).resolve().parent
TABLE=HERE.parents[1]
sys.path.insert(0,str(TABLE))
import anchor_best as best

AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')
TRACKS=('delta','multiaxis','phrases','returns')
CPP=r"""
#include "model44.hpp"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <sstream>
using namespace chart_radar;
int main() try {
    std::cout<<std::setprecision(17);
    for(std::string line;std::getline(std::cin,line);) {
        std::istringstream in(line); std::string file;
        if(!std::getline(in,file,'\t')) return 2;
        auto path=std::filesystem::path(file); auto md=path.stem().string();
        RadarTempo tempo;
        auto chart=decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&tempo);
        if(chart.notes.empty()) return 3;
        const auto m=v44::measure(chart,tempo);
        const auto raw=v53::player_s::estimate(m,chart.judgeRank,v53::conversion::neutralActions(m));
        const auto lamps=v44::chartLamps(m,chart.judgeRank);
        auto scores=v44::scores(m);
        unsigned changes=0;
        for(size_t track=0;track<4;++track) {
            auto projected=scores;
            for(size_t j=0;j<8;++j) {
                double v;
                if(!(in>>v)||!std::isfinite(v)) return 4;
                projected[detailOrder[j]]=v;
            }
            changes+=projected!=scores;
            // The catalog performs this call separately from assigning result.scores.
            const auto after=v44::chartLamps(m,chart.judgeRank);
            if(after.easy!=lamps.easy || after.hard!=lamps.hard) return 5;
        }
        const bool available=!(m.gaugeFlags&8);
        std::cout<<md<<'\t'<<available<<'\t'<<(available?raw[0]:-1.)<<'\t'<<raw[1]
                 <<'\t'<<lamps.easy<<'\t'<<lamps.hard<<'\t'<<changes<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:1;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 6;}
"""


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def save(path,obj):
    temp=path.with_suffix('.partial')
    temp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')
    temp.replace(path)


def read(path):
    with path.open() as f:return list(csv.DictReader(f,delimiter='\t'))


def native(private):
    ext=private/'radarlearn-20261204/data/external'
    ledger={}
    for p in (private/'tabletransfer/native.tsv',ext/'native.tsv'):
        for r in read(p):
            k=r['md5']
            if k in ledger:raise ValueError('원본 이력과 신규의 MD5 중복')
            ledger[k]=(int(float(r['gauge_easy_available'])),float(r['s_easy']),float(r['s_hard']))
    if len(ledger)!=7188:raise ValueError('게이지 전수 범위 변경')
    return ledger


def direct(private,openlr,workspace,workers):
    root=private/'radarlearn-20261204'
    native_values=native(private)
    external = root/'data/external'
    paths={r['md5']:external/r['bms'] for r in read(external/'physical-relative.tsv')}
    for dir in (private/'tabletransfer/charts',private/'identifiability-sources/charts',private/'identifiability-sources/external'):
        for p in dir.glob('*.bms'):paths.setdefault(p.stem,p)
    profiles={}
    hashes={}
    for tr in TRACKS:
        chart={}
        for fn in ('predictions.tsv','external-predictions.tsv'):
            p=root/tr/fn;rows=read(p);hashes[tr+'/'+fn]=sha(p)
            if any(r['md5'] in chart for r in rows):raise ValueError('중복 키')
            chart.update({r['md5']:[r[k] for k in AXES] for r in rows})
        if set(chart)!=set(native_values):raise ValueError('후보 범위 불일치 '+tr)
        profiles[tr]=chart
    cpp=workspace/'gauges.cpp';cpp.write_text(CPP)
    src=openlr/'LR2/chart_radar'
    exe=workspace/'gauges'
    subprocess.run(['c++','-O2','-std=c++17','-I'+str(src),'-I'+str(openlr/'dep/sqlite'),str(cpp),'-l:libsqlite3.so.0','-o',exe],check=True)
    domain=sha(exe)+hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    cache=workspace/'direct'/domain
    cache.mkdir(parents=True,exist_ok=True)
    keys=sorted(native_values)
    def batch(start):
        ids=keys[start:start+32]
        out=cache/(str(start)+'.tsv')
        if not out.exists():
            lines=[]
            for k in ids:
                p=paths[k]
                if hashlib.md5(p.read_bytes()).hexdigest()!=k:raise ValueError('MD5 불일치 '+k)
                lines.append('\t'.join([str(p),*[cell for tr in TRACKS for cell in profiles[tr][k]]]))
            raw=subprocess.check_output([exe],input='\n'.join(lines)+'\n',text=True)
            temp=out.with_suffix('.partial');temp.write_text(raw);temp.replace(out)
        v=[r.split() for r in out.read_text().splitlines()]
        if [r[0] for r in v]!=ids:raise ValueError('직접 계산 행 불일치')
        return v
    with ThreadPoolExecutor(max_workers=workers) as pool:
        measured=[r for block in pool.map(batch,range(0,len(keys),32)) for r in block]
    changed=0;max_delta=0.;display_errors=0;easy_missing=0;negative=0
    for md,valid,e,h,disp_e,disp_h,affected in measured:
        avail,old_e,old_h=native_values[md]
        if int(valid)!=avail:raise ValueError('게이지 플래그 불일치')
        max_delta=max(max_delta,abs(float(e)-old_e),abs(float(h)-old_h))
        hundredths=lambda x:np.copysign(np.floor(abs(x)*100+.5),x)/100
        display_errors+=int(float(disp_e)!=(-1. if not avail else hundredths(old_e)))+int(float(disp_h)!=hundredths(old_h))
        changed+=int(affected);easy_missing+=int(not avail);negative+=int(avail and old_e<0)
    if max_delta!=0. or display_errors:raise ValueError((max_delta,display_errors))
    return dict(md5_checked=len(keys),base=6420,extra=768,raw_gauge_cells=2*len(keys),
                after_score_replacement_comparisons=2*len(keys)*len(TRACKS),display_mismatches=display_errors,
                max_native_raw_error=max_delta,changed_score_packets=changed,possible_score_packets=len(keys)*4,
                easy_unavailable=easy_missing,easy_valid_negative=negative,source_sha256={f:sha(src/f) for f in ('catalog.hpp','model44.hpp','gauge_s.hpp','clear_estimate.hpp')},
                predictions_sha256=hashes,exe_sha256=sha(exe))


def replay_best(private,workspace):
    root=private/'tabletransfer'
    prep=private/'repro/run'
    roots=list(root.glob('anchor-transfer/*/*/select-oof.npz'))
    if len(roots)!=1:raise ValueError('강건 검산용 직전 OOF를 특정하지 못함')
    frozen,fam=best.read_dev(root,roots[0].parent)
    keys=frozen['select'][0];raw=native(private)
    g=np.array([[raw[k][1] if raw[k][0] else np.nan,raw[k][2]] for k in keys])
    u,idx,lamps=best.support(prep,keys)
    ref=best.curve.official_entries(prep/'entries.json')
    mapping=np.array(json.loads((prep/'mapping.json').read_bytes()))
    manifest=json.loads((root/'nested-s/manifest.json').read_bytes())
    reference=json.loads((TABLE/'results/anchor-best.json').read_bytes())
    reports={}
    largest=0.;fitted=0;npz=workspace/'best'
    index=hashlib.sha256((inspect.getsource(replay_best)+sha(root/'native.tsv')+sha(TABLE/'anchor_best.py')+
                         sha(prep/'observations.zip')+sha(prep/'entries.json')+sha(prep/'mapping.json')+
                         sha(root/'nested-s/manifest.json')+sha(TABLE/'results/anchor-best.json')).encode()).hexdigest()
    npz=npz/index;npz.mkdir(parents=True,exist_ok=True)
    for rep in ('select','confirm'):
        md,original=frozen[rep]
        if not np.array_equal(keys,md):raise ValueError('평가 순서 변경')
        # Compare the historical family-nested S to today's product S, at both raw and displayed precision.
        scores=np.stack((original[:,:,0],g,np.copysign(np.floor(np.abs(g)*100+.5),g)/100),axis=2)
        if np.any(np.isfinite(scores[:,:,0])&~np.isfinite(g)):raise ValueError('원본 게이지 결측이 분모를 바꿈')
        reports[rep]={}
        for j,gauge in enumerate(('easy','hard')):
            files=[]
            for f in range(4):
                tag=rep+str(f)
                tr,va=best.aligned_masks(root,tag,md,fam,original,manifest)
                p=npz/(tag+'-'+gauge+'.npz')
                if not p.exists():
                    result=best.one(gauge,j,md,fam,tr,va,scores,ref,mapping,u,idx,lamps,rep=='select' and f==0)
                    tmp=p.with_suffix('.partial')
                    with tmp.open('wb') as out:np.savez_compressed(out,**result)
                    tmp.replace(p);fitted+=1
                files.append(p)
            stats=best.aggregate(files,fam)['by_scope']
            scoped={}
            for name,s in stats.items():
                expected=reference['partitions'][rep][gauge]['by_scope'][name]
                if any(s[k]!=expected[k] for k in ('records','charts','families','players')):raise ValueError('BEST 분모 변경')
                for method in ('record_brier','chart_brier'):
                    largest=max(largest,abs(s[method]['S']-expected[method]['S']))
                scoped[name]=dict(records=s['records'],charts=s['charts'],players=s['players'],families=s['families'],
                                  record_brier_nested_s=s['record_brier']['S'],record_brier_product_s=s['record_brier']['matched'],
                                  record_brier_product_display=s['record_brier']['candidate'],chart_brier_nested_s=s['chart_brier']['S'],
                                  chart_brier_product_s=s['chart_brier']['matched'])
            reports[rep][gauge]=scoped
    if largest!=0.:raise ValueError('과거 BEST 기준값과 불일치')
    print('이번 실행의 지력 재추정',fitted,flush=True)
    return dict(charts=len(keys),families=len(set(fam)),raw_records=len(idx),distinct_partitions=2,folds_each=4,
                ability_calibrations=16,searches=0,held_family_poison_replays=2,archived_nested_brier_max_error=largest,
                fingerprint=index,partitions=reports)


def official_808(private):
    ledger=native(private)
    with gzip.open(TABLE.parent/'generalize/results/lamps.tsv.gz','rt') as f:
        rows=[r for r in csv.DictReader(f,delimiter='\t') if r['development']=='0']
    if len(rows)!=808:raise ValueError('과거 보호 표본 수가 다름')
    def cents(text):
        scaled=Decimal(text)*100
        if scaled!=scaled.to_integral_value():raise ValueError('공개값이 0.01 단위가 아님')
        return int(scaled)
    selected={}
    for name,columns in [('easy',('reference_easy',)),('hard',('reference_hard',)),('gap',('reference_easy','reference_hard'))]:
        labeled=[r for r in rows if all(r[c]!='NA' for c in columns)]
        refs=np.array([[cents(r[c]) if r[c]!='NA' else 0
                        for c in ('reference_easy','reference_hard')] for r in labeled])
        if name in ('easy','gap') and any(not ledger[r['md5']][0] for r in labeled):raise ValueError('공개 EASY와 비가용')
        old=np.array([[cents(r[c]) for c in ('S_easy','S_hard')] for r in labeled])
        product=np.array([[int(np.copysign(np.floor(abs(v)*100+.5),v)) for v in ledger[r['md5']][1:]] for r in labeled])
        select=lambda a:a[:,1]-a[:,0] if name=='gap' else a[:,int(name=='hard')]
        truth=select(refs);ref=refs[:,int(name!='easy')]
        def stats(z,take):
            d=np.abs(select(z)-truth)[take];r=ref[take]
            return dict(n=len(d),mae=float(d.mean()/100),median=float(np.median(d)/100),
                        p90=float(np.quantile(d,.90)/100),worst=float(d.max()/100),
                        strict=int(sum(d<np.where(r<2500,30,20))) if name!='gap' else None) if len(d) else dict(n=0)
        subsets={'all':np.ones(len(ref),bool)}
        if name!='gap':
            subsets.update(below25=ref<2500,from25_to28=(ref>=2500)&(ref<=2800),
                           from3_to26=(ref>=300)&(ref<=2600),below3=ref<300,above26=ref>2600)
        selected[name]={s:{'historical_clock_S':stats(old,m),'actual_bms_S_and_all_four':stats(product,m),
                           'changed_from_clock_to_bms':int(np.sum((select(old)!=select(product))&m))}
                        for s,m in subsets.items()}
        if name!='gap':
            raw_values=[ledger[r['md5']][1+int(name=='hard')] for r in labeled]
            raw_pass=[];at_boundary=[];near_boundary=[]
            for raw_value,official in zip(raw_values,truth):
                # n/d is the exact binary64 value received from the C++ output.
                # Multiply by 100 before comparing with the integer public cutoff.
                n,d=raw_value.as_integer_ratio()
                gap=abs(100*n-int(official)*d)-(30 if official<2500 else 20)*d
                raw_pass.append(gap<0);at_boundary.append(gap==0)
                near_boundary.append(abs(gap)*10**10<=d)  # 1e-12 in chart stars
            raw_pass=np.asarray(raw_pass)
            display_pass=abs(select(product)-truth)<np.where(ref<2500,30,20)
            for key,m in subsets.items():
                selected[name][key]['raw_strict_diagnostic']=dict(
                    raw_pass=int(sum(raw_pass&m)),display_pass=int(sum(display_pass&m)),
                    raw_only=int(sum(raw_pass&~display_pass&m)),
                    display_only=int(sum(~raw_pass&display_pass&m)),
                    exact_raw_threshold=int(sum(np.asarray(at_boundary)&m)),
                    within_1e_minus_12_star_of_threshold=int(sum(np.asarray(near_boundary)&m)))
    return dict(held_charts=len(rows),eligibility='같은 808에서 실제 공개 정답이 있는 차분만, 표시 0.01단위 엄격 미만',comparisons=selected)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['direct','best','report'])
    parser.add_argument('private',type=Path)
    parser.add_argument('openlr',type=Path)
    parser.add_argument('workspace',type=Path)
    parser.add_argument('--workers',type=int,default=2)
    args=parser.parse_args()
    private=args.private.resolve();where=args.workspace.resolve()
    where.mkdir(parents=True,exist_ok=True)
    if args.stage=='direct':save(where/'direct.json',direct(private,args.openlr.resolve(),where,args.workers))
    elif args.stage=='best':save(where/'best.json',replay_best(private,where))
    else:
        decision=json.loads((TABLE.parent/'generalize/results/decision.json').read_bytes())
        save(where/'gauges.json',dict(direct=json.loads((where/'direct.json').read_bytes()),
             best=json.loads((where/'best.json').read_bytes()),historical_808={k:v[0] for k,v in decision['comparison'].items() if k.endswith('_mae')},
             official_808=official_808(private),gauge_candidates_fitted=0,model='v53S'))
