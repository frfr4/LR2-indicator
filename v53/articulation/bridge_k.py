"""Compare a returning finger to the same pulse heard with its other hand silent."""
import sys
import numpy as np
from scipy.optimize import curve_fit
from audit_k import OUT,write
from contrasts_j import compare
from controls import bms


def projected(measure,score):
    cases={}
    for step in (5,6,8,10,12,15,18,21,24):
        for heads in (2,4,8,16,32,64,128,256):
            t=[(120+i*2*step,1) for i in range(heads)]
            cases[step,heads,"one"]=bms(t)
            cases[step,heads,"two"]=bms(sorted(t+[(u+step,16) for u,_ in t[:-1]]))
    x=compare(measure,cases)
    y=compare(score,cases)
    rows=[]
    for step,n,variant in cases:
        if variant=="one":
            one,two=(step,n,"one"),(step,n,"two")
            assert x[one][3,239]==x[one][3,240]==0.
            z=np.sqrt(x[two][3,239]*x[two][3,240])
            rows.append([step,n,round(2000*step/120,3),z,y[one][3,0],y[two][3,0]])
    return np.asarray(rows)


def fit(data):
    def f(z,gain,span):
        return gain*z/np.hypot(1.,z/span)
    x,y=data[:,3:5].T
    params=curve_fit(f,x,y,p0=[15.,16.],bounds=(0.,np.inf))[0]
    return params,float(np.mean(abs(f(x,*params)-y)))


if __name__=="__main__":
    data=projected(*sys.argv[1:])
    params,error=fit(data)
    np.testing.assert_array_equal(np.round(params,1),[12.7,42.4])
    assert len(data)==72 and (data[:,5]>0).all()
    print("projection fit and final mean absolute difference",params,error,np.mean(abs(data[:,4]-data[:,5])))
    write(OUT/"alternating.tsv",["ticks","heads","same_key_ms","effort","solo_JACK","alternating_JACK"],np.round(data,6))
