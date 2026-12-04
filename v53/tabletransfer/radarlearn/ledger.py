"""완료된 네 레이더 실험의 개발 집계만 평문 TSV로 내보내고 독립적으로 검산한다."""
import argparse
from collections import defaultdict
import csv
import hashlib
import itertools
import json
from pathlib import Path
import sqlite3
import statistics
import sys

HERE = Path(__file__).resolve().parent
TRACKS = ('multiaxis', 'phrases', 'returns', 'delta')
COUNTS = (512, 1728, 480, 960)


def read(path):
    return json.loads(path.read_bytes())


def sha(b):
    return hashlib.sha256(b).hexdigest()


def record_sha(row):
    return sha(json.dumps(row, sort_keys=True, separators=(',', ':'), allow_nan=False).encode())


def row_base(name, spec, repetition, inner_fits, select_fits, rank, selected, reason, raw):
    return {'계열':name, '설정_ID':spec, '부분표본_ID':repetition, '개발_직접적합':inner_fits,
            '선발용_전체훈련적합':select_fits, '선발순위':rank, '동결명세':int(selected),
            '선발판단':reason, '체크포인트_행_SHA256':record_sha(raw)}


def multi(folder, model):
    runs = folder/'fits'/model['run_digest']
    items = [read(runs/f'{i:04}.json') for i in range(512)]
    shortlist = {r['i']:r for r in model['shortlist']}
    order = sorted(items,key=lambda r:(r['loss'],r['i']))
    dev_rank = {r['i']:i+1 for i,r in enumerate(order)}
    select_rank = {k:i+1 for i,k in enumerate(sorted(shortlist,key=lambda k:(shortlist[k]['value'],k)))}
    assert [r['i'] for r in order[:12]]==list(shortlist) and select_rank[model['choice']['i']]==1
    for i,r in enumerate(items):
        assert r['i']==i and len(r['fold_models'])==len(r['oof'])==3
        assert all(len(m['coef'])==5 for m in r['fold_models'])
        hit = i==model['choice']['i']
        choice = '동결' if hit else '선발손실 순위' if i in shortlist else '개발 상위 12개 밖'
        entry = row_base('multiaxis',i,'',15,5 if i in shortlist else 0,
                         select_rank.get(i,'미실행'),hit,choice,r)
        entry.update(r['params'])
        entry.update(개발순위=dev_rank[i], 개발_OOF손실=r['loss'],
                     폴드별손실='|'.join(str(a) for a,_ in r['oof']),
                     선발손실=shortlist[i]['value'] if i in shortlist else '미실행', OOF_SHA256=r['fp'])
        for j,kind in enumerate(('최고축MAE','주표식미달','언급미달','합성순서미달')):
            entry['개발_'+kind]=statistics.mean(v[j] for _,v in r['oof'])
            entry['선발_'+kind]=shortlist[i]['parts'][j] if i in shortlist else '미실행'
        yield entry


def phrase_specs():
    # 실제 학습에 사용한 열·초매개변수 순서를 그대로 불러온다.
    sys.path.insert(0,str(HERE/'phrases'))
    from train import choices
    return [list(v) for v in choices()]


def phrase_order(row, baseline):
    faults=[]
    gains=[]
    for phase in ('oof','select'):
        m,s=row[phase],baseline[phase]
        section={'oof':'개발','select':'선발'}[phase]
        if m['pos']<=s['pos']:
            faults.append(section+' DELAY 개선 미달')
        if m['other']<s['other']:
            faults.append(section+' 대조축 후퇴')
        if m['tech_lost']:
            faults.append(section+' TECH 최고 역전')
        gains.append(m['balanced']-s['balanced'])
    key=(not faults,min(gains),sum(gains)/2,-(row['oof']['rms']+row['select']['rms'])/2)
    return key,faults


