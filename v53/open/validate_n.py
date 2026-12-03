from stress_n import replay,Study,Path,sys,np,HERE,PRIMARY
from probe import read,table
from cohort_l import write
import json
if __name__=='__main__':
    d=Study()
    ids,v=replay(d,Path(sys.argv[1]).resolve(),width=6)
    np.savez(sys.argv[2],ids=ids,v=v)
    old=np.load(sys.argv[3])
    np.testing.assert_array_equal(ids,old['ids'])
    out=HERE/'results'
    reports={r['md5'] for r in read(HERE/'screens.tsv')}
    focus=np.array([d.keys[i] in reports for i in ids])
    rows=table(out/'charts-v53n.tsv.gz')
    expected=np.array([rows[d.keys[i]][1:9] for i in ids],float)
    np.testing.assert_array_equal(v[:,0],expected[:,PRIMARY])
    checks={};bad=[]
    for tag,vals in [('M',old['v'][:,:,:6]),('N',v)]:
        np.testing.assert_array_equal(vals[:,0],vals[:,1])
        np.testing.assert_array_equal(vals[:,0,:5],vals[:,2,:5])
        assert not vals[:,2,5].any()
        z=vals[:,[3,0,4],:5]
        peaks=z.max(2)
        delta=np.diff(peaks,axis=1).min(1).round(2)
        for i in np.where(delta<0)[0]:bad.append([tag,d.keys[ids[i]],d.c.titles[ids[i]],*peaks[i],delta[i]])
        checks[tag]=dict(rows=len(ids),nonzero_scratch=int((vals[:,0,5]>0).sum()),
            changed=int((np.ptp(z.argmax(2),axis=1)>0).sum()),down=int((delta<0).sum()),
            worst=float(delta.min()),reports_down=int((delta[focus]<0).sum()))
    write(out/'reversals.tsv',['version','md5','title','peak98','peak100','peak102','worst_drop'],bad)
    (out/'stress.json').write_text(json.dumps(checks,indent=2)+'\n')
    print(checks)
