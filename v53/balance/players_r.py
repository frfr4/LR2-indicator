"""Estimate player strength strictly from development songs, publish chart aggregates."""
import json
from fit_r import Q,HERE,OUT,inputs,Path,np,csv,gzip,latent
from paired import load
from player_check import official_entries
from scipy.special import expit
def main():
    c,md,pop,Y,train,fold,m,L,rich,timed=inputs()
    official=official_entries(Path('entries.json'))
    keys,u,i,v=load('observations.zip')
    index={k:j for j,k in enumerate(md)}
    pos=np.array([index.get(k,-1) for k in keys])[i]
    def scores(name):
        with gzip.open(name,'rt') as f:t=[s.split() for s in f]
        assert [s[0] for s in t]==list(md)
        return np.array([[s[13],s[12]] for s in t],float)
    p=scores(Q/'results/charts-v53q.tsv.gz')
    q=scores(OUT/'charts-v53r.tsv.gz')
    rows=[];report={}
    for j,name in enumerate(['easy','hard']):
        good=(pos>=0)&np.isfinite(Y[pos,j])
        ui,ii,y=u[good],pos[good],v[good]>=(2+2*j)
        slope=np.array([official[k]['chartDiscrimination'] if k in official else 0. for k in md])
        b=np.array([official[k]['clearDifficulty'][name] if np.isfinite(Y[a,j]) else 0. for a,k in enumerate(md)])
        tr=train[ii]
        users,items,passed=ui[tr],ii[tr],y[tr]
        strength=np.zeros(73920)
        count=np.bincount(users,minlength=len(strength))
        for _ in range(8):
            grad=-.7*strength;info=np.full_like(grad,.7)
            for start in range(0,len(users),250000):
                s=slice(start,start+250000)
                U=users[s];a=slope[items[s]]
                pred=expit(a*(strength[U]-b[items[s]]))
                grad+=np.bincount(U,weights=a*(passed[s]-pred),minlength=len(grad))
                info+=np.bincount(U,weights=a*a*pred*(1.-pred),minlength=len(grad))
            # Limit the Newton step only, not the ability or the chart score.
            strength+=np.clip(grad/info,-1.,1.)
        test=~tr&(count[ui]>=8)
        U=ui[test];I=ii[test];label=y[test]
        agg=lambda w:np.bincount(I,weights=w,minlength=len(md))
        n=agg(None)
        vals=[expit(slope[I]*(strength[U]-d[I])) for d in (latent(p[:,j],m),latent(q[:,j],m),b)]
        errors=[agg((a-label)**2) for a in vals]
        sums=[agg(label),*[agg(a) for a in vals]]
        for h in np.flatnonzero(n>0):
            rows.append([md[h],name,n[h],*[round(a[h]/n[h],7) for a in sums+errors]])
        report[name]=dict(players=len(np.unique(U)),records=len(U),charts=int(sum(n>0)),
            brier=dict(zip(['Q','R','official'],[round(a.sum()/len(U),7) for a in errors])),
            chart_mean_brier=dict(zip(['Q','R','official'],[round(np.mean(a[n>0]/n[n>0]),7) for a in errors])))
    with (OUT/'players.tsv').open('w') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(['md5','lamp','shared_records','observed','Q','R','official','Q_brier','R_brier','official_brier'])
        w.writerows(rows)
    print(report)
    (OUT/'players.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