def phrases(folder, model):
    file=folder/('fit-'+model['version']+'.sqlite')
    with sqlite3.connect(file.as_uri()+'?mode=ro',uri=True) as conn:
        rows={i:json.loads(r) for i,r in conn.execute('select id,result from fits order by id')}
    specs=list(phrase_specs())
    if len(specs)!=len(rows) or specs[model['frozen_id']]!=model['parameters']:
        raise ValueError('phrases 열거와 동결 명세 불일치')
    keys={i:phrase_order(r,model['baseline']) for i,r in rows.items()}
    rank={i:n+1 for n,i in enumerate(sorted(rows,key=lambda i:(keys[i][0],-i),reverse=True))}
    assert rank[model['frozen_id']]==1 and sum(k[0][0] for k in keys.values())==model['eligible']
    for i,r in rows.items():
        hit=i==model['frozen_id']
        key,faults=keys[i]
        reason=('진단용 동결 · ' if hit else '')+' / '.join(faults) if faults else ('동결' if hit else '선발순위')
        entry=row_base('phrases',i,'',5,1,rank[i],hit,reason,r)
        cols,anchor,margin,syn=specs[i]
        entry.update(특징='|'.join(cols),anchor=anchor,margin=margin,synthetic=syn,
                     게이트통과=int(key[0]),최소균형개선=key[1],평균균형개선=key[2])
        for phase,label in [('oof','개발'),('select','선발')]:
            for src,field in [('pos','DELAY적중률'),('other','대조축평균'),('balanced','균형적중률'),
                              ('tech_lost','TECH최고역전수'),('rms','상대변화RMS')]:
                entry[label+'_'+field]=r[phase][src]
        yield entry


def returns(folder, model):
    source=folder/'fits'/model['version']/'trials.jsonl'
    items=[json.loads(line) for line in source.read_text().splitlines()]
    grouped=defaultdict(list)
    for r in items:
        grouped[r['grid']].append(r['select_loss'])
    assert len(grouped)==60 and all(len(x)==8 for x in grouped.values())
    assert len({(r['grid'],r['replicate']) for r in items})==480
    means={k:sum(v)/len(v) for k,v in grouped.items()}
    rank={k:n+1 for n,k in enumerate(sorted(means,key=lambda k:(means[k],k)))}
    configs=list(itertools.product((.03,.1,.3,1.,3.),(.04,.16,.64,2.56),(.001,.01,.1)))
    assert rank[model['grid']]==1 and list(configs[model['grid']])==model['selection_grid']
    for r in sorted(items,key=lambda v:(v['grid'],v['replicate'])):
        i=r['grid']
        hit=i==model['grid']
        entry=row_base('returns',i,r['replicate'],1,0,rank[i],hit,
                       '동결명세의 부분표본' if hit else '8개 부분표본 평균 선발손실 순위',r)
        entry.update(zip(('anchor','auxiliary','regularization'),configs[i],strict=True))
        entry.update(최적화반복=r['iterations'],선발손실=r['select_loss'],부분표본평균_선발손실=means[i])
        yield entry


def delta(folder, model):
    signature=sha(json.dumps(model['inputs'],sort_keys=True).encode())
    files=sorted((folder/'fits'/signature).glob('group-*.json'))
    items=[r for p in files for r in read(p)]
    assert len(files)==192 and len(items)==960
    reference=model['source_top2']
    def criteria(r):
        return (max(0,reference-r['positive_top2']),(r['oof']+r['select'])/2,r['number'])
    rank={r['number']:n+1 for n,r in enumerate(sorted(items,key=criteria))}
    assert rank[model['selected']]==1
    for r in sorted(items,key=lambda m:m['number']):
        i=r['number']
        hit=i==model['selected']
        missing,loss,_=criteria(r)
        reason='진단용 동결' if hit and missing else '동결' if hit else '선발 보존량·손실 순위'
        entry=row_base('delta',i,'',3,1,rank[i],hit,reason,r)
        fields=[name.split('_',3) for name in r['columns']]
        assert all(prefix=='motion' for prefix,_,_,_ in fields)
        devices=list(dict.fromkeys(x[1] for x in fields))
        moments=list(dict.fromkeys(x[2] for x in fields))
        motions=list(dict.fromkeys(x[3] for x in fields))
        assert len(motions)==r['bank_size'] and [f'motion_{a}_{b}_{c}' for a,b,c in itertools.product(devices,moments,motions)]==r['columns']
        entry.update(장비='|'.join(devices),구절집계='|'.join(moments),동작='|'.join(motions),
                     transform=r['transform'],paired=int(r['paired']),ridge=r['penalty'],
                     개발_OOF_MAE=r['oof'],선발_MAE=r['select'],평균목적=loss,
                     선발_표식상위2=r['positive_top2'],기준대비_부족=missing,
                     게이트통과=int(not missing),OOF_SHA256=r['fingerprint'])
        yield entry


