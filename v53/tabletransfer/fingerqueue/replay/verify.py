"""공개 배포자가 제공한 NORMAL 리플레이 한 개와 정확한 7키 BMS를 확인한다."""
import argparse
import base64
from bisect import bisect_left, bisect_right
import csv
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import struct
import subprocess
from urllib.request import urlopen

REV='68b96351eeac89af201a89bd21b9cc131b37eaaf'
RAW=f'https://raw.githubusercontent.com/chuang1213/BmsReplayViewer/{REV}/'
CK='bc1462814a47c6a0e2d6a6779014f78e8f6f94c3b49ab6ecb9a5752d18137e16'
MD5='eeff3a9a7cd557a05308ba1296752db2'
FILE=CK+'_088_Normal.brd'


def get(work, filename, path):
    f=work/filename
    if not f.is_file():
        payload=urlopen(RAW+path,timeout=15).read()
        f.write_bytes(payload)
    return f.read_bytes()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    x=parser.parse_args();p=x.private.resolve();w=p/'fingerqueue-evidence-20261204';w.mkdir(mode=0o700,exist_ok=True)
    lf=get(w,'anata_g24.bme','testfiles/sp/anata_g24.bme')
    brd=get(w,FILE,'testfiles/sp/'+FILE)
    evidence=get(w,'archive.md','archive.md').decode()
    data=json.loads(gzip.decompress(brd))
    assert data['sha256']==CK and b'\r' not in lf
    chart=lf.replace(b'\n',b'\r\n')
    assert hashlib.sha256(chart).hexdigest()==CK and hashlib.md5(chart).hexdigest()==MD5
    original=p/'tabletransfer/charts'/(MD5+'.bms')
    assert chart==original.read_bytes()
    assert b'#RANDOM' not in chart.upper() and b'#IF ' not in chart.upper()
    assert (data.get('randomoption',0),data.get('randomoption2',0),data.get('doubleoption',0))==(0,0,0)
    assert data.get('laneShufflePattern')==[None]
    payload=gzip.decompress(base64.urlsafe_b64decode(data['keyinput']))
    events=list(struct.iter_unpack('<bq',payload))
    assert len(payload)==9*len(events)
    assert all(a[1]<=b[1] for a,b in zip(events,events[1:]))
    assert all(1<=abs(s)<=8 for s,_ in events)
    assert f'{len(events)} 帧、seed={data["randomoptionseed"]}' in evidence
    assert f'真实 BRD 新版: {sum(s>0 for s,t in events)} hits' in evidence
    edges=json.loads(subprocess.check_output([p/'identifiability-events/extract',original]))
    assert edges['md5']==MD5 and edges['mode']==7
    # 파일 식별자 기준으로만 이전 평가 데이터와 연결하며 판정표는 읽지 않는다.
    cohorts={}
    for tag,path in [('existing_6420',p/'tabletransfer/native.tsv'),('external_768',p/'radarlearn-20261204/data/external/native.tsv')]:
        with path.open() as f:cohorts[tag]=sum(r['md5']==MD5 for r in csv.DictReader(f,delimiter='\t'))
    # 원래 1배속·오프셋 0 가정의 시계 일치 여부만 살핀다. 지터와 게임 판정은 다르다.
    # 같은 레인의 이웃 노트가 양쪽 모두 240ms 이상 떨어진 건반음에 한해 ±120ms의
    # 유일한 키다운을 대응시킨다. 판정 창 밖 입력, 미스·여분 입력을 임의 매칭하지 않는다.
    pairs=[];eligible=0
    for j in range(7):
        notes=[r[0] for r in edges['edges'] if r[1]&(1<<j)]
        taps=[t/1.e6 for s,t in events if s==j+1]
        for i in range(1,len(notes)-1):
            a,b,c=notes[i-1:i+2]
            if min(b-a,c-b)<.240:continue
            eligible+=1
            u,v=bisect_left(taps,b-.120),bisect_right(taps,b+.120)
            if v-u==1:pairs.append((b,taps[u],j))
    pairs.sort()
    with (w/'isolated-keys.tsv').open('w') as f:
        f.write('chart_s\tpress_s\tlane_1based\n')
        f.writelines(f'{a:.9f}\t{b:.6f}\t{j+1}\n' for a,b,j in pairs)
    assert len(pairs)>0
    q=len(pairs)//4
    def shift(sub):return median((b-a)*1000 for a,b,_ in sub)
    out=dict(fixture_commit=REV,chart_sha256=CK,source_lf_sha256=hashlib.sha256(lf).hexdigest(),
             brd_sha256=hashlib.sha256(brd).hexdigest(),source_fixture_count=1,sha_md5_matches_private=True,
             cohort_membership=cohorts,mode=edges['mode'],native_judgements=edges['gauge_heads'],
             elapsed_input_s=(events[-1][1]-events[0][1])/1.e6,events=len(events),presses=sum(s>0 for s,t in events),
             releases=sum(s<0 for s,t in events),keychannels=len({abs(s) for s,_ in events}),fixture_author_declares_real_brd=True,
             setup={'fixture':'NORMAL','stored_shuffle':[None],'randomoption_default':0,'keyboard_or_controller':None,
                    'audio_rate':None,'input_offset':None,'per_note_judgments_present':False},
             zero_offset_one_rate_diagnostic={'isolated_chart_heads':eligible,'unique_same_key_presses':len(pairs),
                 'signed_press_minus_chart_median_ms':shift(pairs),'first_quartile_median_ms':shift(pairs[:q]),
                 'last_quartile_median_ms':shift(pairs[-q:])},fitted_models=0)
    x.out.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
