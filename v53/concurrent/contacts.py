"""Examine surrounding actions, including charts with unmapped primary skills."""
import sys
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
H=HERE.parent/'recovery_hand'
sys.path.insert(0,str(H))
from baseline import Study, NAMES, write


def audit(events):
    rows=[(t,k) for t,k,s in events if k]
    scratches=[(t,k) for t,k,s in events if s]
    kt=np.asarray([t for t,k in rows])
    st=np.asarray([t for t,k in scratches])
    ns=len(st)
    heads=sum(int(k).bit_count() for t,k in rows)
    adjacent=sum(k!=0 for t,k in scratches)
    widths=[int(k).bit_count() for t,k in scratches]
    repeat=swap=double=turn=rapid=near=span=0
    for t,k in scratches:
        j=kt.searchsorted(t)
        lo=kt.searchsorted(t-120000)
        hi=kt.searchsorted(t+120000,side='right')
        near+=sum(int(v).bit_count() for _,v in rows[lo:hi])-int(k).bit_count()
        prev=rows[j-1][1] if j>0 and t-kt[j-1]<=120000 else 0
        next_=rows[j+int(bool(k))][1] if j+int(bool(k))<hi else 0
        for edge in [7,112]:
            now=k&edge
            incoming=prev&edge
            outgoing=next_&edge
            repeat+=int(bool(now & (incoming|outgoing)))
            swap+=int(bool(now and (incoming or outgoing) and (now!=incoming and now!=outgoing)))
            double+=int(int(now).bit_count()>=2)
            turn+=int(bool(incoming and outgoing and incoming!=outgoing))
            rapid+=int(bool(incoming and not now and outgoing))
        span+=int(bool(k&7 and k&112))
    d=np.diff(st)*1.e-3
    pairs=both=retained=handover=narrow=triple=0
    q=p=0
    for j,(t,k) in enumerate(rows):
        if j and t-rows[j-1][0]<=160000:
            pairs+=1
            narrow+=int(bool(k&p) and min(k.bit_count(),p.bit_count())==1)
            both+=int(bool(k&p) and min(k.bit_count(),p.bit_count())>=2)
            retained+=int(bool(k&p&q))
            handover+=int(bool(k&p and p&q and not k&p&q))
            triple+=int(bool(k&p and min(k.bit_count(),p.bit_count())>=3))
        q,p=p,k
    return [len(rows),heads,ns,adjacent,*(np.round(np.quantile(d,[.1,.5]),1) if len(d) else [-1,-1]),
            int(sum(d<180)),int(sum(d<125)),sum(widths),span,near,repeat,swap,double,turn,rapid,
            pairs,narrow,both,triple,retained,handover]


if __name__=="__main__":
    d=Study()
    rows=[]
    for md,e in d.events.items():
        i=d.index[md]
        code,p,s,_=d.votes.get(i,("-",[],[],""))
        rows.append([code,md,"+".join(p),"+".join(s),*audit(e)])
    write(HERE/"results/contacts.tsv",["id","md5","primary","secondary","rows","keys","deck","sync",
          "p10_ms","median_ms","fast180","fast125","keys_on","both_sides","keys_around","same_finger",
          "change","multiple","cross","return","pairs","narrow","shared","wide","stayed","rotated"],sorted(rows))
