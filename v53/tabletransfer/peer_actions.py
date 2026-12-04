"""2020 EASY로만 상대 차분을 고정한 뒤 동결 S의 6개 입력군을 원곡 단위로 대조한다."""
import argparse
import csv
from collections import Counter, defaultdict
import hashlib
import io
from pathlib import Path
import re
import statistics
import subprocess

from crosswalk import records
from grade_report import historic

COHORTS=(('satellite',5),('satellite',9),('satellite',10),('satellite',11),('satellite',12),('stella',7))
GROUPS=('base_motor_neutral_capacity','recovery_local_end_trace','mean_hand','layout_extrema','sequence','actual_gauge')
HERE=Path(__file__).resolve().parent


def read_tsv(path):
    with path.open() as f: yield from csv.DictReader(f,delimiter='\t')


def put(path, rows):
    def serialize():
        out=io.StringIO()
        writer=csv.DictWriter(out,fieldnames=list(rows[0]),delimiter='\t',lineterminator='\n')
        writer.writeheader();writer.writerows(rows)
        return out.getvalue().encode()
    raw=serialize()
    if path.exists() and path.read_bytes()==raw: return
    tmp=path.with_suffix('.part')
    tmp.write_bytes(raw);tmp.replace(path)


def choose(root, output):
    family={r['md5']:r['family'] for r in read_tsv(root/'splits.tsv')}
    old={k:round(100*v) for k,v in historic(root,'easy').items()}
    tables={k:records(root/'tables'/(k+'.json')) for k in ('satellite','stella','insane','overjoy')}
    guides={(r['table'],int(r['grade'])):r['founding_guide'] for r in read_tsv(HERE/'results/crosswalk.tsv')}
    # This is chart-gauge applicability (TOTAL/gauge flags), not a score.
    available={r['md5'] for r in read_tsv(root/'native.tsv') if int(r['gauge_easy_available'])}
    selected=[]
    for table,grade in COHORTS:
        guide=guides[table,grade]
        if '☆' in guide: raise ValueError('no matching independent table')
        target={k for k,v in tables[table].items() if v==str(grade)}
        excluded={family[k] for k in target}
        ref_table='overjoy' if '★★' in guide else 'insane'
        ends=list(map(int,re.findall(r'\d+',guide)))
        comp=sorted(k for k,v in tables[ref_table].items()
                    if v in set(map(str,range(min(ends),max(ends)+1))) and k in old and k in available
                    and family[k] not in excluded)
        for md in sorted(target & old.keys() & available):
            potential=[k for k in comp if abs(old[md]-old[k])<=20]
            if not potential: continue
            ref=min(potential,key=lambda k:(abs(old[md]-old[k]),k))
            distance=abs(old[md]-old[ref])
            selected.append(dict(table=table,grade=grade,target=md,reference=ref,
                                 target_family=family[md],reference_family=family[ref],
                                 n_options=len(potential),closest_ties=sum(abs(old[md]-old[k])==distance for k in potential),
                                 old_difference=(old[md]-old[ref])/100.))
    put(output/'pairs.tsv',selected)
    return selected


def score(root, probe, output, pairs):
    selected={r[k] for r in pairs for k in ('target','reference')}
    # Collection manifest: SHA-256 followed by the relative chart path.
    source_hash={}
    with (root/'chart-SHA256SUMS').open() as f:
        for line in f:
            fingerprint,path=line.split(None,1)
            source_hash[Path(path.strip()).stem]=fingerprint
    for md in selected:
        data=(root/'charts'/(md+'.bms')).read_bytes()
        if hashlib.md5(data).hexdigest()!=md or hashlib.sha256(data).hexdigest()!=source_hash[md]:
            raise ValueError('비교 원본 해시 불일치 '+md)
    request=''.join(str(root/'charts'/(r['reference']+'.bms'))+' '+str(root/'charts'/(r['target']+'.bms'))+'\n' for r in pairs)
    sha=hashlib.sha256(probe.read_bytes()+request.encode()+(output/'pairs.tsv').read_bytes()).hexdigest()
    file=output/(sha+'.tsv')
    if not file.exists():
        tmp=file.with_suffix('.part')
        with tmp.open('w') as f:
            subprocess.run([probe],input=request,text=True,stdout=f,check=True)
        tmp.replace(file)
    native={r['md5']:float(r['s_easy']) for r in read_tsv(root/'native.tsv')}
    for row,line in zip(pairs,file.read_text().splitlines(),strict=True):
        ref,target,*values=line.split()
        v=list(map(float,values))
        if (ref!=row['reference'] or target!=row['target'] or len(v)!=13 or
                abs(v[0]-native[ref])>1e-9 or abs(v[1]-native[target])>1e-9):
            raise ValueError('C++ 원본 및 비교쌍 불일치')
        row['s_difference']=v[1]-v[0]
        row['residual_difference']=row['s_difference']-row['old_difference']
        row.update(dict(zip(GROUPS,v[7:],strict=True)))
        if abs(sum(row[k] for k in GROUPS)-row['s_difference'])>1e-9:
            raise ValueError('수식 항 합계')
    put(output/'measures.tsv',pairs)


