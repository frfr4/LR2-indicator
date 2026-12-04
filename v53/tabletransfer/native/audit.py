"""합집합 커버리지, MD5/SHA, SP7 선언과 타 레인 유무를 난이도 레이블 없이 검산한다."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
from finish import table_rows
from verify import reading

PLAYER=re.compile(rb"(?mi)^[ \t]*#PLAYER[ \t]+([^\r\n \t]+)")
P2=re.compile(rb"(?mi)^[ \t]*#\d{3}[26][12345689]:[ \t]*((?:[a-z\d]{2})+)")
KEY67=re.compile(rb"(?mi)^[ \t]*#\d{3}[15][89]:[ \t]*((?:[a-z\d]{2})+)")


def active(regex, data):
    return any(any(c!=48 for c in m[1]) for m in regex.finditer(data))


def audit(work, earlier, old_sources):
    datasets=table_rows(work)
    groups={key:{r['md5'].lower() for r in rows} for key,rows in datasets.items()}
    union=set().union(*groups.values())
    old={line.split(None,1)[0] for line in earlier.open()}
    new=union-old
    ids=old|union
    native=work/'native.tsv'
    status=json.loads((work/'native-state.json').read_bytes())
    scores={}
    nonfinite=0
    columns=0
    for row in reading(native):
        md=row['md5']
        if md in scores or (columns and columns!=len(row)): raise ValueError('duplicate/irregular native row')
        columns=len(row)
        nonfinite+=sum(not math.isfinite(float(v)) for k,v in row.items() if k!='md5')
        scores[md]=(float(row['s_easy']),float(row['s_hard']))
    if nonfinite or columns!=245: raise ValueError('invalid native numeric output')
    if set(scores)!=ids or status['failures'] or status['complete_rows']!=len(ids):
        raise ValueError('native extraction incomplete')
    expected={}
    for rows in datasets.values():
        for r in rows:
            sha=(r.get('sha256') or '').lower()
            if re.fullmatch('[0-9a-f]{64}',sha): expected.setdefault(r['md5'].lower(),set()).add(sha)
    paths={p.stem:p for folder in [*old_sources,work/'charts'] for p in folder.glob('*.bms')}
    if ids!=paths.keys(): raise ValueError('unmatched source files')
    player=Counter()
    warn_p2=without67=warn_meta=0
    with sqlite3.connect(work/'native-cache'/(status['checkpoint']+'.sqlite')) as db:
        archive=dict(db.execute('select md,sha from charts'))
    for md,p in paths.items():
        b=p.read_bytes(); sha=hashlib.sha256(b).hexdigest()
        if hashlib.md5(b).hexdigest()!=md or archive[md]!=sha or md in expected and expected[md]!={sha}:
            raise ValueError('raw source digest mismatch '+md)
        dec=PLAYER.findall(b)
        key=dec[-1].decode('ascii','replace') if dec else 'omitted'
        player[key]+=1
        warn_meta+=key!='1'
        warn_p2+=active(P2,b)
        without67+=not active(KEY67,b)
    top={}
    for lv in ('11','12'):
        keys={r['md5'].lower() for r in datasets['stella'] if str(r['level'])==lv}
        top[lv]=dict(listed=len(keys),direct_cpp=len(keys&scores.keys()),
                     easy_at_or_below_25_5=sum(scores[k][0]<=25.5 for k in keys),
                     hard_at_or_below_25_5=sum(scores[k][1]<=25.5 for k in keys))
    return dict(native_sha256=hashlib.sha256(native.read_bytes()).hexdigest(), native_columns=columns,
                old=len(old), table_unique=len(union), overlap=len(old&union), outside_old=len(new), total=len(ids),
                checksum_verified=len(archive), source_table_sha256_verified=len(expected),
                tables={k:{'listed_unique':len(v),'computed':len(v&scores.keys())} for k,v in groups.items()},
                stella=top,parse_failures=len(status['failures']),native_numeric_warnings=nonfinite,
                player_header=dict(sorted(player.items())),header_not_one=warn_meta,
                any_second_player_visible_or_ln=warn_p2,charts_without_6_or_7_key=without67)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('work',type=Path)
    p.add_argument('earlier',type=Path)
    p.add_argument('old_sources',type=Path,nargs='+')
    args=p.parse_args()
    print(json.dumps(audit(args.work,args.earlier,args.old_sources),sort_keys=True,indent=2))
