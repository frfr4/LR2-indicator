"""상위 Stella/Overjoy 공개 출처를 MD5로 대조한다. 학습 입력을 만들지 않는다."""
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import statistics
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen
import zipfile

import numpy as np

V53 = Path(__file__).resolve().parents[1]
TARGET = '5c02488ed7f347cf9b78398fa8982e69'
WALKURE = '3836d501cd05da8fd8fd4fdc1881b3115399c55b'
SHEET = 'https://docs.google.com/spreadsheets/d/1mBHmEuikMSrOsThVsTOmp0DxSuCudXvFpL1EhuXaGfI'
SOURCES = {
    'walkure-latest-data':f'https://raw.githubusercontent.com/naktazdim/walkure-offline/{WALKURE}/assets/data/recommendation-model-entries.json',
    'st-data.json':'https://stellabms.xyz/st/score.json',
    'oj3-data.json':'https://rattoto10.github.io/second_table/overjoy_score.json',
    'original-oj-archive':'https://lr2db.congenial-spirits.com/table/overjoy',
    'koma-estimate':'https://komasan.xyz/bms-tool/estimate/',
}
for gauge in ('easy','hard'):
    SOURCES['oldst-'+gauge+'-data.json']=f'https://shakunetsu.web.fc2.com/suitei/st_{gauge}/data.json'
    SOURCES['koma-'+gauge+'-data.json']=f'https://komasan.xyz/bms-tool/tables/body/{gauge}.json'
SHEETS={'insane':'発狂BMS難易度表','overjoy':'Overjoy','second':'第2発狂難易度表','satellite':'Satellite','stella':'Stella'}
for slug,sheet in SHEETS.items():
    SOURCES['walkure2020-'+slug+'.csv']=SHEET+'/gviz/tq?'+urlencode({'tqx':'out:csv','sheet':sheet})


def read_json(path):
    return json.loads(path.read_text('utf-8-sig'))


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def hashed(rows):
    result={}
    for r in rows:
        key=r['md5'].lower()
        if key in result:
            raise ValueError('MD5 중복')
        result[key]=r
    return result


def sample(archive, ids):
    with zipfile.ZipFile(archive) as z, np.load(io.BytesIO(z.read('observations.npz')),allow_pickle=False) as d:
        keys,u,i,lamps=[d[k] for k in ('md5','u','i','lamp')]
        use=np.isin(keys, list(ids))[i]
        users,items,grades=u[use],i[use],lamps[use]
    result={}
    for index in np.unique(items):
        which=items==index
        if len(np.unique(users[which]))!=which.sum():
            raise ValueError('동일 차분·선수의 중복 BEST')
        hist=np.bincount(grades[which],minlength=6)
        result[keys[index]]=dict(n=int(hist.sum()),easy=int(hist[2:].sum()),hard=int(hist[4:].sum()))
    return result


