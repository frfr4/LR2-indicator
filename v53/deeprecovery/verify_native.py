"""고정 EASY의 네이티브 계산과 26개 입력의 TOTAL 회귀를 검산한다."""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from movement_inputs import HERE,V53,common
from gauge_controls import check_m


def edit(body,old,new):
    if body.count(old)!=1: raise ValueError(f'검사 어댑터 문맥이 달라졌습니다: {old}')
    return body.replace(old,new)


def build(original,edits,name,work,source):
    body='#include "native.hpp"\n'+original.read_text()
    for before,after in edits: body=edit(body,before,after)
    cpp=work/(name+'.cpp');cpp.write_text(body)
    dest=work/name
    subprocess.run(['c++','-std=c++17','-O2','-I'+str(HERE),'-I'+str(source/'LR2/chart_radar'),
                    '-I'+str(source/'dep/sqlite'),str(cpp),os.getenv('SQLITE_LIB','-lsqlite3'),'-o',str(dest)],check=True)
    return dest


def main():
    root=Path(sys.argv[1]).resolve()
    source=Path(os.environ['OPENLR2']).resolve()
    experiment=root.parent if root.name=='exact' else root
    record=json.loads((root/'model.json').read_text())
    frozen_weights=root/record['weights_file']
    assert hashlib.sha256(frozen_weights.read_bytes()).hexdigest()==record['weights_sha256']
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        work=Path(tmp)
        wp=work/'weights.txt'
        with np.load(frozen_weights) as stored, wp.open('w') as out:
            print(len(stored['centers']),file=out)
            price_weights = record['params']['price']
            if len(price_weights)==3: price_weights=np.repeat(price_weights,7)
            assert len(price_weights)==21
            np.savetxt(out,[price_weights],fmt='%.17g')
            for key in ('mean','scale','centers','alpha','price'):
                np.savetxt(out,np.atleast_2d(stored[key]),fmt='%.17g')
        # Use S's untouched raw measurement and decoding paths. Only the
        # research outputs of the throwaway binaries are replaced.
        src=V53/'fingering'
        mass=build(src/'replay_s.cpp',[
            ('if(argc!=7)return 1;', 'if(argc!=9)return 1; deep_recovery::Model candidate(argv[7]); auto caps=read<108>(argv[8]);'),
            ('if(m.total<50.)z[0]=-1.;','''z[0]=candidate.easy(m,m.judgeRank,u,caps.at(id));
            v53::conversion::Input basis{};
            v53::conversion::estimate(m,m.judgeRank,u,&basis);
            namespace e=v53::player_s::weights::easy;
            const auto& blend=v53::player_s::weights::blend;
            const auto nativeEasy=v53::player_s::evaluate(v53::player_s::encode(m,basis.easy,false),basis.ec,blend[0],e::mean,e::scale,e::quantum,e::center,e::alpha,e::cost);
            const double nativePart=(1.-blend[2])*nativeEasy.stars-blend[2]*nativeEasy.advantage;
            if(m.total<50.)z[0]=-1.;'''),
            ("<<prior[0]<<'\\t'<<prior[1]","<<nativePart<<'\\t'<<prior[1]")],
            'all',work,source)
        rows=work/'native.tsv'
        with Path('universe.tsv').open() as fi,rows.open('w') as fo:
            subprocess.run([mass,'rich.tsv','rtrace.tsv','s_hands.tsv','qold.tsv','sequence_s.tsv','live.tsv',wp,
                            experiment/'exposure.tsv'],stdin=fi,stdout=fo,check=True)
        native=np.loadtxt(rows,usecols=(1,2))
        py=np.loadtxt(root/'predictions.tsv',skiprows=1,usecols=(1,2))
        assert np.array_equal(np.loadtxt(rows,usecols=0,dtype=str),np.loadtxt(root/'predictions.tsv',skiprows=1,usecols=0,dtype=str))
        # The search freezes the unquantized S reference contribution. The
        # game header stores quantized centers. Isolate that known subtraction
        # before comparing the implementation of the new continuous model.
        basecache=experiment/record['screen_sha256']/'base_0_-1.npz'
        with np.load(basecache) as old: python_part=old['part']
        game_part=np.loadtxt(rows,usecols=3)
        adjusted=py.copy()
        adjusted[:,0]+=.8*(python_part-game_part)
        corrected=np.abs(native-adjusted).max(axis=0)
        delta=np.abs(native-py).max(axis=0)
        print('native precision',delta.tolist(),'display mismatches',(np.rint(native*100)!=np.rint(py*100)).sum(axis=0).tolist(),flush=True)
        assert native.shape==(2835,2) and corrected.max()<1.e-6 and np.array_equal(np.rint(native*100),np.rint(py*100))
        native_summary={'charts':len(native),'easy_max_abs_vs_frozen':delta[0],'same_reference_easy_max_abs':corrected[0],'hard_max_abs':delta[1]}
        sweep=build(src/'sweep_gauge.cpp',[
            ('if(argc<2)return 1;', 'if(argc<3)return 1; deep_recovery::Model candidate(argv[1]);'),
            ('for(int k=1;k<argc;++k)', 'for(int k=2;k<argc;++k)'),
            ('std::set<int> totals=', 'deep_recovery::Exposure curve(frames,n,normal); std::set<int> totals='),
            ('const auto z=v53::player_s::estimate(m,chart.judgeRank,actions);', '''auto z=v53::player_s::estimate(m,chart.judgeRank,actions);
            auto cap=curve.at(t);
            if(t>50) z[0]=candidate.easy(m,chart.judgeRank,actions,cap);
            else if(t==50 && !std::isinf(cap[2])) return 5;
            else if(t<50 && !std::isnan(cap[2])) return 6;'''),
            ('prev>=50 && z[0]', 'prev>50 && z[0]'),
            ("<<rounded.easy<<'\\t'<<rounded.hard", "<<(t>50 ? z[0] : t==50 ? std::numeric_limits<double>::infinity() : -1.)<<'\\t'<<z[1]")],
            'sweep',work,source)
        archive=V53.parent/'v44/data.zip'
        assert hashlib.sha256(archive.read_bytes()).hexdigest()=='3907a26d935080a0b9a9f24d1f1553913bc448f23dc154a88e34fb20cc7bf454'
        with zipfile.ZipFile(archive) as z:
            for n in z.namelist():
                if n.startswith('samples/') and n.endswith('.bms'): z.extract(n,work)
        paths=sorted((work/'samples').glob('*.bms'))
        assert len(paths)==6
        for n in (16,20,29,30,44,45,59,60,124,125,249,250,499,500,999,1000,1001):
            chart=work/f'notes_{n}.bms'
            chart.write_bytes(check_m.controls_f.bms([(120+12*i,1<<(i%7)) for i in range(n)])); paths.append(chart)
        for name,steps in [('front',(6,24)),('end',(24,6)),('even',(15,15))]:
            tick=120;seq=[]
            for i in range(600):
                seq.append((tick,(3,5,6,9)[i%4]));tick+=steps[int(i>=300)]
            chart=work/(name+'.bms');chart.write_bytes(check_m.controls_f.bms(seq));paths.append(chart)
        out=subprocess.check_output([sweep,wp,*paths],text=True)
        rows=list(csv.DictReader(out.splitlines(),delimiter='\t'))
        with (src/'results/total.tsv').open() as f:old={(r['case'],int(r['TOTAL'])):float(r['HARD']) for r in csv.DictReader(f,delimiter='\t')}
        seen=set();last={};finite=equal=0
        for r in rows:
            id=r['case'];t=int(r['TOTAL']);e=float(r['EASY']);h=float(r['HARD']);damage=float(r['poor'])
            assert abs(h-old[id,t])<.0050002
            if t>50: assert np.isfinite(e)
            elif t==50: assert np.isposinf(e)
            else: assert e==-1.
            if id in last:
                ot,oe,oh,od=last[id]
                if ot>50:
                    finite+=1
                    assert e<=oe+1e-8
                if damage==od:
                    equal+=1
                    assert abs(h-oh)<1.e-8
            last[id]=(t,e,h,damage); seen.add((id,t))
        assert seen==set(old) and len(rows)-len(last)==1401
        common.dump(root/'native.json',dict(native=native_summary,fixtures=len(last),total_pairs=1401,
                    finite_easy_pairs=finite,same_poor_hard_pairs=equal,weights_sha256=record['weights_sha256']))

if __name__=='__main__':
    main()
