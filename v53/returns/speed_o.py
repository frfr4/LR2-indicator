"""Compare matched speed probes. Save all reversals, including ones that disappeared."""
from baseline_o import *

def main(left,right):
    d,_,ids,_,n,_=inputs()
    old=np.load(left);new=np.load(right)
    o=table(OUT/'charts-v53o.tsv.gz')
    goal=np.array([o[d.keys[i]][1:9] for i in ids],float)
    focus={r[:8] for r in ('8ab9993e','382e1d3f','498516ee','9c7fbabf','1aa6618d','3dc2a861')}
    rows={}
    for release,file,expected in [('N',old,n),('O',new,goal)]:
        np.testing.assert_array_equal(file['ids'],ids)
        v=file['v']
        np.testing.assert_array_equal(v[:,0],expected[:,PRIMARY])
        np.testing.assert_array_equal(v[:,0],v[:,1])
        np.testing.assert_array_equal(v[:,0,:5],v[:,2,:5])
        assert not v[:,2,5].any()
        speed=v[:,[3,0,4],:5]
        for label,vals in [('JACK',speed[:,:,3]),('CHORD',speed[:,:,4]),('peak5',speed.max(2))]:
            change=np.diff(vals,axis=1).min(1).round(2)
            print(release,label,int(sum(change<0)),float(change.min()))
            for i,j in enumerate(ids):
                md=d.keys[j]
                row=rows.setdefault((label,md),[label,md,d.c.titles[j]])
                row.extend([*vals[i],change[i]])
    keep=[r for r in rows.values() if min(r[6],r[10])<0 or r[1][:8] in focus]
    write(OUT/'speed.tsv',['axis','md5','title',*[v+'_'+q for v in ('N','O') for q in ('98','100','102','min_delta')]],keep)
if __name__=='__main__':main(*sys.argv[1:])
