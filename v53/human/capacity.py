"""Learn monotone action loads on the observed-player ability scale."""
import numpy as np
from scipy.optimize import minimize
from demand import GROUPS


def basis(raw,scales):
    z=np.log1p(raw/scales)
    return np.column_stack((z,np.maximum(0.,z-np.log(2.))))


def loads(x,group,w,temperature=.8):
    axis=np.column_stack([x[:,group==g]@w[group==g] for g in GROUPS])
    # Smooth bottleneck. A single active action retains its load; two hard
    # sections don't add as if every peak happened on the same note. Concurrent
    # action evidence (grip contacts / keys around a scratch) was measured first.
    maximum=axis.max(1,keepdims=True)
    exp=np.exp((axis-maximum)/temperature)
    denom=np.maximum(exp.sum(1,keepdims=True)-(len(GROUPS)-1)*np.exp(-maximum/temperature),1e-12)
    burden=maximum[:,0]+temperature*np.log(denom[:,0])
    return burden,axis,exp/denom


def fit(raw,groups,target,mask,counts):
    left,right=(r[mask] for r in raw)
    p75=np.percentile(np.vstack((left,right)),75,axis=0)
    scales=np.maximum(.25,p75)
    left,right=basis(left,scales),basis(right,scales)
    group=np.tile(groups,2)
    weight=np.sqrt(np.minimum(400.,counts[mask]));weight/=weight.sum()
    target=target[mask]
    indices=np.array([GROUPS.index(g) for g in group])
    def objective(params):
        bias,w=params[0],params[1:]
        residuals=[];gradients=[];losses=[]
        for x in (left,right):
            total,_,derivative=loads(x,group,w)
            error=bias+total-target
            # Pseudo-Huber suppresses domination by sparse extreme estimates.
            magnitude=np.sqrt(1.+error*error)
            residuals.append(error/magnitude)
            losses.append(magnitude-1.)
            gradients.append(x*derivative[:,indices])
        # Smooth worst-case loss across two device hypotheses. No device labels
        # and no assumed fraction of keyboard players is required.
        delta=losses[0]-losses[1];root=np.sqrt(delta*delta+.025**2)
        share=.5*(1.+delta/root)
        loss=weight@(.5*(losses[0]+losses[1]+root-.025))
        l=weight*share*residuals[0];r=weight*(1-share)*residuals[1]
        penalty=.004
        derivative=np.r_[l.sum()+r.sum(),l@gradients[0]+r@gradients[1]+penalty*w]
        return loss+.5*penalty*(w@w),derivative
    start=np.r_[np.percentile(target,10),np.full(left.shape[1],.04)]
    result=minimize(objective,start,jac=True,method="L-BFGS-B",
                    bounds=[(None,None)]+[(0.,None)]*left.shape[1],
                    options={"maxiter":1000,"ftol":1e-10,"gtol":1e-6})
    if not result.success:raise RuntimeError(result.message)
    return dict(scales=scales.tolist(),bias=float(result.x[0]),weights=result.x[1:].tolist(),
                iterations=int(result.nit),objective=float(result.fun))


def predict(raw,groups,model):
    group=np.tile(groups,2); out=[]
    for r in raw:
        burden,axis,_=loads(basis(r,np.array(model["scales"])),group,np.array(model["weights"]))
        out.append((burden+model["bias"],axis))
    return out
