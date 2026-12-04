"""현재 다운로드를 주기적으로 따라잡고 4개 표와 구 2,835개 합집합을 확인한다."""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess
import sys
import time

TABLES=('satellite','stella','insane','overjoy')


def table_rows(work):
    return {t:json.loads((work/'tables'/(t+'.json')).read_text(encoding='utf-8-sig')) for t in TABLES}


def target(work, earlier):
    groups=table_rows(work)
    old={line.split(None,1)[0] for line in earlier.open()}
    keys={r['md5'].lower() for group in groups.values() for r in group}
    if len(old)!=2835 or not all(re.fullmatch('[a-f0-9]{32}',md) for md in keys):
        raise ValueError('bad chart cohort')
    return old|keys


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=Path)
    p.add_argument('work',type=Path)
    p.add_argument('earlier',type=Path)
    p.add_argument('sources',type=Path,nargs='+')
    p.add_argument('--jobs',type=int,default=2)
    p.add_argument('--poll',type=float,default=15.)
    args=p.parse_args()
    goal=target(args.work,args.earlier)
    while True:
        native=args.work/'native.tsv'
        seen=set()
        if native.exists():
            with native.open() as f: seen={r['md5'] for r in csv.DictReader(f,delimiter='\t')}
        if seen-goal: raise ValueError('unexpected native MD5')
        if seen==goal:
            print('verified distinct input IDs:',len(goal),flush=True)
            break
        acquired={q.stem for root in args.sources for q in root.glob('*.bms')}
        ready=(acquired&goal)-seen
        if ready:
            subprocess.run([sys.executable,'-BS',Path(__file__).with_name('run.py'),args.exe,args.work,
                            *args.sources,'--jobs',str(args.jobs)],check=True)
        else:
            print('awaiting source MD5s:',len(goal-seen),flush=True)
            time.sleep(args.poll)
