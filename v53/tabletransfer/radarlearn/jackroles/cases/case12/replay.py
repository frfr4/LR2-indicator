"""12번 원본과 BPM만 바꾼 비공개 BMS를 S 파서·원점수로 재생한다."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
from bisect import bisect_right
from statistics import median
import subprocess
import sys

HERE=Path(__file__).resolve().parent
BLIND=HERE.parents[3]/'blind30'
sys.path.insert(0,str(BLIND))
from timing_audit import raw_timing

MD5='eda30df9fd5410e25dce7ae76c5a594d'
AXES='notes tech delay jack chord stamina scratch soflan'.split()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def material(data,rate,focus):
    # 이 원본은 난수 분기·확장 BPM·STOP이 없고, 변화는 채널 03으로만 쓰여 있다.
    assert not re.search(rb'(?im)^#(?:RANDOM|IF |BPM[0-9A-Z]{2}\s|\d{3}(?:08|09|SC):)',data)
    if rate==1 and not focus:
        return data
    lines=[];bpms=set()
    for line in data.splitlines():
        m=re.fullmatch(rb'#(\d{3})(\w\w):(\S+)',line.strip())
        if m:
            bar,ch,payload=m.groups();i=int(bar)
            if focus:
                if not 79<=i<=90:continue
                bar=f'{i-79:03d}'.encode()
                assert ch!=b'03'
            if ch==b'03':
                assert len(payload)%2==0
                bpms.update(payload[j:j+2] for j in range(0,len(payload),2) if payload[j:j+2]!=b'00')
                ch=b'08'
            line=b'#'+bar+ch+b':'+payload
        elif re.match(rb'#BPM\s',line,re.I):
            line=f'#BPM {(240 if focus else 210)*rate:g}'.encode()
        lines.append(line)
    defs=[b'#BPM'+token+b' '+format(int(token,16)*rate,'.10g').encode() for token in sorted(bpms)]
    return b'\n'.join(defs+lines)+b'\n'


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();p=a.private.resolve();dest=p/'jackroles-sections-20261204/case12';dest.mkdir(parents=True,exist_ok=True)
    original=p/'tabletransfer/charts'/(MD5+'.bms');data=original.read_bytes()
    assert hashlib.md5(data).hexdigest()==MD5
    previous=p/'blind30-followup-20261204/speed12'
    for script,binary,args,name in [
        ('section_speed.py','probe',[original,79,90,1.3],'windows'),
        ('section_speed_work.py','work-probe',[original,dest/'windows.json'],'work')]:
        with (dest/(name+'.json')).open('w') as f:
            subprocess.run([sys.executable,'-BS',BLIND/script,previous/binary,*map(str,args)],stdout=f,check=True)
    windows=json.loads((dest/'windows.json').read_bytes());work=json.loads((dest/'work.json').read_bytes())['rates']
    proof=json.loads((previous/'viewer-proof.json').read_bytes())
    view=previous/'viewer/SayakaIsBaka'
    assert all(sha(view/k)==v['sha256'] for k,v in proof.items())
    canvas=(view/'src/components/BmsCanvas.tsx').read_text()
    assert all(term in canvas for term in ('var i = 0; i < props.data.score.length','index: i,','g.index = param.index','new PIXI.Text(g.index'))
    assert 'score[object.measure]' in (view/'src/lib/bms.ts').read_text()
    scope={}
    for kind in ('whole','focus'):
        for rate in (1.,1.3):
            blob=material(data,rate,kind=='focus')
            m=hashlib.md5(blob).hexdigest();f=dest/(m+'.bms')
            if f.exists():assert f.read_bytes()==blob
            else:f.write_bytes(blob)
            scope[kind,rate]=f
    lines=list(scope.values())
    result=subprocess.check_output([p/'tabletransfer/native-cache/probe'],input=''.join(str(f)+'\n' for f in lines),text=True)
    (dest/'native.tsv').write_text(result)
    native={r['md5']:r for r in csv.DictReader(io.StringIO(result),delimiter='\t')}
    events={key:json.loads(subprocess.check_output([p/'identifiability-events/extract',path])) for key,path in scope.items()}
    tempo,stops,bars,lengths,_=raw_timing(data);lo,hi=bars[79],bars[91];all_edges=events['whole',1.]['edges']
    focus=[r for r in all_edges if lo-1e-9<=r[0]<hi-1e-9]
    reports={}
    for (kind,rate),f in scope.items():
        ev=events[kind,rate];nr=native[f.stem]
        original_rows=all_edges if kind=='whole' else focus
        assert len(ev['edges'])==len(original_rows)
        worst=0.
        for raw,copy in zip(original_rows,ev['edges']):
            assert raw[1:]==copy[1:]
            worst=max(worst,abs((raw[0]-(0 if kind=='whole' else lo))/rate-copy[0]))
        assert worst<1e-8
        assert ev['total']==300 and ev['rank']==3
        reports[f'{kind}_{rate}']=dict(judgements=ev['gauge_heads'],rank=ev['rank'],total=ev['total'],
            max_clock_error=worst,native_s_display={a:float(nr['axis_'+a]) for a in AXES},
            native_material_md5=f.stem)
    reduced_rank={}
    for rate,rank in windows['rank'].items():
        reduced_rank[rate]={}
        for axis,r in rank.items():
            best=r['outside_best_nonoverlap'][0]
            reduced_rank[rate][axis]={k:r[k] for k in ('windows','higher','equal')}
            reduced_rank[rate][axis]['best_other']=dict(bar=best['first_measure'],original_start_s=best['start'],scores=best['score'],
                rows=best['physical']['rows'],heads=best['physical']['key_heads'])
    work_ranks={}
    for rate in ('1.0','1.3'):
        now={k:r for k,r in work.items() if k.endswith('/'+rate)}
        work_ranks[rate]=dict(conditions=len(now),first_places=sum(r['higher']==0 for r in now.values()),
                  higher_min=min(r['higher'] for r in now.values()),higher_max=max(r['higher'] for r in now.values()),
                  standard={k:dict(left_right=r['left_right_work_per_s'],higher=r['higher'],
                                   outside_best_bar=r['outside_best_starts_in_measure']) for k,r in now.items() if k.startswith('1234567/')})
    assert len(focus)==12 and all((r[1]&127)==85 for r in focus)
    for rates in ('1.0','1.3'):
        for key in ('whole','focus'):
            scores=windows['section_scores'][key][rates];obs=reports[key+'_'+rates]['native_s_display']
            assert abs(scores[0]-obs['jack'])<.015 and abs(scores[1]-obs['chord'])<.015
    out=dict(md5=MD5,source_sha256=sha(original),viewer_zero_based=proof,
             source_range=dict(first_inclusive=79,last_inclusive=90,start_s=lo,end_exclusive_s=hi,measures_relative_to_4beat=[str(lengths[i]) for i in range(79,91)]),
             native_inputs=reports,tempo_bpm_changes=tempo,stops=stops,focus_edges=dict(key_lanes=[1,3,5,7],key_rows=12,key_heads=48,
                  restrike_intervals=44,interval_ms=[125.,125/1.3],lane_hz=[8.,10.4],
                  scratch_head_offsets_s=[r[0]-focus[0][0] for r in focus if r[1]&128],
                  ln_starts=sum(r[2].bit_count() for r in focus),ln_ends=sum(r[3].bit_count() for r in focus),
                  occupied_rows=sum(bool(r[4]|r[5]) for r in focus)),
             native_double={n:windows['section_scores'][n] for n in ('whole','focus')},equal_duration_rank=reduced_rank,hand_work_rank=work_ranks,
             historical_replay_identical=(json.loads((previous/'summary.json').read_bytes())==windows and json.loads((previous/'work.json').read_bytes())['rates']==work))
    # 원래 채보의 박자 경계로 묶은 실제 연속 건반행. 대상 밖에서 가장 긴 단일 고정축과
    # 가장 느린 등간격 다키 고정축을 하나씩 골라 동일 배속에 함께 비교한다.
    sys.path.insert(0,str(HERE.parent))
    from audit import prior, lanes
    t,m,_=prior.frames(p/'identifiability-events/extract',original)
    _,strict,_=prior.chains(p/'jackruns-20261204/extract',original,t,m)
    grouped={}
    for lane,idx in strict:
        if len(idx)>=4 and (t[idx[-1]]<lo-1e-8 or t[idx[0]]>=hi-1e-8):
            grouped.setdefault(idx,[]).append(lane)
    singles=[idx for idx,lanes_ in grouped.items() if len(lanes_)==1]
    gaps=lambda ix:[t[b]-t[a] for a,b in zip(ix,ix[1:])]
    mult=[ix for ix,lanes_ in grouped.items() if len(lanes_)>=2 and max(gaps(ix))-min(gaps(ix))<1.e-8]
    examples={'longest_single_lane':min(singles,key=lambda ix:(-len(ix),ix[0])),
              'slowest_uniform_multilane':min(mult,key=lambda ix:(-round(median(gaps(ix)),8),-len(ix),ix[0]))}
    out['outside_restrike_phrases']={}
    for name,ix in examples.items():
        ds=gaps(ix);med=median(ds)
        out['outside_restrike_phrases'][name]=dict(first_bar=bisect_right(bars,t[ix[0]]+1.e-8)-1,
            original_start=t[ix[0]],original_end=t[ix[-1]],fixed_lanes=grouped[ix],onsets=len(ix),
            distinct_grips=len({m[i] for i in ix}),median_gap_ms={str(r):1000*med/r for r in (1.,1.3)},
            median_gap_hz={str(r):r/med for r in (1.,1.3)},gap_ms_range=[min(ds)*1000,max(ds)*1000],
            first_grips=[lanes(m[i]) for i in ix[:4]])
    role_probe=p/'jackroles-sections-20261204/context/extract'
    first_key=next(r[0] for r in all_edges if r[1]&127)
    def roles(branch,mode,args,file):
        cmd=[role_probe,*(('--v1',) if branch=='v1' else ()),mode,*map(str,args),file]
        text=subprocess.check_output(cmd,text=True)
        row=next(csv.DictReader(io.StringIO(text),delimiter='\t'))
        assert row.pop('md5')==file.stem
        return {k:int(v) if k.endswith('_events') or k=='key_heads' else float(v) for k,v in row.items()}
    out['jackroles']={'extractor_source':'v53/tabletransfer/radarlearn/jackroles/extract.cpp',
                      'extractor_sha256':sha(role_probe),'source_md5':MD5,'rate_source':'scale original decoded times once'}
    for branch in ('v1','v2'):
        out['jackroles'][branch]={}
        for rate in (1.,1.3):
            clock=[lo-first_key-1.e-7,hi-first_key-1.e-7,rate]
            cropped=roles(branch,'--range',clock,original)
            context=roles(branch,'--context-range',clock,original)
            replayed=roles(branch,'--chart',[1.],scope['focus',rate])
            assert all(abs(v-replayed[k])<1.e-8 for k,v in cropped.items())
            out['jackroles'][branch][str(rate)]={'cropped':cropped,'context':context,
                'max_cost_delta_from_reparsed_material':max(abs(v-replayed[k]) for k,v in cropped.items())}
    assert out['historical_replay_identical']
    a.out.write_text(json.dumps(out,allow_nan=False,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
