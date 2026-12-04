"""Successive cross-fitted prices for six-layout work on all eight existing axes."""
from common import *
from radar_s import trainset,panels,PRIMARY,roles
from scipy.optimize import nnls

def evidence(d,view,power):
    x=d['radar']
    h=d['hand'][:,:,:,view].mean((1,2))
    # Rate, return, separation, anchor, turn, chord, skew, wheel, effort, endurance.
    # Both return axes use the same sum. All addends are nondecreasing on
    # uniform speed-up where the return and chord axes are concerned.
    work=np.stack([h[:,0],h[:,2]+h[:,3]+h[:,4],h[:,2]+h[:,6],h[:,1]+h[:,5],
                   h[:,1]+h[:,5],h[:,9],h[:,7],np.zeros(len(x))],axis=1)
    return np.stack([x,x*np.log1p(x/500.),np.sqrt(x)*work**power],axis=2)
def fit(A,train,target,reg,penalty,delta):
    # Same nonnegative price for JACK/CHORD preserves their order.
    price=np.zeros((8,3));price[:,0]=1.
    lead=A[:,:,0].argmax(1)
    for j in [0,1,2,3,5,6,7]:
        pick=train&((lead==j)|((lead==4)&(j==3)))
        if not pick.any():continue
        x=A[pick,lead[pick]];y=target[pick]
        units=np.sqrt((x*x).mean(0));units[units==0.]=1.
        center=price[j]*units
        x=x/units
        w=np.ones(len(y))
        prior=np.diag(np.sqrt([reg,reg*penalty,reg*penalty]))
        for _ in range(6):
            coef=nnls(np.vstack((x*w[:,None],prior)),np.r_[y*w,prior@center])[0]
            w=1./np.sqrt(np.hypot(1.,(x@coef-y)/delta))
        price[j]=coef/units
    price[4]=price[3]
    assert (price[:,0]>0.).all() and (price>=0).all()
    return price
def summarize(z,target,sel):
    v=abs(z[sel].max(1)-target[sel])
    return [int(sel.sum()),round(float(v.mean()),5),round(float(np.median(v)),5),
            round(float(np.quantile(v,.9)),5),int(sum(v>100))]
def main():
    d=load();study,ids,solo,dev,y=trainset(d)
    hard=study.hard[ids];known=np.isfinite(hard);reserved=known&~dev
    x=d['radar'];assert dev.sum()==808 and reserved.sum()==428
    cuts=[dev,dev&(hard<6),dev&(hard>=24)]
    def assess(z):
        details=sum([summarize(z,y,k) for k in cuts],[])
        return details[1]+.28*details[2]+.16*details[3],details
    rng=np.random.default_rng(53020)
    score,base=assess(x)
    hist=[[0,0,score,1,1.,0.,0.,0.,*base]];champ=None
    for n in range(1,13):
        for k in range(8):
            if champ is None or k>=5:
                view=int(rng.choice([0,1,2,3]));power=float(rng.choice([.5,.75,1.]))
                reg=10**rng.uniform(.6,3.5);penalty=10**rng.uniform(-.45,1.);delta=rng.uniform(10.,90.)
            else:
                view,power,reg,penalty,delta=champ[3:8]
                reg*=np.exp(rng.normal(0,.6));penalty*=np.exp(rng.normal(0,.45));delta*=np.exp(rng.normal(0,.3))
                if k==3:view=int(rng.choice([0,1,2,3]))
                if k==4:power=float(rng.choice([.5,.75,1.]))
            A=evidence(d,view,power);z=x.copy()
            for f in range(5):
                tr=dev&(d['fold']!=f);va=dev&(d['fold']==f)
                assert not set(d['family'][tr])&set(d['family'][va])
                beta=fit(A,tr,y,reg,penalty,delta)
                z[va]=(A[va]*beta).sum(2)
            loss,details=assess(z)
            hist.append([n,k,loss,view,power,reg,penalty,delta,*details])
        champ=min(hist[1:],key=lambda row:row[2])
        print('axes',n,champ[:5],flush=True)
    header=['n','mae','median','p90','gt100']
    save('axis_rounds.tsv',['round','index','loss','moment','power','regularization','penalty','delta',
         *[g+'_'+m for g in ['all','low','upper'] for m in header]],hist)
    view,power,reg,penalty,delta=champ[3:8]
    A=evidence(d,view,power);beta=fit(A,dev,y,reg,penalty,delta)
    new=np.round((A*beta).sum(2),2)
    panel=panels(study)[0][ids]
    out=[]
    for name,z in [('S',x),('candidate',new)]:
        six=z[:,PRIMARY];top=six.argmax(1)
        data=np.zeros((len(study.keys),6));data[ids]=six
        user=roles(study,data)['winner']
        table=int(study.tags[ids][solo[ids],top[solo[ids]]].sum())
        returns=int(np.isin(top[panel],[3,4]).sum())
        out.append([name,*summarize(z,y,reserved),user,table,returns,int(sum(top!=x[:,PRIMARY].argmax(1)))])
    save('axis_check.tsv',['model',*header,'review','specialist','returns','changed_lead'],out)
    print(out)
    # Require lower development MAE and median, lower held-out MAE and median,
    # and no losses on any of the three independent pattern panels.
    accept=(champ[9]<base[1] and champ[10]<base[2] and out[1][2]<out[0][2] and out[1][3]<out[0][3]
        and all(a>=b for a,b in zip(out[1][6:9],out[0][6:9])))
    dump(OUT/'axis_decision.json',dict(accepted=bool(accept),round=champ[0],index=champ[1],beta=beta.tolist()))
if __name__=='__main__':main()
