"""Independent robust prices on eight axes. No rank or score constraints."""
from engine import *
from axes import summarize,panels,trainset,PRIMARY,roles

def basis(d,view,order,power):
    x=d['radar'];h=d['hand'][:,:,:,view].mean(2)
    # Evaluate either the typical order or variations in the most demanding grips.
    h=np.mean(h**order,axis=1)**(1./order)
    work=np.stack([h[:,0],h[:,2]+h[:,3]+h[:,4],h[:,2]+h[:,6],x[:,3]/500.,
                   x[:,4]/500.,h[:,9],h[:,7],x[:,7]/500.],axis=1)
    # The cross term is nondecreasing in each return axis. Never divide by the other score.
    other=work.copy()
    other[:,3:5]=work[:,4:2:-1]
    return np.stack([x,x*np.log1p(work),np.sqrt(x)*other**power],axis=2)
def fit(A,tr,y,reg,prior_strength,delta):
    lead=A[:,:,0].argmax(1)
    prices=np.zeros((8,3));prices[:,0]=1.
    for j in range(8):
        sel=tr&(lead==j)
        if not sel.any():continue
        D=A[sel,j];target=y[sel]
        units=np.sqrt((D**2).mean(0));units[units==0.]=1.
        a=D/units;w=np.ones(len(a))
        prior=units*prices[j]
        P=np.diag(np.sqrt(reg*np.array([1.,prior_strength,prior_strength])))
        for _ in range(6):
            v=nnls(np.vstack([a*w[:,None],P]),np.r_[target*w,P@prior])[0]
            w=np.hypot(1.,(a@v-target)/delta)**(-.5)
        prices[j]=v/units
    assert np.all(prices>=0.) and np.all(prices[:,0]>0.)
    return prices

def main():
    redirect(ROOT)
    d=load();study,ids,solo,dev,y=trainset(d)
    hard=study.hard[ids];out=np.isfinite(hard)&~dev
    x=d['radar'];lead=x.argmax(1)
    masks=[dev,dev&(hard<6),dev&(hard>=24),dev&(lead==3),dev&(lead==4)]
    def assess(z):
        v=sum([summarize(z,y,m) for m in masks],[])
        return v[1]+.28*v[2]+.16*v[3]+.1*(v[16]+v[21]),v
    score,stats=assess(x)
    rows=[[0,0,score,1,1,1.,0.,0.,0.,*stats]]
    rng=np.random.default_rng(53021)
    for n in range(1,17):
        for k in range(8):
            if n==1 or k>=5:
                view=int(rng.integers(4));order=int(rng.choice([1,2,4,8]))
                power=rng.uniform(.5,1.25);reg=10**rng.uniform(.6,3.5)
                penalty=10**rng.uniform(-.45,1.);delta=rng.uniform(10.,90.)
            else:
                view,order,power,reg,penalty,delta=best[3:9]
                reg*=np.exp(rng.normal(0,.5));penalty*=np.exp(rng.normal(0,.6))
                delta*=np.exp(rng.normal(0,.3))
                if k==2:order=int(rng.choice([1,2,4,8]))
                if k==3:view=int(rng.integers(4))
                if k==4:power=rng.uniform(.5,1.25)
            A=basis(d,view,order,power);z=x.copy()
            for f in range(5):
                tr=dev&(d['fold']!=f);va=dev&(d['fold']==f)
                assert not set(d['family'][tr])&set(d['family'][va])
                z[va]=(A[va]*fit(A,tr,y,reg,penalty,delta)).sum(2)
            s,v=assess(z)
            rows.append([n,k,s,view,order,power,reg,penalty,delta,*v])
        best=min(rows[1:],key=lambda r:r[2])
        print(n,best[:6],flush=True)
    header=['n','mae','median','p90','gt100']
    save('axis_rounds.tsv',['round','index','loss','moment','placement_power','power','reg','penalty','delta',
        *[g+'_'+v for g in ['all','low','upper','jack','chord'] for v in header]],rows)
    A=basis(d,*best[3:6]);beta=fit(A,dev,y,*best[6:9])
    new=np.round((A*beta).sum(2),2)
    panel=panels(study)[0][ids];test=[];parts=[]
    for name,z in [('S',x),('candidate',new)]:
        six=z[:,PRIMARY];top=six.argmax(1)
        data=np.zeros((len(study.keys),6));data[ids]=six
        user=roles(study,data)['winner']
        table=int(study.tags[ids][solo[ids],top[solo[ids]]].sum())
        returns=int(np.isin(top[panel],[3,4]).sum())
        test.append([name,*summarize(z,y,out),user,table,returns,int(sum(top!=x[:,PRIMARY].argmax(1)))])
        for group,mask in [('low',hard<6),('upper',hard>=24),*[(v,lead==i) for i,v in enumerate(
                   ['NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOFLAN'])]]:
            if (out&mask).any():parts.append([name,group,*summarize(z,y,out&mask)])
    save('axis_check.tsv',['model',*header,'review','specialist','returns','changed_lead'],test)
    save('axis_parts.tsv',['model','group',*header],parts)
    accept=(best[10]<stats[1] and best[11]<stats[2] and test[1][2]<test[0][2] and test[1][3]<test[0][3]
            and all(a>=b for a,b in zip(test[1][6:9],test[0][6:9])))
    dump(ROOT/'axis_decision.json',dict(qualified=bool(accept),round=best[0],index=best[1],beta=beta.tolist()))
    print(test,accept)
if __name__=='__main__':main()