def author_2020(raw):
    catalog={}
    for table in SHEETS:
        with (raw/f'walkure2020-{table}.csv').open() as f:
            for r in csv.DictReader(f):
                query=parse_qs(urlparse(r['URL']).query)
                if 'bmsmd5' not in query:
                    continue
                key=query['bmsmd5'][0]
                if not re.fullmatch('[0-9a-f]{32}',key):
                    raise ValueError('2020 표 MD5 해석 실패')
                scores=[]
                for name in ('EASY','HARD'):
                    v=r[name].strip()
                    value=re.fullmatch(r'(-?)★([0-9]+(?:\.[0-9]+)?)',v)
                    scores.append(float(value[1]+value[2]) if value else None)
                if key in catalog and catalog[key]!=scores:
                    raise ValueError('2020 표간 같은 MD5의 수치가 다릅니다')
                catalog[key]=scores
    return catalog


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('raw','prepared','output'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--direct',type=Path,help='실제 원본 BMS를 읽은 S의 native.tsv')
    ap.add_argument('--fetch', action='store_true',help='없는 공개 출처 파일만 비공개 폴더로 내려받음')
    args=ap.parse_args()
    raw,prep,out=[p.resolve() for p in (args.raw,args.prepared,args.output)]
    if any(p.is_relative_to(V53.parent) for p in (raw,prep,out)):
        ap.error('모든 데이터·차분별 대조는 비공개 디렉터리에 둡니다')
    raw.mkdir(parents=True,exist_ok=True)
    for name,url in SOURCES.items():
        dest=raw/name
        if args.fetch and not dest.exists():
            with urlopen(Request(url,headers={'User-Agent':'OpenLR2 difficulty research'}),timeout=35) as res:
                data=res.read()
            with dest.open('xb') as f: f.write(data)
    source_hashes={name:sha(raw/name) for name in SOURCES}
    if source_hashes['walkure-latest-data']!='d351121265bb0f726811b85f6c0054cc9199f15de625436648a61a95f943fbb7' or source_hashes['walkure-latest-data']!=sha(prep/'entries.json'):
        raise ValueError('공개 Walkure와 S 입력 SHA 불일치')
    public=hashed(r for r in read_json(raw/'walkure-latest-data') if r['entryType']=='chart')
    table=hashed(read_json(raw/'st-data.json'))
    oj=hashed(read_json(raw/'oj3-data.json'))
    archived=(raw/'original-oj-archive').read_text()
    if f'<td>★★6</td><td><a href="/chart/{TARGET}">' not in archived:
        raise ValueError('구 Overjoy ★★6 미확인')
    if str(table[TARGET]['level'])!='11' or str(oj[TARGET]['level'])!='6':
        raise ValueError('현 공식 수록 결과 변경. 이전 수치를 덮어쓰지 마세요')
    old=author_2020(raw)
    native={line.split('\t')[0]:line.split('\t')[1:3] for line in (prep/'native_s.tsv').read_text().splitlines()}
    scope={k:r for k,r in table.items() if str(r['level']) in ('11','12')}
    obs=sample(prep/'observations.zip',scope)
    sd={g:hashed(read_json(raw/('oldst-'+g+'-data.json'))) for g in ('easy','hard')}
    filtered={g:hashed(read_json(raw/('koma-'+g+'-data.json'))) for g in ('easy','hard')}
    koma=json.JSONDecoder().raw_decode((raw/'koma-estimate').read_text().split('data = ',1)[1])[0]['data']
    matches=defaultdict(list)
    for r in koma:
        for level in r[0].split(','):
            matches[(level,r[1])].append(r)
    by_id={}
    for k,t in scope.items():
        level=str(t['level'])
        s=public.get(k,{}).get('clearDifficultyStarRatings',{})
        matching=matches.get(('st'+level,t['title']),[])
        v=matching[0] if len(matching)==1 else None
        row=dict(md5=k,title=t['title'],st=level,walkure_easy=s.get('easy'),walkure_hard=s.get('hard'),
                 author2020_easy=old.get(k,[None,None])[0],author2020_hard=old.get(k,[None,None])[1],
                 koma_after_title_level_unique=v is not None,koma_n=v[11] if v else None)
        for g,j in [('easy',0),('hard',2)]:
            record=sd[g].get(k,{})
            valid=bool(record) and record['level']!='NO DATA'
            row.update({f'st_old_{g}':record.get('org_level') if valid else None,
                        f'st_old_{g}_listed':bool(record),f'st_old_{g}_n':record.get('player'),
                        f'st_old_{g}_passes':record.get('count'),f'koma_{g}_filtered_md5':k in filtered[g],
                        f'koma_{g}':v[2+j] if v else None,f'koma_{g}_warning':v[13+j] if v else None})
        row.update({f'best_{metric}':obs[k][metric] if k in obs else None for metric in ('n','easy','hard')})
        by_id[k]=row
    summary={}
    for lev in ('11','12'):
        subset=[r for r in by_id.values() if r['st']==lev]
        count=lambda col:sum(r[col] is not None for r in subset)
        summary[lev]=dict(n=len(subset),walkure_easy=count('walkure_easy'),author2020_easy=count('author2020_easy'),
                          st_old_e=count('st_old_easy'),st_old_h=count('st_old_hard'),
                          st_old_listed=sum(r['st_old_easy_listed'] for r in subset),koma_matched=count('koma_n'),
                          koma_e_red=sum(r['koma_easy_warning']==1 for r in subset),koma_h_red=sum(r['koma_hard_warning']==1 for r in subset),
                          koma_e_filtered=sum(r['koma_easy_filtered_md5'] for r in subset),koma_h_filtered=sum(r['koma_hard_filtered_md5'] for r in subset),
                          local_best_charts=count('best_n'),local_best_passed_e=sum((r['best_easy'] or 0)>0 for r in subset),
                          local_best_passed_h=sum((r['best_hard'] or 0)>0 for r in subset))
    comparison={}
    for j,g in enumerate(('easy','hard')):
        diffs=[abs(v[j]-public[k]['clearDifficultyStarRatings'][g]) for k,v in old.items()
               if k in public and v[j] is not None and public[k]['clearDifficultyStarRatings'][g] is not None]
        comparison[g]=dict(n=len(diffs),median_abs_delta=round(statistics.median(diffs),4),p90_abs_delta=round(float(np.quantile(diffs,.9)),4))
    target=by_id[TARGET].copy()
    target.update(raw_s_easy=float(native[TARGET][0]),raw_s_hard=float(native[TARGET][1]))
    with gzip.open(V53/'fingering/results/layout_summary.tsv.gz','rt') as f:
        layout=next(r for r in csv.DictReader(f,delimiter='\t') if r['md5']==TARGET)
        target['heads'],target['total'],target['native_poor']=int(layout['heads']),float(layout['TOTAL']),float(layout['hard_poor'])
    result=dict(sources={name:dict(url=url,sha256=source_hashes[name]) for name,url in SOURCES.items()},upper=summary,
                target=target,author2020_distinct=len(old),author2020_cross_vintage=comparison,
                latest_oj=oj[TARGET]['level'],walkure_oj=public[TARGET]['difficultyTableLevels']['overjoy'])
    if args.direct:
        with args.direct.open() as f:
            direct=hashed(csv.DictReader(f,delimiter='\t'))
        replay={a[0]:a for line in (prep/'native_s.tsv').read_text().splitlines() if (a:=line.split('\t'))[0] in scope}
        target['direct_easy']=float(direct[TARGET]['s_easy'])
        target['direct_hard']=float(direct[TARGET]['s_hard'])
        result['direct_replay']={}
        for lev in ('11','12'):
            keys=[k for k in scope if str(scope[k]['level'])==lev and k in direct]
            both=[k for k in keys if k in replay]
            rec=dict(raw=len(keys),paired=len(both))
            for g,j in [('s_easy',1),('s_hard',2),('axis_scratch',11)]:
                delta=[abs(float(direct[k][g])-float(replay[k][j])) for k in both]
                rec[g]=dict(change_at_least_hundredth=sum(v>=.01 for v in delta),max_abs=max(delta,default=None))
            result['direct_replay'][lev]=rec
    out.mkdir(exist_ok=True,parents=True)
    # 기존 작업을 덮지 않는다. 다른 시점의 출처에는 새 출력 위치를 지정한다.
    detail=io.StringIO(newline='')
    writer=csv.DictWriter(detail,fieldnames=list(by_id[TARGET]),delimiter='\t',lineterminator='\n')
    writer.writeheader()
    writer.writerows(sorted(by_id.values(),key=lambda r:(r['st'],r['md5'])))
    for name,data in [('upper.tsv',detail.getvalue()),('summary.json',json.dumps(result,ensure_ascii=False,indent=2)+'\n')]:
        dest=out/name
        if dest.exists() and dest.read_text()!=data:
            raise ValueError('예전 산출물이 다릅니다. 새 출력 경로를 사용하세요')
        if not dest.exists(): dest.write_text(data)
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':
    main()
