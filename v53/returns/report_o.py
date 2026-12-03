"""Build the O table from native clock replays. Retain the six other N columns verbatim."""
from baseline_o import *
from install_o import cache_table
from probe import read
from report_unit import compare
import hashlib

def games(d,tab,ids,n,solo,z):
    other=[0,1,2,5,6,7]
    np.testing.assert_array_equal(n[:,other],z[:,other])
    assert np.isfinite(z).all() and z.min()>=0
    a,b=(q[:,PRIMARY].argmax(1) for q in (n,z))
    low=d.hard[ids]<6
    assert sum(low)==110
    for subset in (PRIMARY,list(range(8))):
        np.testing.assert_array_equal(n[low][:,subset].argmax(1),z[low][:,subset].argmax(1))
    before=np.array([r[1:9] for r in tab.values()],float)
    after=before.copy();after[ids]=z
    summary={'cache':cache_table(),'changed_primary':int(sum(a!=b)),'low_verified':int(sum(low))}
    for name,scores in [('N',before),('O',after)]:
        record=stats(d,ids,solo,scores[ids])
        record['review']=roles(d,scores[:,PRIMARY])
        record['bands']={}
        for label,lo,hi in [('1-5',1,6),('6-14',6,15),('15-23',15,24),('24',24,25),('25',25,26),('26',26,27),('27+',27,100)]:
            mask=(d.hard>=lo)&(d.hard<hi)
            diff=abs(scores[mask].max(1)-reference(d.hard[mask]))
            record['bands'][label]=[int(mask.sum()),round(float(np.median(diff)),3),int(sum(diff>100))]
        print(name,record['review']['winner'],record['review']['covered'],record['review']['exact_all'],record['review']['within_roles'],record['jack'],record['solo'],record['bands'])
        summary[name]=record
    compare(d,{'N':before,'O':after},OUT)
    cols=['md5','title','user_id','user_primary','specialist','N_primary','O_primary',*[t+'_'+s for t in ['N','O'] for s in AXES]]
    def cases(indices):
        rows=[]
        for k in indices:
            i=ids[k]
            rows.append([d.keys[i],d.c.titles[i],d.votes.get(i,[''])[0],'+'.join(np.array(NAMES)[d.p[i]]),
                      NAMES[d.tags[i].argmax()] if solo[i] else '',NAMES[a[k]],NAMES[b[k]],*n[k],*z[k]])
        return rows
    ix={d.keys[i]:k for k,i in enumerate(ids)}
    write(OUT/'winners.tsv',cols,cases(np.where(a!=b)[0]))
    write(OUT/'review.tsv',cols,cases(np.where((d.p[ids,3:5]|d.s[ids,3:5]).any(1))[0]))
    write(OUT/'specialists.tsv',cols,cases(np.where(solo[ids]&d.tags[ids,3])[0]))
    screenshots=[r['md5'] for r in read(ROOT.parent/'open/screens.tsv')]
    review={r['id']:r['md5'] for r in read(ROOT.parent/'review/round1.tsv')}
    screenshots+=[review[s] for s in ('11-11','21-06','23-02','23-15','25-14','26-06','26-13','15-12')]
    write(OUT/'screens.tsv',cols,cases([ix[md] for md in screenshots]))
    for k,i in enumerate(ids):
        r=tab[d.keys[i]]
        assert r[-1]=='timed'
        r[4:6]=[f'{s:.2f}' for s in z[k,3:5]]
    body=''.join('\t'.join(r)+'\n' for r in tab.values()).encode()
    summary['sha256']=hashlib.sha256(body).hexdigest()
    (OUT/'charts-v53o.tsv.gz').write_bytes(gzip.compress(body,mtime=0))
    print('winner changes',sum(a!=b),summary['sha256'],summary['cache'])
    return summary

def main(path):
    d,tab,ids,m,n,solo=inputs()
    replay=np.load(path)
    np.testing.assert_array_equal(ids,replay['ids'])
    v=replay['v']
    assert v.shape==(2835,5,6)
    np.testing.assert_array_equal(v[:,0],v[:,1])
    np.testing.assert_array_equal(v[:,0,:5],v[:,2,:5])
    assert not v[:,2,5].any()
    z=n.copy();z[:,PRIMARY]=v[:,0]
    summary=games(d,tab,ids,n,solo,z)
    speed=v[:,[3,0,4],:5]
    rows=[]
    for label,s in [('JACK',speed[:,:,3]),('CHORD',speed[:,:,4]),('peak5',speed.max(2))]:
        change=np.diff(s,axis=1).min(1).round(2)
        for i in np.where(change<0)[0]:rows.append([label,d.keys[ids[i]],d.c.titles[ids[i]],*s[i],change[i]])
        summary[label+'_down']=[int(sum(change<0)),float(change.min())]
    write(OUT/'reversals.tsv',['axis','md5','title','at98','at100','at102','worst_drop'],rows)
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':main(Path(sys.argv[1]))
