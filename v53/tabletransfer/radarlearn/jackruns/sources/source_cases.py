"""사후 확인한 공개 4타 구절 두 곳의 공식 MD5·실제 시각을 기존 적합과 떨어져 검산한다."""
import argparse
import csv
import hashlib
import html
import io
import json
from pathlib import Path
import re
import statistics
import subprocess
import unicodedata
from build import groups,sha
from fetch import ARTICLE_SHA,WANTED


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path);p.add_argument("extract",type=Path);a=p.parse_args()
    private=a.private.resolve();work=private/'radarlearn-20261204/jackruns/sources';snap=work/'snapshots'
    assert sha(snap/'renda2.json')==WANTED['renda2']
    eligible=groups(private/'radarlearn-20261204/data')['train']
    renda=json.loads((snap/'renda2.json').read_bytes().decode('utf-8-sig'))
    four=[r for r in renda if r['md5'] in eligible and '64分4連打' in (r.get('comment') or '')]
    assert len(four)==1
    num=four[0]['md5']
    doc=json.loads((snap/'noren-note.json').read_bytes())['data']['body']
    assert hashlib.sha256(doc.encode()).hexdigest()==ARTICLE_SHA
    normalize=lambda x:re.sub(r'\s+','',unicodedata.normalize('NFKC',x))
    prose=normalize(html.unescape(re.sub('<[^>]+>',' ',doc)))
    section=prose.split('★10ラス・リグ(---)',1)[1].split('★11',1)[0]
    assert 'ラストの4連打混ざり' in section
    official=json.loads((private/'tabletransfer/tables/insane.json').read_bytes().decode('utf-8-sig'))
    matched=[r for r in official if str(r['level'])=='10' and normalize(r['title'])=='ラス・リグ(---)']
    assert len(matched)==1
    blog=matched[0]['md5']
    assert blog in eligible and eligible[blog]!=eligible[num]
    result=[]
    for k,source in [(num,"renda2"),(blog,"noren")]:
        bms=private/'tabletransfer/charts'/(k+'.bms')
        assert hashlib.md5(bms.read_bytes()).hexdigest()==k
        lines=subprocess.check_output([a.extract,'--detail',bms],text=True)
        rows=list(csv.DictReader(io.StringIO(lines),delimiter='\t'))
        end=max(float(r['end_s']) for r in rows)
        valid=[]
        for i in range(2,len(rows)):
            w=rows[i-2:i+1]
            if len({r['lane'] for r in w})!=1:continue
            if [int(r['step']) for r in w]!=list(range(int(w[0]['step']),int(w[0]['step'])+3)):continue
            if any(float(w[j]['end_s'])!=float(w[j+1]['start_s']) for j in (0,1)):continue
            if float(w[0]['start_s'])<.9*end:continue
            if source=='renda2' and any(abs(float(r['beat_gap'])-1/16)>1.e-7 for r in w):continue
            if source=='noren' and any(int(r['run_hits'])!=4 for r in w):continue
            ms=[float(r['dt_ms']) for r in w]
            if max(ms)-min(ms)>.002:continue
            valid.append(dict(lane=int(w[0]['lane']),start=float(w[0]['start_s']),end=float(w[-1]['end_s']),
                              run_hits=int(w[0]['run_hits']),mean_ms=statistics.mean(ms),beat_gap=float(w[0]['beat_gap'])))
        if not valid:raise ValueError(f"원문과 맞는 종반 동일 레인 4타가 없음 {source}")
        result.append(dict(md5=k,source=source,bms_sha256=sha(bms),windows=valid))
    (work/'source-cases.json').write_text(json.dumps(result,indent=2)+'\n')
    print('추가 학습영역 원문 두 곳·동일 레인 4타 재현')


if __name__=='__main__':main()
