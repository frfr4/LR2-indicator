"""Controls for a released digit, returns behind the other hand and pulse changes."""
from collections import Counter
import sys
import numpy as np
from audit_k import HERE, OUT, NAMES, write
import contrasts_j
from controls import bms


def charts():
    examples={}
    for step in (10,12,18):
        def fixed(keys):
            return [(120+i*step,k) for i,k in enumerate(keys)]
        # Equal masks, order changed only. 1357 -> 157 releases the inner
        # finger while the other three have to continue the same cycle.
        locked=[85]*8+[81]+[2,5,8,20]
        for name,seq in (("lift",locked),("widen",locked[::-1]),
                         ("return",[1,16,1,16,2,32,2,32]*30),
                         ("swap",[1,16,2,32,1,16,2,32]*30),
                         ("exchange",[3,12,3,12]*60),("repeat",[3,3,12,12]*60),
                         ("singles",[1,2,4,2]*60),("doubles",[1,1,2,2,4,4,2,2]*30)):
            examples[name+str(step)]=fixed(seq)
        for name,vary in (("even",False),("uneven",True)):
            examples[name+str(step)]=[(120+i*step+(4 if vary and i%2 else 0),128) for i in range(241)]
    # Fixed 25 ms gaps, four hits. A response to a spike must not be
    # interchangeable with a sustained repeated key.
    for n in (4,21,237,1199,3601):
        examples["run"+str(n)]=[(120+i*3,1) for i in range(n)]
    return examples


def check(measure,fitted):
    contrasts_j.HERE=HERE
    contrasts_j.check(measure,fitted)
    examples=charts()
    cases={k:bms(v) for k,v in examples.items()}
    x=contrasts_j.compare(measure,cases)
    y={name:values[:,0] for name,values in contrasts_j.compare(fitted,cases).items()}
    rows=[]
    for step in ("10","12","18"):
        for first,other,axis,col in (("lift","widen",1,233),("return","swap",3,240),
                ("exchange","repeat",0,235),("singles","doubles",2,234),("uneven","even",5,237)):
            a,b=first+step,other+step
            left,right=examples[a],examples[b]
            assert Counter(k for _,k in left)==Counter(k for _,k in right)
            assert (left[0][0],left[-1][0])==(right[0][0],right[-1][0])
            if first!="uneven":
                assert [t for t,_ in left]==[t for t,_ in right]
            assert x[a][axis,col]>x[b][axis,col],a
            assert y[a][axis]>y[b][axis],(a,y[a],y[b])
            rows.append([a,b,NAMES[axis],col,round(x[a][axis,col],5),round(x[b][axis,col],5),
                         y[a][axis],y[b][axis]])
    duration=[]
    for n in (4,21,237,1199,3601):
        name="run"+str(n)
        duration.append([n,round((n-1)*.025,3),*np.round(x[name][3,233:238],5),*y[name]])
    write(OUT/"motor-pairs.tsv",["first","other","axis","input","first_effort","other_effort","first_score","other_score"],rows)
    write(OUT/"duration.tsv",["heads","seconds","attack","carry","energy","dose","shift",*NAMES],duration)
    assert all(row[-3]>0 for row in duration)
    assert all(a[-3]<=b[-3] for a,b in zip(duration,duration[1:]))
    assert duration[0][-3]<duration[1][-3]
    print(len(rows),"matched input contrasts and",len(duration),"durations passed")


if __name__=="__main__":
    check(*sys.argv[1:])
