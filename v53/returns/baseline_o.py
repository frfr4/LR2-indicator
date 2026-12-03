"""Freeze M and N wins, user judgements and specialist cohorts before revising JACK/CHORD."""
from pathlib import Path
import sys, gzip, json
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'results'
sys.path.insert(0,str(ROOT.parent/'open'))
from report_n import Study,PRIMARY,NAMES,roles,reference,np,select,blind,panels,write,AXES
from probe import table
from replay_n import auxiliary

def inputs():
    d=Study()
    tab=table(ROOT.parent/'open/results/charts-v53n.tsv.gz')
    assert list(tab)==d.keys and len(tab)==6238
    ids=np.array([i for i,k in enumerate(d.keys) if tab[k][-1]=='timed'])
    assert len(ids)==2835
    m=auxiliary(d,ids)[:,:8]
    n=np.array([tab[d.keys[i]][1:9] for i in ids],float)
    solo=(d.tags.sum(1)==1)&~panels(d)[0]&blind(d)&select(d)
    assert solo.sum()==363 and solo[ids].sum()==363
    return d,tab,ids,m,n,solo

def stats(d,ids,solo,z):
    w=z[:,PRIMARY].argmax(1)
    correct=w==d.tags[ids].argmax(1)
    spec=solo[ids]
    return dict(wins=dict(zip(NAMES,map(int,np.bincount(w,minlength=6)))),
                solo=int(sum(correct&spec)),jack=int(sum(correct&spec&d.tags[ids,3])),
                jack_total=int(sum(spec&d.tags[ids,3])),chord_total=int(sum(spec&d.tags[ids,4])))
def main():
    d,tab,ids,m,n,solo=inputs()
    a,b=[z[:,PRIMARY].argmax(1) for z in (m,n)]
    rows=[[d.keys[i],d.c.titles[i],NAMES[a[k]],NAMES[b[k]],*m[k,3:5],*n[k,3:5]]
          for k,i in enumerate(ids) if a[k]!=b[k] and {a[k],b[k]}=={3,4}]
    assert len(rows)==59 and sum(a[k]==3 and b[k]==4 for k in range(len(ids)))==53
    write(OUT/'flips-m-n.tsv',['md5','title','M','N','M_JACK','M_CHORD','N_JACK','N_CHORD'],rows)
    for tag,z in [('M',m),('N',n)]:print(tag,stats(d,ids,solo,z))

if __name__=="__main__":main()
