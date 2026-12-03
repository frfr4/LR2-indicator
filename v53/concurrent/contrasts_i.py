"""Keep onset times, counts and scratch rhythm matched across paired tasks."""
from contacts import HERE, NAMES, write
import sys
import numpy as np
import contrasts


def cases():
    out={}
    for step in (10,12,18):
        for name,seq in [('regular',(1,4,1,4,1,4)),('broken',(1,1,4,1,4,4))]:
            out[name+str(step)]=[(120+i*step,seq[i%6] | (128 if i%3==0 else 0)) for i in range(240)]
        # Translate the same scratch rhythm between two passages without
        # moving a single key. The first has a fixed anchor with a moving grip.
        keys=[(120+i*step,(3,5,9,17)[i%4]) for i in range(160)]
        start=120+160*step+1200
        keys+=[(start+i*step,(2,4,16,64)[i%4]) for i in range(160)]
        for name,tick in [('during',120),('separate',start)]:
            out[name+str(step)]=sorted(keys+[(tick+i*step,128) for i in range(160) if i%8 in (0,1,3,6)])
    return out


def check(measure,fitted):
    contrasts.HERE=HERE
    contrasts.report(measure)
    contrasts.scores(fitted)
    original=contrasts.patterns
    try:
        contrasts.patterns=cases
        x=contrasts.measure(measure)
        y=contrasts.measure(fitted)
    finally:
        contrasts.patterns=original
    write(HERE/'results/concurrent-tests.tsv',['case','contact','phase','rhythm','finger',*NAMES],
          [[name,*np.round(x[name][5,200:204],5),*y[name][:,0]] for name in x])
    for step in ('10','12','18'):
        a,b='during'+step,'separate'+step
        np.testing.assert_array_equal(y[a][:5],y[b][:5])
        assert x[a][5,203]>x[b][5,203] and y[a][5]>y[b][5]
        assert x['regular'+step][5,201]>x['broken'+step][5,201]
    print(len(x),'concurrent hand controls passed')


if __name__=='__main__':
    check(*sys.argv[1:])
