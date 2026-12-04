"""컬럼군을 하나씩 S 복원 입력으로 치환해 원본 C++와의 차이를 분리한다."""
import argparse
import json
from pathlib import Path
import subprocess
from verify import reading


def run(args):
    base={}
    for row in (args.old/'native_s.tsv').open():
        v=row.split();base[v[0]]=(float(v[1]),float(v[2]),float(v[11]))
    chosen={}
    scored=0
    with_deck=0
    eh_count=eh_deck=scratch_count=scratch_deck=0
    for row in reading(args.native):
        md=row['md5']
        if md not in base: continue
        scored+=1
        raw=(float(row['s_easy']),float(row['s_hard']))
        delta=max(abs(x-y) for x,y in zip(raw,base[md]))
        scratch_diff=float(row['axis_scratch'])!=base[md][2]
        has_deck=float(row['motion_scratch_holds'])>0.
        eh_count+=delta>=.01
        eh_deck+=delta>=.01 and has_deck
        scratch_count+=scratch_diff
        scratch_deck+=scratch_diff and has_deck
        if delta<.01 and not scratch_diff: continue
        chosen[md]=raw
        with_deck+=float(row['motion_scratch_holds'])>0.
    tables=[]
    for name in ('universe','rich','qold','rtrace','s_hands','sequence_s'):
        data={}
        with (args.old/(name+'.tsv')).open() as f:
            for line in f:
                key,line=line.rstrip().split(None,1)
                if key in chosen: data[key]=line
        if set(data)!=set(chosen): raise ValueError('incomplete '+name)
        tables.append(data)
    paths={p.stem:str(p) for d in args.sources for p in d.glob('*.bms') if p.stem in chosen}
    request=''.join(' '.join([paths[md],md,*[t[md] for t in tables]])+'\n' for md in sorted(chosen))
    process=subprocess.run([args.exe],input=request,text=True,capture_output=True,check=True)
    names=['original','core','human','gauge_path','neutral_actions','recovery','action_load','hands','sequence']
    collection={n:[[],[]] for n in names}
    changes={n:[[],[]] for n in names[1:]}
    ablation=[[],[]]
    eh_ablation=[[],[]]
    axis_residual=[]
    seen=set()
    for line in process.stdout.splitlines():
        md,*values=line.split()
        if md in seen or md not in chosen or len(values)!=(len(names)+1)*2+1: raise ValueError('unexpected row')
        seen.add(md)
        v=list(map(float,values))
        raw=chosen[md]
        for j in range(2):
            if abs(v[j]-raw[j])>1.e-9 or abs(v[-5+j]-base[md][j])>1.e-9: raise ValueError('endpoint mismatch')
        for j in range(2):
            diff=abs(v[-3+j]-base[md][j])
            ablation[j].append(diff)
            if max(abs(raw[i]-base[md][i]) for i in range(2))>=.01:
                eh_ablation[j].append(diff)
        axis_residual.append(abs(v[-1]-base[md][2]))
        for i,name in enumerate(names):
            for j in range(2):
                collection[name][j].append(abs(v[2*i+j]-base[md][j]))
                if i: changes[name][j].append(abs(v[2*i+j]-v[2*(i-1)+j]))
    if seen!=set(chosen): raise ValueError('incomplete probe')
    def summary(data):
        return {k:{'mean_easy_hard':[sum(v)/len(v) for v in a],
                   'max_easy_hard':[max(v) for v in a]} for k,a in data.items()}
    return dict(available_old=scored,scope='max(abs(direct_EH - historical_EH)) >= 0.01 or SCRATCH differs',
                charts=len(chosen),with_scratch_ln=with_deck, eh_threshold_charts=eh_count,
                eh_threshold_with_scratch_ln=eh_deck,scratch_axis_different=scratch_count,
                scratch_axis_different_with_scratch_ln=scratch_deck,
                scratch_axis_ablation_residual_max=max(axis_residual),
                scratch_axis_ablation_residual_mean=sum(axis_residual)/len(axis_residual),
                only_zero_live_scratch_hold_rate_residual=summary({"residual":ablation})["residual"],
                only_zero_live_scratch_hold_rate_eh_threshold=summary({"residual":eh_ablation})["residual"],
                after_substitution_residual=summary(collection),step_absolute_change=summary(changes))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=Path)
    p.add_argument('native',type=Path)
    p.add_argument('old',type=Path)
    p.add_argument('sources',type=Path,nargs='+')
    print(json.dumps(run(p.parse_args()),sort_keys=True,indent=2))