def export(private, destination):
    root=private.resolve()
    destination.mkdir(parents=True,exist_ok=True)
    meta={}
    for name,fn in zip(TRACKS,(multi,phrases,returns,delta),strict=True):
        folder=root/name
        manifest=folder/'frozen.json'
        rows=list(fn(folder,read(manifest)))
        path=destination/(name+'.tsv')
        with path.open('w',encoding='utf-8',newline='') as stream:
            w=csv.DictWriter(stream,fieldnames=list(rows[0]),delimiter='\t',lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        meta[name]={'sha256':sha(path.read_bytes()),'frozen_sha256':sha(manifest.read_bytes())}
    (destination/'hashes.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
    verify(destination)


def verify_order(name, rows):
    by_id={int(r['설정_ID']):r for r in rows}
    if name=='multiaxis':
        dev=sorted(by_id,key=lambda i:(float(by_id[i]['개발_OOF손실']),i))
        assert all(int(by_id[i]['개발순위'])==rank for rank,i in enumerate(dev,1))
        contenders={i for i,r in by_id.items() if r['선발손실']!='미실행'}
        assert contenders==set(dev[:12])
        for i in set(dev)-contenders:
            assert by_id[i]['선발순위']=='미실행'
            assert all(v=='미실행' for k,v in by_id[i].items() if k.startswith('선발_'))
        order=sorted(contenders,key=lambda i:(float(by_id[i]['선발손실']),i))
    elif name=='phrases':
        def phrase_key(i):
            r=by_id[i]
            return (-int(r['게이트통과']),-float(r['최소균형개선']),-float(r['평균균형개선']),
                    (float(r['개발_상대변화RMS'])+float(r['선발_상대변화RMS']))/2,i)
        order=sorted(by_id,key=phrase_key)
    elif name=='returns':
        losses=defaultdict(list)
        for r in rows:
            losses[int(r['설정_ID'])].append(float(r['선발손실']))
        means={i:sum(values)/len(values) for i,values in losses.items()}
        assert all(len(v)==8 for v in losses.values())
        assert all(float(r['부분표본평균_선발손실'])==means[int(r['설정_ID'])] for r in rows)
        order=sorted(means,key=lambda i:(means[i],i))
    else:
        order=sorted(by_id,key=lambda i:(int(by_id[i]['기준대비_부족']),float(by_id[i]['평균목적']),i))
    rank={i:n+1 for n,i in enumerate(order)}
    for r in rows:
        if r['선발순위']!='미실행':
            assert int(r['선발순위'])==rank[int(r['설정_ID'])]


def verify(folder):
    manifest=read(folder/'hashes.json')
    post_fits={'multiaxis':5,'phrases':0,'returns':6,'delta':0}
    totals=[]
    for name,count,frozen_id in zip(TRACKS,COUNTS,(144,434,27,885),strict=True):
        path=folder/(name+'.tsv')
        if sha(path.read_bytes())!=manifest[name]['sha256']:
            raise ValueError('공개 TSV 지문 불일치 '+name)
        with path.open(encoding='utf-8',newline='') as stream:
            rows=list(csv.DictReader(stream,delimiter='\t'))
        ids={(r['설정_ID'],r['부분표본_ID']) for r in rows}
        assert len(rows)==len(ids)==count
        assert all(r['계열']==name and len(bytes.fromhex(r['체크포인트_행_SHA256']))==32 for r in rows)
        winners={int(r['설정_ID']) for r in rows if r['동결명세']=='1'}
        assert winners=={frozen_id}
        assert all(r['선발순위']=='1' for r in rows if r['동결명세']=='1')
        if name in ('multiaxis','delta'):
            assert len({r['OOF_SHA256'] for r in rows})==count
        if name=='multiaxis':
            assert sum(r['선발손실']!='미실행' for r in rows)==12
        if name in ('phrases','delta'):
            assert all(r['게이트통과']=='0' for r in rows)
        verify_order(name,rows)
        recorded=sum(int(r['개발_직접적합'])+int(r['선발용_전체훈련적합']) for r in rows)
        totals.append(recorded+post_fits[name])
        print(name,len(rows),len({r['설정_ID'] for r in rows}),recorded,post_fits[name])
    assert totals==[7745,10368,486,3840] and sum(COUNTS)==3680
    print('완료 설정·부분표본 3,680행, 모수 명세 3,260개, 직접 적합',sum(totals))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--private-run',type=Path,help='비공개 radarlearn-20261204 경로')
    ap.add_argument('--output',type=Path,default=HERE/'runs')
    ap.add_argument('--verify',action='store_true',help='공개 파일 지문과 합계만 검산')
    args=ap.parse_args()
    if args.verify and not args.private_run:
        verify(args.output)
    elif args.private_run and not args.verify:
        export(args.private_run,args.output)
    else:
        ap.error('--verify 또는 --private-run 중 하나를 지정하세요.')
