"""Inner family predictions. Every residual is measured without either held-out fold."""
from joint import *
from players_fit import joined,ability,borrowed,official_entries
from itertools import combinations

def fold_fit(item):
    rep,omit=item
    g=folds(D,rep);d=D
    tr=d['dev']&~np.isin(g,omit);va=d['dev']&~tr
    assert not set(d['family'][tr])&set(d['family'][va])
    raw=[];old=[];stats=[]
    for j,name in enumerate(['easy','hard']):
        anchors=tr&np.isfinite(d['Y'][:,j])
        if len(omit)==1:
            with np.load(auxpath(rep,omit[0])) as file:a=file[name]
        else:
            b=np.array([REF[k]['clearDifficulty'][name] if anchors[i] else 0. for i,k in enumerate(d['md'])])
            passed=V>=(2+2*j)
            strength,n=ability(U,I,passed,DISCR,b,anchors)
            who=tr&~np.isfinite(d['Y'][:,j])
            pred,count,ok,slope,info=borrowed(d,U,I,passed,who,strength,n)
            a=np.c_[pred,count,info,slope]
        s=Trial(**C['params'])
        mod=fit(d,j,s,X[j],tr,a)
        raw.append(infer(X[j][0][va],d['F'][j,va],mod,s))
        prior_spec=Spec('none');z,w=design(d,j,prior_spec)
        model=old_fit(z,w,d['F'][j],j,prior_spec,d['pop'],d['Y'][:,j],tr,d['m'],
                      np.full_like(a,np.nan),d['Y'][:,1] if j==0 else None)
        old.append(old_infer(z[va],d['F'][j,va],model,prior_spec))
        stats.extend([int(anchors.sum()),int(np.isfinite(a[:,0]).sum())])
    y=combine(raw,d['m'],predict(old,d['m'],.65,.5,.5),C['weights'])
    return (omit,va,y,stats)
def main():
    global D,C,X,U,I,V,REF,DISCR
    redirect(ROOT);C=json.loads((ROOT/'frozen.json').read_text())
    D=load();X=inputs(D,init(D),C)
    REF=official_entries(Path('entries.json'))
    DISCR=np.array([REF[k]['chartDiscrimination'] if k in REF else 0. for k in D['md']])
    U,I,V=joined(D);log=[]
    for rep in range(4):
        g=folds(D,rep)
        oof=np.full_like(D['Y'],np.nan);inner=np.full((5,*oof.shape),np.nan)
        tasks=[(rep,k) for m in (1,2) for k in combinations(range(5),m)]
        with pool() as p:
            for omit,va,values,stats in p.map(fold_fit,tasks):
                log.append([rep,*omit,*(['-'] if len(omit)==1 else []),*stats,int(va.sum())])
                if len(omit)==1:oof[va]=values
                else:
                    for f in omit:inner[f,va&(g!=f)]=values[g[va]!=f]
                print(rep,omit,stats,flush=True)
        assert np.array_equal(np.isfinite(oof).all(1),D['dev'])
        for f in range(5):assert np.array_equal(np.isfinite(inner[f]).all(1),D['dev']&(g!=f))
        buf=io.BytesIO();np.savez(buf,oof=oof,inner=inner,fold=g,source=data_hash([ROOT/'frozen.json']))
        atomic(f'u_inner_{rep}.npz',buf.getvalue())
        save('nested.tsv',['split','fold','second','easy','aux_easy','hard','aux_hard','predicted'],log)
if __name__=='__main__':main()
