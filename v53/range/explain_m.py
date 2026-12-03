"""Trace each reported score and independently check all 16,530 action choices."""
import csv
import re
import sys
import numpy as np
from calibration_m import HERE, OUT, Study, NAMES, write, header


def explain(d,ids,x):
    anchors=(HERE/"anchors_m.hpp").read_text()
    assert header(d,ids,x)==anchors
    motor,pressure,wrist,points=map(float,re.findall(r"=(\d+\.\d+)",anchors))
    scales=np.array([list(map(float,row.split(","))) for row in re.findall(r"\{([0-9.,]+)\}",anchors)])
    risk=(HERE.parent/"transfer/risk_j.hpp").read_text()
    slope=float(re.search(r"headerSlope=([0-9.]+)",risk)[1])
    cost=np.exp(slope*x[:,:,8])
    effort=x[:,:,3]/pressure
    effort[:,-1]=x[:,-1,4]/wrist
    ratio=np.sqrt(x[:,:,2]/motor*effort)
    rate=(x[:,:,5:8]/scales).mean(2)
    t=np.clip((rate-.55)/.9,0.,1.)
    intensity=points*np.maximum(0.,1.+1.5*(ratio-1.05))*cost
    repetition=points*np.sqrt(.5*rate)*t*t*(3.-2.*t)*cost
    paths=np.stack((x[:,:,0],intensity,repetition),axis=2)
    rounded=np.floor(paths*100.+.5)/100.
    np.testing.assert_array_equal(rounded.max(2),x[:,:,1])
    labels=np.asarray(["L2","intensity","rate"])[rounded.argmax(2)]
    print("All actions",np.unique(labels,return_counts=True))
    with (HERE/"screens.tsv").open() as f:
        pos={d.keys[i]:n for n,i in enumerate(ids)}
        examples=[pos[r["md5"]] for r in csv.DictReader(f,delimiter="\t")]
    rows=[]
    for i in examples:
        key=ids[i]
        for a,name in enumerate(NAMES):
            rows.append([d.keys[key],d.c.titles[key],name,round(ratio[i,a],5),round(rate[i,a],5),
                         round(cost[i,a],5),*rounded[i,a],labels[i,a],x[i,a,1],int(a==x[i,:,1].argmax())])
    write(OUT/"paths.tsv",["md5","title","axis","relative_load","relative_rate","total_factor",
                           "L2","intensity","rate","chosen","M","highest_action"],rows)


if __name__=="__main__":
    with np.load(sys.argv[1],allow_pickle=False) as saved:
        explain(Study(),saved["ids"],saved["x"])
