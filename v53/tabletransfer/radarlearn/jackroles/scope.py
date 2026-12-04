"""12가지 실제 조건의 운동량 범위, 입력 거부 및 두 연구 버전의 전수 차이를 집계한다."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median
import subprocess
import tempfile
from extract import HERE, known, COSTS, EVENTS


def read(path):
    with path.open() as f:return list(csv.DictReader(f,delimiter='\t'))


def check_cli(exe):
    bad=[(['--rows'],'0 0 0'),(['--rows'],'0 0 0 1\n1 .25'),(['--rows'],'0 0 0 1 extra'),
         (['--rows'],'0 NaN 0 1'),(['--rows'],'inf 0 0 1'),(['--rows'],'0 0 -1 1'),
         (['--rows'],'0 0 0 128'),(['--rows'],'0 0 0 0'),(['--rows'],'0 0 0 -3'),
         (['--rows'],'0 0 0 1\n0 .5 0 1'),(['--rows'],'0 1 0 1\n1 0 0 1'),
         (['--rows'],'0 0 1 1\n1 1 0 2'),(['--rows','0'],''),(['--rows','-2'],''),
         (['--rows','nan'],''),(['--rows','inf'],''),(['--rows','2x'],''),
         (['--layout','1123456','keyboard','1','missing'],''),(['--layout','1234567','pad','1','missing'],''),
         (['--range','9','2','1','missing'],'')]
    for args,data in bad:
        r=subprocess.run([exe,*args],input=data,text=True,capture_output=True)
        if r.returncode==0:raise ValueError((args,data))
    return len(bad)


def summarize(private,exe):
    paths=known.input_paths(private)
    dest=private/'jackroles-20261204'
    baseline=dest/'v1/features.tsv'
    if not baseline.is_file():baseline=dest/'v1-replay/features.tsv'
    if known.digest(baseline)!='1c0829cac39bfb95ed2a4046a5270479e279cbc6d64b57e10c84f802afd77643':
        raise ValueError('동결 v1 입력표 지문 불일치')
    base=read(baseline);v2=read(dest/'v2/features.tsv')
    if not sorted(paths)==[r['md5'] for r in base]==[r['md5'] for r in v2]:raise ValueError('원본 식별자')
    rows={r['md5']:r for r in v2}
    affected=0;removed=0;largest=0.;newly_zero=0
    for old,new in zip(base,v2,strict=True):
        for col in ('short_handoff','chord_core','short_events','chord_events'):assert old[col]==new[col]
        before=int(old['anchor_events']);after=int(new['anchor_events'])
        assert before>=after and float(old['long_anchor'])>=float(new['long_anchor'])
        removed+=before-after;affected+=before!=after;newly_zero+=before>0 and after==0
        largest=max(largest,float(old['long_anchor'])-float(new['long_anchor']))
    data=''.join(str(paths[k])+'\n' for k in sorted(paths))
    with tempfile.NamedTemporaryFile(mode='w',dir=dest/'v2',delete=False) as f:
        tmp=Path(f.name)
        try:
            subprocess.run([exe,'--conditions'],input=data,stdout=f,text=True,check=True)
            f.flush();cases=read(tmp)
            if len(cases)!=12*len(rows):raise ValueError('12조건 누락')
            tmp.replace(dest/'v2/conditions.tsv')
        finally:tmp.unlink(missing_ok=True)
    spread={d:{k:[] for k in COSTS} for d in ('any','layout_within_device','device_at_same_layout')}
    for i in range(0,len(cases),12):
        group=cases[i:i+12];md=group[0]['md5']
        assert len(set((r['order'],r['device']) for r in group))==12
        assert all(r['md5']==md and all(r[e]==rows[md][e] for e in EVENTS) for r in group)
        for key in COSTS:
            a=[float(r[key]) for r in group]
            assert abs(sum(a)/12-float(rows[md][key]))<=1.e-12*max(1,max(a))
            spread['any'][key].append(max(a)-min(a))
            spread['device_at_same_layout'][key].append(max(abs(x-y) for x,y in zip(a[::2],a[1::2])))
            spread['layout_within_device'][key].append(max(max(s)-min(s) for s in (a[::2],a[1::2])))
    for by_key in spread.values():
        for k,a in by_key.items():by_key[k]=dict(nonzero=sum(x>0 for x in a),median=median(a),max=max(a))
    return dict(charts=len(rows),configurations=len(cases),cli_rejections=check_cli(exe),v1_anchor_windows=sum(int(r['anchor_events']) for r in base),
                v2_anchor_windows=sum(int(r['anchor_events']) for r in v2),affected_charts=affected,removed_windows=removed,
                newly_zero_anchor_charts=newly_zero,largest_anchor_dose_reduction=largest,short_and_chord_exact=True,
                v2_condition_spread=spread,conditions_sha256=known.digest(dest/'v2/conditions.tsv'),
                feature_sha256={'v1':known.digest(baseline),'v2':known.digest(dest/'v2/features.tsv')})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path);p.add_argument('exe',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();r=summarize(a.private.resolve(),a.exe.resolve());a.out.write_text(json.dumps(r,indent=2)+'\n')
