"""원본 차분 특징의 집계·선행 S 상관과 디코더를 거친 합성 검산."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import tempfile
from run import validate


def rank(v):
    result=[0.]*len(v)
    ordered=sorted(range(len(v)),key=v.__getitem__)
    start=0
    while start<len(v):
        end=start+1
        while end<len(v) and v[ordered[end]]==v[ordered[start]]: end+=1
        for j in range(start,end): result[ordered[j]]=(start+end-1)*.5
        start=end
    return result


def chart_controls(exe):
    header=b'#PLAYER 1\n#BPM 240\n#TOTAL 400\n'
    base=b'#00112:0101010101010101\n#00119:01000001\n#00211:01\n'
    with tempfile.TemporaryDirectory() as temp:
        def read(source):
            md=hashlib.md5(source).hexdigest();path=Path(temp)/(md+'.bms');path.write_bytes(source)
            p=subprocess.run([exe],input=str(path)+'\n',text=True,capture_output=True,check=True)
            lines=p.stdout.splitlines();validate(lines,[md])
            return [float(v) for v in lines[1].split('\t')[1:]]
        a=read(header+base)
        for total in (25,205,800):
            if read(header.replace(b'TOTAL 400',f'TOTAL {total}'.encode())+base)!=a:
                raise ValueError('TOTAL이 동작 비용에 영향을 줌')
        if read(header+base+b'#00151:01010000\n')==read(header+base+b'#00151:01000001\n'):
            raise ValueError('건반 LN 진행 중 동작 비용을 잃음')
        if read(header+base+b'#00156:01010000\n')==read(header+base+b'#00156:01000001\n'):
            raise ValueError('스크래치 LN 진행 중 동작 비용을 잃음')
    return dict(total_variants=4,changed_key_ln_tail=True,changed_scratch_ln_tail=True)


def verify(exe,control,table):
    folder=table/'endurance'
    base={}
    with (table/'native.tsv').open() as f:
        for row in csv.DictReader(f,delimiter='\t'):
            base[row['md5']]={(dev,field):float(row[f'motion_{dev}_{field}'])
                for dev in ('keyboard','controller') for field in ('eighth_endurance','suffix_effort')}
    measurements={}; count=same=0
    feat=folder/'features.tsv'
    with feat.open() as f:
        for row in csv.DictReader(f,delimiter='\t'):
            count+=1;md=row['md5']
            if md not in base: raise ValueError('S 입력 누락')
            check=base.pop(md)
            same+=all(row[k]==row['shuffle_'+k[5:]] for k in row if k.startswith('real_'))
            for rate in (12,24,48):
                for dev in ('keyboard','controller'):
                    for s,prior in (('peak_leading','eighth_endurance'),('tail_leading','suffix_effort')):
                        suffix=f'r{rate}_{dev}_{s}_mean'
                        x,y,z=measurements.setdefault(suffix,([],[],[]))
                        x.append(float(row['real_'+suffix]));y.append(float(row['shuffle_'+suffix]));z.append(check[dev,prior])
    if count!=6420 or base: raise ValueError('불완전한 검산 원본')
    records={}
    for k,(x,y,z) in measurements.items():
        records[k]=dict(real_median=round(statistics.median(x),4),shuffle_median=round(statistics.median(y),4),
                        real_min=round(min(x),5),real_max=round(max(x),4),real_zero=sum(v==0 for v in x),
                        rho_prior_s=round(statistics.correlation(rank(x),rank(z)),5))
    q=json.loads((folder/'manifest.json').read_bytes())
    if q['features_sha256']!=hashlib.sha256(feat.read_bytes()).hexdigest(): raise ValueError('특징 SHA 불일치')
    return dict(**q,identical_real_shuffle_vectors=same,observed=records,
                impulse_controls=json.loads(subprocess.check_output([control])),bms_controls=chart_controls(exe))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('extract',type=Path);p.add_argument('controls',type=Path);p.add_argument('table',type=Path)
    a=p.parse_args()
    print(json.dumps(verify(a.extract.resolve(),a.controls.resolve(),a.table.resolve()),sort_keys=True,indent=2))
