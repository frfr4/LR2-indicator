"""실제 타건 시각이 정수 격자에서 정확히 표현되는 7키 재타 BMS 대조를 만든다."""
from collections import defaultdict
import argparse
import hashlib
import json
from pathlib import Path

LENGTHS=(1,2,3,4,5,6,8)
FREQUENCIES=(4,6,8,10,12,16,20,24,30)
TICKS=480  # 1초 격자
A,B,C,D=6,2,3,4
CHANNEL=('11','12','13','14','15','18','19')


def encode(events,bpm):
    measure=TICKS*240//bpm
    channels=defaultdict(dict)
    for t,ch in events:
        bar,at=divmod(t,measure)
        if at in channels[bar,ch]:
            raise ValueError('같은 채널·시각 중복')
        channels[bar,ch][at]='01'
    body=['#PLAYER 1','#TITLE jackruns physical control','#BPM '+str(bpm),
          '#RANK 2','#TOTAL 240','#LNTYPE 1','#WAV01 click.wav']
    for (bar,ch),hits in sorted(channels.items()):
        from math import gcd
        step=gcd(measure,*hits)
        data=['00']*(measure//step)
        for at in hits:
            data[at//step]='01'
        if bar>999:
            raise ValueError('3자리 BMS 마디 한계 초과')
        body.append(f'#{bar:03d}{ch}:'+''.join(data))
    return ('\n'.join(body)+'\n').encode('ascii')


def taps(n, mode):
    if mode=='single':
        return [(A,)]*n
    if mode=='fixed':
        return [(A,C)]*n
    if mode=='pivot':
        return [(A,C if i%2==0 else D) for i in range(n)]
    if mode=='disjoint':
        return [(A,C) if i%2==0 else (B,D) for i in range(n)]
    if mode=='alternating':
        return [(A,) if i%2==0 else (B,) for i in range(n)]
    raise ValueError(mode)


def create(dest):
    dest.mkdir(parents=True,exist_ok=True)
    cases=[]
    def add(name, times, keys, bpm=120, extras=(), **tags):
        events=[(t,CHANNEL[key-1]) for t,hit in zip(times,keys,strict=True) for key in hit]+list(extras)
        raw=encode(events,bpm)
        md=hashlib.md5(raw).hexdigest()
        p=dest/(md+'.bms')
        if p.exists() and p.read_bytes()!=raw:
            raise ValueError('MD5 충돌')
        p.write_bytes(raw)
        cases.append(dict(name=name,md5=md,bpm=bpm,key_taps=sum(map(len,keys)),
                          extra_marks=len(extras),**tags))
    for n in LENGTHS:
        for hz in FREQUENCIES:
            for control,blocks in [('fixed_blocks',12),('fixed_taps',120//n)]:
                assert TICKS%hz==0 and (control!='fixed_taps' or n*blocks==120)
                stride=4*TICKS
                times=[TICKS+g*stride+i*TICKS//hz for g in range(blocks) for i in range(n)]
                add(f'{control}-{n}-{hz}',times,taps(n*blocks,'single'),kind=control,n=n,hz=hz)
    for hz in (6,12,24):
        times=[TICKS+g*4*TICKS+i*TICKS//hz for g in range(12) for i in range(8)]
        for mode in ('single','fixed','pivot','disjoint','alternating'):
            add(f'grip-{mode}-{hz}',times,taps(8,mode)*12,kind='grip',mode=mode,hz=hz)
        for size in (2,3):
            keys=([(A,)]*size+[(B,)]*size)*5
            t=[TICKS+i*TICKS//hz for i in range(len(keys))]
            add(f'altbursts-{size}-{hz}',t,keys,kind='altbursts',n=size,hz=hz)
        t=[TICKS+i*TICKS//hz for i in range(8)]
        inter=[(v+TICKS//(2*hz),CHANNEL[B-1]) for v in t[:-1]]
        add(f'anchor-every-{hz}',t,taps(8,'single'),extras=inter,kind='anchor_every',n=8,hz=hz)
        add(f'anchor-sparse-{hz}',t,taps(8,'single'),extras=[inter[1],inter[4]],kind='anchor_sparse',n=8,hz=hz)
    t=[TICKS+i*TICKS//16 for i in range(8)]
    for mode,extra in [('plain',[]),('key_tap',[(t[0],'19')]),('key_ln',[(t[0],'59'),(t[-1]+60,'59')]),
                       ('scratch_tap',[(t[0],'16')]),('scratch_ln',[(t[0],'56'),(t[-1]+60,'56')])]:
        add('hold-'+mode,t,taps(8,'single'),extras=extra,kind='hold',mode=mode)
    for bpm in (120,240):
        add('clock-'+str(bpm),t,taps(8,'single'),bpm=bpm,kind='bpm_notation')
    add('literal-one-tap',[TICKS],[(A,)],kind='literal_one')
    (dest.parent/'cases.json').write_text(json.dumps(cases,indent=2)+'\n')
    print(len(cases),'조건, 서로 다른 BMS',len({c['md5'] for c in cases}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    create(parser.parse_args().destination)
