"""Price only keyboard work. The same increasing function applies to every keyboard axis."""
from training import *
from axis_r import radar_inputs,reference,development_set
from baseline_o import panels,PRIMARY,NAMES,roles
from report_l import panel
def keydata(md):
    names=np.loadtxt('s_keys.tsv',usecols=0,dtype=str)
    k=np.loadtxt('s_keys.tsv',usecols=range(1,145)).reshape(-1,12,12)
    assert np.array_equal(md,names) and np.isfinite(k).all() and (k>=0.).all()
    return k
def basis(k,view):
    avg=k.mean(1)
    if view=='original':return k[:,:2].mean(1)
    if view=='mean':return avg
    if view=='multi':return np.c_[avg,k.min(1),k.max(1)]
    if view=='both':return np.c_[avg,k[:,:2].mean(1)]
    if view=='sides':return np.c_[k[:,::2].mean(1),k[:,1::2].mean(1)]
    raise KeyError(view)
def fit(work,x,y,use,regularity,power):
    # Retain a strictly positive linear price and learn nonnegative
    # supplementary prices for peak and accumulated work.
    a=work[use]**power;t=y[use];v=x[use]
    D=np.c_[v,np.sqrt(v[:,None])*a]
    units=np.sqrt(np.mean(D**2,axis=0));units[units==0.]=1.
    D=D/units;prior=np.zeros(len(units));prior[0]=units[0]
    weights=np.ones(len(v))
    for _ in range(8):
        sq=np.sqrt(weights)
        A=np.vstack((D*sq[:,None],np.eye(len(units))*np.sqrt(regularity)))
        b=np.r_[t*sq,prior*np.sqrt(regularity)]
        coeff=nnls(A,b)[0]
        residual=D@coeff-t
        weights=1./np.hypot(1.,residual/38.)
    coeff=coeff/units
    assert coeff[0]>0.
    return coeff
def apply(x,work,beta,power):
    y=x.copy()
    y[:,:5]=x[:,:5]*beta[0]+np.sqrt(x[:,:5])*(work**power@beta[1:])[:,None]
    return y
def trainset(d):
    study,_,ids,_,_,solo=radar_inputs()
    assert np.array_equal(d['md'],np.array(study.keys)[ids])
    dev=development_set(study)[ids]
    y=reference(study.hard[ids])
    assert dev.sum()==808
    return study,ids,solo,dev,y
def folds():
    d=load();k=keydata(d['md']);x=d['radar']
    study,ids,solo,dev,y=trainset(d)
    g=d['fold'];known=dev&(x.argmax(1)<5)
    tests=[]
    for view in ['R','original','mean','multi','both','sides']:
        for ridge in ([0] if view=='R' else [2.,12.,50.,150.]):
            for power in ([1.] if view=='R' else [.5,.75,1.]):
                z=x.copy()
                if view!='R':
                    work=basis(k,view)
                    for f in range(5):
                        use=known&(g!=f);te=dev&(g==f)
                        assert not set(d['family'][use])&set(d['family'][te])
                        coeff=fit(work,x[:,:5].max(1),y,use,ridge,power)
                        z[te]=apply(x[te],work[te],coeff,power)
                e=abs(z.max(1)-y)
                row=[view,ridge,power]
                for sel in [dev,dev&(study.hard[ids]<6),dev&(study.hard[ids]>=24)]:
                    a=e[sel]
                    row.extend([len(a),*np.round([a.mean(),np.median(a),np.quantile(a,.9)],4),sum(a>100)])
                tests.append(row)
    write('radar_folds.tsv',['view','ridge','power',*[g+'_'+m for g in ('all','low','upper') for m in ('n','mae','median','p90','gt100')]],tests)
    print(tests[0]);print(*sorted(tests,key=lambda r:r[4])[:7],sep='\n')
if __name__=='__main__':folds()