def balanced(rows,col,group,func):
    split=defaultdict(list)
    for r in rows: split[r[group]].append(r[col])
    return func(func(v) for v in split.values())


def aggregate(pairs):
    summaries=[]; signs=[]
    for table,grade in COHORTS:
        rows=[r for r in pairs if r['table']==table and r['grade']==grade]
        refs=Counter(r['reference'] for r in rows)
        families=Counter(r['reference_family'] for r in rows)
        stats=dict(table=table,grade=grade,pairs=len(rows),target_families=len({r['target_family'] for r in rows}),
                   reference_charts=len(refs),reference_families=len(families),reused_reference_charts=sum(n>1 for n in refs.values()),
                   max_pairs_per_reference_chart=max(refs.values()),max_pairs_per_reference_family=max(families.values()),
                   nearest_ties=sum(r['closest_ties']>1 for r in rows))
        for weighting in ('target_family','reference_family'):
            means={k:balanced(rows,k,weighting,statistics.mean) for k in ('old_difference','s_difference','residual_difference',*GROUPS)}
            if abs(means['s_difference']-sum(means[k] for k in GROUPS))>1e-9: raise ValueError('집계 합계')
            sums={k:round(v,5) for k,v in means.items()}
            summaries.append(dict(**stats,weighting=weighting,**sums,
                                  median_residual_difference=round(balanced(rows,'residual_difference',weighting,statistics.median),5)))
        by=defaultdict(list)
        for r in rows: by[r['target_family']].append(r)
        for col in (*GROUPS,'residual_difference'):
            avg=[statistics.mean(v[col] for v in grouped) for grouped in by.values()]
            signs.append(dict(table=table,grade=grade,feature=col,target_families=len(avg),
                              negative_families=sum(a<0 for a in avg),positive_families=sum(a>0 for a in avg),
                              median=round(statistics.median(avg),5)))
    return summaries,signs


def context(root,pairs):
    # Selection is already closed. These are direct physical or gameplay-rule
    # values, selected to interpret the predefined six-group decomposition.
    keys=('motion_duration','motion_heads','motion_keyboard_fourth_return','motion_keyboard_fourth_pivot',
          'motion_keyboard_fourth_chord','motion_keyboard_eighth_endurance','motion_keyboard_suffix_effort',
          'motion_controller_eighth_endurance','motion_controller_suffix_effort',
          'motion_sequence_ending_fourth_compound','gauge_gain')
    wanted={r[k] for r in pairs for k in ('target','reference')}
    lookup={r['md5']:{k:float(r[k]) for k in keys} for r in read_tsv(root/'native.tsv') if r['md5'] in wanted}
    result=[]
    for table,grade in COHORTS:
        rows=[r for r in pairs if r['table']==table and r['grade']==grade]
        for key in keys:
            matched=[dict(target_family=r['target_family'],target=lookup[r['target']][key],
                          reference=lookup[r['reference']][key]) for r in rows]
            values=[balanced(matched,side,'target_family',statistics.mean) for side in ('target','reference')]
            result.append(dict(table=table,grade=grade,field=key,target=round(values[0],6),
                               reference=round(values[1],6),difference=round(values[0]-values[1],6)))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('probe',type=Path)
    p.add_argument('private',type=Path)
    args=p.parse_args(); root=args.root.resolve(); out=args.private.resolve()
    if out.is_relative_to(HERE.parents[1]): p.error('private chart pair output must be outside repository')
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    pairs=choose(root,out)
    print('원본 점수 열람 전 비교곡 고정',len(pairs),flush=True)
    score(root,args.probe.resolve(),out,pairs)
    means,signs=aggregate(pairs)
    put(out/'peer-action-means.tsv',means);put(out/'peer-action-signs.tsv',signs)
    put(out/'peer-action-context.tsv',context(root,pairs))
