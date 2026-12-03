"""Independently reconstruct the strongest lane and its local contributions."""
import csv
from math import sqrt, exp
from contacts import HERE, Study, write

OUT=HERE/'results'


def recover(t,scale):
    return 1/(1+(t/scale)**4)


def trace(events):
    # Reconstruct from integer timestamps, retaining each positive contribution.
    last=[None]*7
    repeats=[0.]*7
    attached=[0.]*7
    terms=[[] for _ in range(7)]
    deck=[]
    change=0.
    between=0
    prev=None
    for n,(us,keys,scratch) in enumerate(events):
        keys=int(keys)&127
        if not keys and not scratch:
            continue
        if prev is not None:
            change*=exp(-(us-prev)*1.e-6/2.8)
        prev=us
        if scratch:
            if len(deck)>=2:
                g=max(.001,(deck[-1]-deck[-2])*1.e-6)
                t=max(.001,(us-deck[-1])*1.e-6)
                change+=recover(t,.38)*.2/(t+.04)*abs(g-t)/max(g,t)*recover(g,.42)*sqrt(1+between)
            deck.append(us)
            between=0
        else:
            between+=keys.bit_count()
        for j in range(7):
            if not keys&(1<<j):
                continue
            prior=last[j]
            last[j]=(us,keys)
            if prior is None:
                continue
            t=max(.001,(us-prior[0])*1.e-6)
            h=recover(t,.235)
            repeats[j]=h*(1+.91*repeats[j])
            attached[j]=h*(bool(scratch)+.85*attached[j])
            if prior[1]==keys:
                continue
            force=h*.16/(t+.04)*repeats[j]*attached[j]*change/2.8
            if force>0:
                terms[j].append((force**2,n,us,us-prior[0],prior[1],keys,int(bool(scratch))))
    energy=[sum(v[0] for v in lane) for lane in terms]
    j=max(range(7),key=energy.__getitem__)
    return sqrt(energy[j]),j+1,sorted(terms[j],reverse=True)


def shape(k):
    return ''.join(str(j+1) for j in range(7) if k&(1<<j))


def main():
    d=Study()
    with (OUT/'signals.tsv').open() as source:
        table={v['md5']:v for v in csv.DictReader(source,delimiter='\t')}
    assert len(table)==249 and table.keys()==d.events.keys()
    records=[]
    for md,v in table.items():
        events=d.events[md]
        value,key,terms=trace(events)
        assert abs(value-float(v['finger']))<.000051,(md,value,v['finger'])
        if value<.00005:
            continue
        share=sum(t[0] for t in terms[:5])/(value**2)
        for rank,(e,n,us,dt,old,new,scratch) in enumerate(terms[:5],1):
            records.append([v['id'],md,key,round(value,4),round(share,5),rank,round(e/value**2,5),
                            n,us,dt,shape(old),shape(new),scratch])
    write(OUT/'events.tsv',['id','md5','key','finger','top5_share','rank','share','row',
                            't_us','interval_us','from_keys','to_keys','scratch'],records)
    print(len(table),'finger energies verified;',len(records),'local contributions')


if __name__=='__main__':
    main()
