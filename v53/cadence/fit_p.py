"""Refit the existing common physical unit on the development profiles.
All timing probes use true onset times. Names and table levels never enter the game.
"""
from prepare_p import HERE, Study, np, sys
from price_k import learn,kernel
from calibrate_n import write_model
from scipy.linalg import cho_factor,cho_solve
from scipy.optimize import minimize

def build(d,data,mix=.05,prices=(105.,85.),ridge=.35):
    ids=data['ids'];v=data['v'];dev=data['dev']
    assert dev.sum()>400
    target=data['target'][dev]
    base=v[:,:,:6].copy()
    base[:,:,3:5]=(1.-mix)*base[:,:,3:5]+mix*v[:,:,127:]*prices
    profile=v[:,:,6:126]
    mu,sd,a,_=learn(profile[dev,0],base[dev,0],target)
    mat=kernel(a,a)
    response=np.log(target/base[dev,0].max(1))
    chol=cho_factor(mat@mat+ridge*mat+1.e-9*np.eye(len(a)))
    init=cho_solve(chol,mat@response)
    # No labels for the speed penalty. Restrict it to development families.
    use=((d.c.split=='development')&d.other)[ids]
    px=profile[use][:,[0,3,4]].reshape(-1,120)
    sim=kernel((np.log1p(px)-mu)/sd,a)
    z=np.clip((sim.max(1)-.30)/.30,0.,1.)
    sim=(sim*(z*z*(3.-2.*z))[:,None]).reshape(-1,3,len(a))
    delta=np.vstack([sim[:,0]-sim[:,1],sim[:,2]-sim[:,0]])/.02
    y=np.log(np.maximum(.01,base[use,:,:5].max(2)))
    change=np.r_[y[:,0]-y[:,3],y[:,4]-y[:,0]]/.02
    # Also constrain both returns at nonzero values. Binary presence, labels,
    # ranks and level never enter the speed cost. A short nonzero term should
    # not dominate the fit when a finger first becomes visible.
    kw=[delta];gaps=[change]
    for j in [3,4]:
        x=base[use][:,[3,0,4],j]
        mask=(x.min(1)>5.)
        step=np.diff(np.log(np.maximum(.01,x)),axis=1)/.02
        selection=np.tile(mask,2)&(step.T.reshape(-1)<.4)
        kw.append(delta[selection]);gaps.append(step.T.reshape(-1)[selection])
    delta=np.vstack(kw)
    change=np.hstack(gaps)
    A=cho_solve(chol,delta.T)
    b=change-.06+delta@init
    def cost(x):
        h=delta@(A@x)+x/.15
        return x@(.5*h+b),h+b
    opt=minimize(cost,np.zeros_like(b),jac=True,method='L-BFGS-B',
                 bounds=[(0,None)]*len(b),options=dict(ftol=1.e-14))
    if not opt.success:raise ValueError(opt.message)
    return (mu,sd,a,init+A@opt.x),base

def predict(model,profile):
    mu,sd,a,coef=model
    sim=kernel((np.log1p(profile)-mu)/sd,a)
    z=np.clip((sim.max(1)-.30)/.30,0.,1.)
    return np.exp((sim@coef)*z*z*(3.-2.*z))

if __name__=='__main__':
    data=dict(np.load(sys.argv[1]))
    from units import measured
    ids,signals,_=measured(sys.argv[2])
    d=Study()
    assert ids==[d.keys[i] for i in data['ids']]
    # Only the original deck clock affects fitting. The speed loss
    # uses the five keyboard axes on the two other clocks.
    data['v'][:,0,5]+=4.*signals[:,51]
    model,_=build(Study(),data)
    body=write_model(model).replace('calibrate_n.py','cadence/fit_p.py')
    (HERE/'unit_p.hpp').write_text(body)
    print('calibrated',len(model[-1]))
