"""Compare best lamps within the same players on mechanically similar charts with different mistake costs."""
import argparse
import json
from pathlib import Path

import numpy as np
from audit import Data
from input_tables import write_rows
from observed import observations
from player_check import flags

def hard_poor(n,t):
    # Same integer branches as native gauge_reference.hpp; recovery is truncated by the game.
    base=np.select([n<20,n<30,n<45,n<60,n<125,n<250,n<500,n<1000],
        [10,10-(n-20)/5,7-(n-30)/15,6-(n-45)/15,5-(n-60)/65,4-(n-125)/125,3-(n-250)/250,2-(n-500)/500],default=1.)
    return np.maximum(base*10,100/np.maximum(1,np.trunc((np.trunc(t)-80)/16)))

def compare(d,archive,out):
    c=d.c;u,j,lamps=observations(archive,c)
    # observations already checks the archive digest. Sort each chart by anonymous player.
    order=np.lexsort((u,j));u,j,lamps=u[order],j[order],lamps[order]
    edges=np.searchsorted(j,np.arange(len(c.keys)+1))
    counts=np.diff(edges);n=d.g("heads");t=d.g("total");fallback=d.g("default_total")
    np.testing.assert_allclose(hard_poor(n,t),d.g("hard_poor_loss"),atol=1.e-8)
    rates=c.motion[:,21:93].reshape(-1,12,6)[:,:,1]
    cols=["lamp","population","cost_factor","costly","comparison","shared_players","costly_only_clear","comparison_only_clear",
          "both_clear","neither_clear","costly_actual_over_default_cost","comparison_actual_over_default_cost",
          "costly_nominal_capacity","comparison_nominal_capacity","costly_total","comparison_total","costly_heads","comparison_heads",
          "costly_walkure","comparison_walkure"]
    rows=[];summary={}
    window=d.g("great_ms")
    for g,threshold in (("hard",4),("easy",2)):
        stars=d.s("walkure_"+g)
        allowed=np.ones(len(n),bool)
        if g=="easy":
            rule=flags();allowed=np.array([not(rule.get(k,0)&8) for k in c.keys])
        ratio=hard_poor(n,t)/hard_poor(n,fallback) if g=="hard" else fallback/np.maximum(t,1)
        # Match motor difficulty under a shared default rule, not the observed clear rate.
        nominal=d.g(g+"_capacity")-d.g(g+"_vs_default")
        descriptors=np.stack([np.log(np.maximum(nominal,.1)),np.log(np.maximum(n,1)),
              np.log1p(rates[:,0]),np.log1p(rates[:,2]),np.log1p(rates[:,3]),np.log1p(rates[:,6])],axis=1)
        tolerance=np.log([1.12,1.30,1.18,1.6,1.6,1.6])
        for label,limit in (("1000_players_each",1000),("100_players_each",100)):
            for factor in (1.5,2.):
                ok=allowed&~d.caution&(counts>=limit)
                treated=np.flatnonzero(ok&(ratio>=factor)); untreated=ok&(ratio>=.95)&(ratio<=1.05)
                # Do not reuse controls or variants of the case song. Hardest-to-match cases first.
                candidates={}
                for i in treated:
                    dist=abs(descriptors-descriptors[i])/tolerance
                    possible=np.flatnonzero(untreated&(c.family!=c.family[i])&(window==window[i])&(dist.max(1)<=1.))
                    candidates[i]=possible[np.argsort((dist[possible]**2).sum(1),kind="stable")]
                used=set();pairs=[];observed_star=[];common_diffs=[]
                for i in sorted(treated,key=lambda i:(len(candidates[i]),c.keys[i])):
                    a=slice(edges[i],edges[i+1])
                    for k in candidates[i]:
                        if k in used:continue
                        b=slice(edges[k],edges[k+1])
                        _,ia,ib=np.intersect1d(u[a],u[b],assume_unique=True,return_indices=True)
                        if len(ia)<30:continue
                        ca=lamps[a][ia]>=threshold;cb=lamps[b][ib]>=threshold
                        l=int((ca&~cb).sum());r=int((~ca&cb).sum())
                        cc=int((ca&cb).sum());ff=int((~ca&~cb).sum())
                        st=stars[[i,k]]
                        rows.append([g,label,factor,c.keys[i],c.keys[k],len(ia),l,r,cc,ff,
                            *np.round([ratio[i],ratio[k],nominal[i],nominal[k],t[i],t[k],n[i],n[k]],4),
                            *[float(v) if np.isfinite(v) else "" for v in st]])
                        used.add(k);pairs.append((len(ia),l,r));common_diffs.append((r-l)/len(ia))
                        if np.isfinite(st).all():observed_star.append(st[0]-st[1])
                        break
                desc=dict(eligible_costly=len(treated),matched_pairs=len(pairs),both_have_stars=len(observed_star))
                if pairs:
                    total,l,r=np.sum(pairs,axis=0)
                    desc.update(shared_player_pairs=int(total),costly_only_clear=int(l),comparison_only_clear=int(r),
                        near_default_minus_costly_clear_fraction=round(float((r-l)/total),6),
                        pair_equal_difference=round(float(np.mean(common_diffs)),6),
                        pairs_with_lower_clear_on_costly=sum(x>0 for x in common_diffs),
                        median_official_costly_minus_comparison=round(float(np.median(observed_star)),3) if observed_star else None)
                summary[f"{g}/{label}/{factor}"]=desc
    write_rows(out/"matched-players.tsv.gz",cols,rows)
    (out/"matched-players.json").write_text(json.dumps(summary,indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();compare(Data(),a.archive,a.out)
