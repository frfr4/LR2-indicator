"""Fit an unrestricted physical unit with a penalty for keyboard speed inversions."""
from profile_n import HERE, Study, learn, kernel, export, sys, np
from cohort_l import select,blind,panels
from scipy.linalg import cho_factor,cho_solve
from scipy.optimize import minimize
import re

def learn_model(d,sample,base,stress):
    # Same basis as K. Only the frozen 468+11 have difficulty targets.
    ids=sample['ids']
    np.testing.assert_array_equal(ids,stress['ids'])
    dev=sample['dev']
    assert dev.sum()==479
    y=sample['target'][dev]
    mu,sd,a,_=learn(sample['profile'][dev],base[dev],y)
    mat=kernel(a,a)
    log_ratio=np.log(y/base[dev].max(1))
    lhs=mat@mat+.5*mat+1.e-9*np.eye(len(a))
    chol=cho_factor(lhs)
    init=cho_solve(chol,mat@log_ratio)
    # Additional unlabelled development clocks only inform a sign/margin.
    solo=(d.tags.sum(1)==1)&~panels(d)[0]&blind(d)&select(d)
    mask=((d.c.split=='development')&d.other&~solo)[ids]
    sample=stress['v'][mask]
    clocks=sample[:,[0,3,4],12:132].reshape(-1,120)
    similarities=kernel((np.log1p(clocks)-mu)/sd,a).reshape(-1,3,len(a))
    D=np.vstack([(similarities[:,0]-similarities[:,1])/.02,
                 (similarities[:,2]-similarities[:,0])/.02])
    # The preliminary scores in the replay include K's common physical unit.
    v=sample[:,:,6:11]/sample[:,:,132,None]
    z=np.log(np.maximum(.01,v.max(2)))
    delta=np.r_[z[:,0]-z[:,3],z[:,4]-z[:,0]]/.02
    # A 2% speed increase should normally raise peak work by at least 0.3%.
    # This is a training loss. There is no runtime adjustment based on speed.
    A=cho_solve(chol,D.T)
    b=delta-.15+D@init
    def cost(u):
        h=D@(A@u)+u/.20
        return u@(.5*h+b),h+b
    opt=minimize(cost,np.zeros_like(b),jac=True,method='L-BFGS-B',
                 bounds=[(0,None)]*len(b),options=dict(ftol=1.e-14))
    if not opt.success:raise ValueError(opt.message)
    print('speed training',int(mask.sum()),'charts')
    return mu,sd,a,init+A@opt.x

def write_model(model):
    body=export(model).replace('price_k.py','calibrate_n.py').replace('articulation::scale','open_n::scale')
    return re.sub(r'gamma=0.7, limit=.*?;', 'gamma=0.7;',body)

if __name__=='__main__':
    data=np.load(sys.argv[1])
    base=np.loadtxt(sys.argv[2])
    assert base.shape==(2835,6)
    model=learn_model(Study(),data,base,np.load(sys.argv[3]))
    generated=write_model(model)
    path=HERE/'unit_n.hpp'
    if '--write' in sys.argv:path.write_text(generated)
    else:
        def coefs(s):return np.fromstring(s.split('coefficient[]={')[1].split('}')[0],sep=',')
        np.testing.assert_allclose(coefs(generated),coefs(path.read_text()),atol=1.e-7,rtol=1.e-6)
        assert generated.split('coefficient[]')[1].split('signed char')[1]==path.read_text().split('signed char')[1]
    print('reproduced model for',int(data['dev'].sum()),'profiles')
