"""Examine the three native candidate costs for each movement and retain a fixed M cohort."""
from report_n import *
from probe import table
if __name__=='__main__':
    d=Study()
    ids=np.load(sys.argv[1])['ids']
    a=np.loadtxt(sys.argv[2]).reshape(len(ids),6,7)
    tab=table(OUT/'charts-v53n.tsv.gz')
    z=np.array([tab[d.keys[i]][1:9] for i in ids],float)
    np.testing.assert_array_equal(a[:,:,6],z[:,PRIMARY])
    m=auxiliary(d,ids)[:,:8]
    oj=np.array([int(d.stats[i]['oj'] or -1) for i in ids])
    y=reference(d.hard[ids])
    reports={r['md5'] for r in read(HERE/'screens.tsv')}
    axes=np.asarray(AXES)
    headers=['md5','title','walkure_hard','oj','players','peak8','N_minus_reference','action','path',
             'unit','raw_motor','pressure_or_wrist','gesture','intensity','repetition','N','M']
    cases=[]
    for k,i in enumerate(ids):
        if d.hard[i]>=25 or d.keys[i] in reports:
            for j,label in enumerate(NAMES):
                v=a[k,j]
                path=['gesture','intensity','repetition'][v[3:6].argmax()]
                cases.append([d.keys[i],d.c.titles[i],d.stats[i]['walkure_hard'],d.stats[i]['oj'],int(d.players[i]),
                        axes[z[k].argmax()],round(z[k].max()-y[k],3) if np.isfinite(y[k]) else '',label,path,
                        *v.round(5),m[k,PRIMARY[j]]])
    write(OUT/'paths.tsv',headers,cases)
    bands=[]
    for lo,hi in [(2,2),(3,3),(4,4),(5,5),(6,6),(2,3),(5,6)]:
        s=(oj>=lo)&(oj<=hi)&(m[:,PRIMARY].argmax(1)==2)
        bands.append([lo,hi,int(s.sum()),int((z[s][:,PRIMARY].argmax(1)==2).sum()),
                      *np.round([np.median(t[s,2]) for t in (m,z)],3)])
    write(OUT/'delay-fixed.tsv',['from','to','M_DELAY_first','still_first','M_median','N_median'],bands)
    for k in range(8):
        s=(d.hard[ids]>=25)&(z.argmax(1)==k)
        if not s.any():continue
        error=z[s].max(1)-y[s]
        print(AXES[k],s.sum(),'beyond 100',int(sum(abs(error)>100)), 'median bias',round(np.median(error),2))
