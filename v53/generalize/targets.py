"""Collect fold-external evidence for charts without published difficulties."""
from engine import *
from players_fit import joined,ability,borrowed,official_entries

def partition(repeat):
    g=folds(D,repeat)
    y=D['Y'];dev=D['dev']
    target=np.full_like(y,np.nan)
    rows=[]
    for f in range(5):
        tr=dev&(g!=f);va=dev&(g==f)
        assert not set(D['family'][tr])&set(D['family'][va])
        for j,name in enumerate(['easy','hard']):
            anchors=tr&np.isfinite(y[:,j])
            b=np.array([REF[k]['clearDifficulty'][name] if anchors[a] else 0. for a,k in enumerate(D['md'])])
            passed=V>=(2+2*j)
            strength,n=ability(U,I,passed,DISCR,b,anchors)
            who=va&~np.isfinite(y[:,j])
            pred,count,ok,slope,info=borrowed(D,U,I,passed,who,strength,n)
            keep=np.isfinite(pred)
            assert np.all(who[keep])
            target[keep,j]=pred[keep]
            rows.append([repeat,f,name,anchors.sum(),who.sum(),keep.sum(),count[keep].sum()])
        print('validation',repeat,f,flush=True)
    buf=io.BytesIO()
    np.savez(buf,target=target,fold=g)
    atomic(f'u_val_{repeat}.npz',buf.getvalue())
    return rows

if __name__=='__main__':
    redirect(ROOT)
    D=load();D['Y'][~D['dev']]=np.nan
    REF=official_entries(Path('entries.json'))
    DISCR=np.array([REF[k]['chartDiscrimination'] if k in REF else 0. for k in D['md']])
    U,I,V=joined(D)
    with pool() as p:rows=sum(p.map(partition,range(4)),[])
    save('proxy_folds.tsv',['split','fold','lamp','other_anchors','unknown','estimated','records'],rows)
