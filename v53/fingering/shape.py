"""Test rate-independent geometry separately from actual time-dependent effort."""
from radar_s import *
def geometry(md):
    names=np.loadtxt('s_geometry.tsv',usecols=0,dtype=str)
    k=np.loadtxt('s_geometry.tsv',usecols=range(1,145)).reshape(-1,12,12)
    assert np.array_equal(md,names) and np.isfinite(k).all()
    return k
def blocks(k,label):
    y=np.log1p(k);avg=y.mean(1)
    diff=y[:,:2].mean(1)-avg
    sd=y.std(1)
    device=y[:,1::2].mean(1)-y[:,::2].mean(1)
    if label=='delta':return diff
    if label=='spread':return np.c_[diff,sd,device]
    if label=='shape':return avg
    if label=='paired':return np.c_[avg,diff,sd]
    if label=='relative':return np.c_[avg[:,6:]-avg[:,:6],diff,sd]
    if label=='full':return np.c_[avg,diff,sd,device]
    raise KeyError(label)
def shape_fit(z,x,y,tr,reg):
    mu=z[tr].mean(0);sd=z[tr].std(0)
    A=(z[tr]-mu)/np.where(sd>0.,sd,1.)
    target=np.log(y[tr]/x[tr])
    weights=np.ones(len(A))
    for _ in range(8):
        coef=np.linalg.solve(A.T@(A*weights[:,None])+np.eye(A.shape[1])*reg,A.T@(weights*target))
        weights=1./np.hypot(1.,(A@coef-target)*x[tr]/42.)
    return mu,coef/np.where(sd>0.,sd,1.)
def grid():
    d=load();k=geometry(d['md']);x=d['radar']
    study,ids,solo,dev,y=trainset(d)
    g=d['fold'];known=dev&(x.argmax(1)<5)
    tests=[]
    for label in ['delta','spread','shape','paired','relative','full']:
        z=blocks(k,label)
        for ridge in [30,100,300,1000,3000,10000]:
            value=x.copy()
            for f in range(5):
                tr=known&(g!=f);te=dev&(g==f)
                mu,coef=shape_fit(z,x[:,:5].max(1),y,tr,ridge)
                value[te,:5]*=np.exp((z[te]-mu)@coef)[:,None]
            e=abs(value.max(1)-y)
            row=[label,ridge]
            for sel in [dev,dev&(study.hard[ids]<6),dev&(study.hard[ids]>=24)]:
                a=e[sel]
                row.extend([len(a),*np.round([a.mean(),np.median(a),np.quantile(a,.9)],4),sum(a>100)])
            tests.append(row)
    write('geometry.tsv',['view','ridge',*[g+'_'+m for g in ('all','low','upper') for m in ('n','mae','median','p90','gt100')]],tests)
if __name__=='__main__':grid()
