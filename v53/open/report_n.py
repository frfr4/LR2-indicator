"""Report M and N with the same timestamps, HARD observations and chart order."""
from install import cache_table
from replay_n import HERE,Study,PRIMARY,NAMES,np,sys,before,auxiliary,targets
from probe import AXES,read
from report_k import roles
from report_unit import compare
from cohort_l import select,blind,panels,write
from scipy.interpolate import PchipInterpolator

def reference(stars):
    x,y=np.loadtxt(HERE.parent/"research/results/scale-reference.csv",delimiter=",",skiprows=1).T[:2]
    clipped=np.clip(stars,x[0],x[-1])
    slope=np.where(stars<x[0],(y[1]-y[0])/(x[1]-x[0]),(y[-1]-y[-2])/(x[-1]-x[-2]))
    return PchipInterpolator(x,y)(clipped)+(stars-clipped)*slope
from price_k import development
from select_upper import support
import hashlib,gzip,json
OUT=HERE/'results'

def report(d,ids,n):
    tab=before()
    rows=list(tab.values())
    added=targets()
    assert d.keys==list(tab) and len(rows)==6238
    assert list(ids)==[i for i,r in enumerate(rows) if r[-1]=='timed' or r[0] in added]
    assert set(np.flatnonzero(np.isfinite(d.hard)))<=set(ids)
    assert n.shape==(2835,8) and np.isfinite(n).all() and n.min()>=0
    m=np.array([r[1:9] for r in rows],float)
    m[ids]=auxiliary(d,ids)[:,:8]
    v=m.copy();v[ids]=n
    for i in ids:rows[i][1:9]=[f'{s:.2f}' for s in v[i]];rows[i][-1]='timed'
    old=before()
    for i,r in enumerate(rows):
        assert old[r[0]][9:-1]==r[9:-1]
        if r[-1]=='summary':assert old[r[0]]==r
    blob=''.join('\t'.join(r)+'\n' for r in rows).encode()
    (OUT/'charts-v53n.tsv.gz').write_bytes(gzip.compress(blob,mtime=0))
    ver={'M':m,'N':v}
    compare(d,ver,OUT)
    solo=(d.tags.sum(1)==1)&~panels(d)[0]&blind(d)&select(d)
    dev=development(d)|support(d)
    timed=np.isin(np.arange(len(rows)),ids)
    changes=m[:,PRIMARY].argmax(1)!=v[:,PRIMARY].argmax(1)
    brief=dict(rows=len(rows),timed=len(ids),provisional=len(rows)-len(ids),new=len(added),
               cache=cache_table(),sha256=hashlib.sha256(blob).hexdigest(),winner_changes=int(changes.sum()),
               hard_count=int(np.isfinite(d.hard).sum()),solo=int(solo.sum()))
    levels=[];obs=[];oj=np.array([int(r['oj'] or -1) for r in d.stats])
    for tag,z in ver.items():
        xs=z[:,PRIMARY]
        brief[tag]=dict(review=roles(d,xs),solo_correct=int(sum(d.tags[solo].argmax(1)==xs[solo].argmax(1))),
                 scroll_counts=[int(sum(z[:,7]>=k)) for k in [600,800,1000]],scroll_max=float(z[:,7].max()))
        for band in range(1,int(np.nanmax(d.hard))+1):
            use=(d.hard>=band)&(d.hard<band+1)
            if not use.any():continue
            for name,sel in [('all',use),('outside',use&~dev),('1000+',use&(d.players>=1000))]:
                if not sel.any():continue
                err=z[sel].max(1)-reference(d.hard[sel])
                levels.append([band,tag,name,int(sel.sum()),int(timed[sel].sum()),int(changes[sel].sum()),
                     *np.round([np.median(err),np.median(abs(err)),np.mean(abs(err)),np.quantile(abs(err),.9)],3),
                     int(sum(abs(err)>100))])
        for g in range(0,9):
            member=oj==g;sel=member&timed
            if sel.any():
                lead=sel&(xs.argmax(1)==2)
                obs.append([g,tag,int(member.sum()),int(sel.sum()),round(float(np.median(xs[sel].max(1))),2),
                            int(lead.sum()),round(float(np.median(xs[lead,2])),2) if lead.any() else ''])
    write(OUT/'levels.tsv',['HARD','version','sample','n','timed','changed_primary_M_N','median_bias','median_abs','mae','p90','beyond100'],levels)
    write(OUT/'oj.tsv',['oj','version','total','timed','median_top6','DELAY_first','median_when_DELAY_first'],obs)
    cols=['md5','title','oj','walkure_hard','players','M_primary','N_primary',*[t+'_'+a for t in ver for a in AXES]]
    def cases(indices):
        return [[d.keys[i],d.c.titles[i],d.stats[i]['oj'],d.stats[i]['walkure_hard'],int(d.players[i]),
                  *[NAMES[z[i,PRIMARY].argmax()] for z in ver.values()],*m[i],*v[i]] for i in indices]
    write(OUT/'screens.tsv',cols,cases([d.index[r['md5']] for r in read(HERE/'screens.tsv')]))
    write(OUT/'scroll.tsv',cols,cases([i for i in np.argsort(-v[:,7]) if max(m[i,7],v[i,7])>=500]))
    write(OUT/'edges.tsv',cols,cases(np.flatnonzero((d.hard<6)|(d.hard>=24))))
    write(OUT/'winners.tsv',cols,cases(np.flatnonzero(changes)))
    (OUT/'summary.json').write_text(json.dumps(brief,indent=2,ensure_ascii=False)+'\n')
    print(brief['sha256'],brief['cache'],brief['winner_changes'])
    for t in ver:print(t,brief[t]['review']['winner'],brief[t]['review']['covered'],brief[t]['review']['exact_all'],brief[t]['solo_correct'],brief[t]['scroll_counts'])

if __name__=='__main__':
    a=np.load(sys.argv[1]);report(Study(),a['ids'],np.loadtxt(sys.argv[2]))
