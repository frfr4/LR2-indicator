"""Learn one physical unit, shared by all six movements, without a winning label."""
from pathlib import Path
import sys
import numpy as np
from scipy.linalg import solve
from scipy.spatial.distance import cdist
from audit_k import HERE, Study, NAMES, PRIMARY, OUT, write
from timeline_k import cohorts, measure, gathered
from calibrate import act
from response_j import combine

GAMMA=.70
RIDGE=.50
LIMIT=.18
LOW,HIGH=520.,780.


def development(d):
    gaps,extra=cohorts(d)
    separate=d.timed | gaps | (d.c.split=="reserved")
    dev=extra & d.other & (d.c.split=="development") & ~np.isin(d.c.family,d.c.family[separate])
    assert dev.sum()==468 and len(set(d.c.family[dev]))==394
    assert set(d.c.family[dev]).isdisjoint(d.c.family[separate])
    return dev


def profile(x):
    assert x.shape[1:]==(6,261)
    return x[:,:,241:].reshape(-1,120)


def moves(x,j,omit=""):
    p=j.copy()
    flow,tech,stream,jack,_,deck=x[:,:,233:238].transpose(1,2,0)
    if omit!="release":
        p[:,1]=combine(p[:,1],335*act(tech[0],8,4),12)
    if omit!="single":
        solo=np.hypot(jack[2],1.65*jack[1])
        burst=346*act(jack[0],12,7)*act(jack[2],4.7,8)*act(p[:,3],100,8)
        p[:,3]=combine(p[:,3],burst,14)*(.8+.2*act(solo,4.65,9))
    if omit!="cycle":
        rapid=775*act(jack[3],21,10)*act(p[:,3],450,10)
        p[:,3]=combine(p[:,3],rapid,16)*(1.+.032*act(jack[4],9,6))
    if omit!="alternating":
        # Rounded fit to the projected single hand in bridge_k.py.
        effort=np.sqrt(x[:,3,239]*x[:,3,240])
        evidence=12.7*effort/np.hypot(1.,effort/42.4)
        p[:,3]=combine(p[:,3],evidence*np.exp(.1264517932201242*x[:,3,232]),12)
    if omit!="stream":
        changing=np.hypot(stream[1],.38*stream[2])
        p[:,2]*=1.-.18*act(p[:,2],130,6)*(1.-act(changing,15,9))
    if omit!="exchange":
        p[:,0]=combine(p[:,0],605*act(flow[2],12,8)*act(p[:,0],350,8),12)
    if omit!="wrist":
        p[:,5]=combine(p[:,5],720*act(deck[4],6,8),12)
    return p


def kernel(x,a):
    return np.exp(-GAMMA*cdist(x,a,"sqeuclidean")/a.shape[1])


def learn(x,p,target):
    # Quantize the anchors before fitting. C++ uses the same 1/20 std units.
    u=np.log1p(x)
    mu=u.mean(0)
    sd=np.maximum(.04,u.std(0))
    a=np.clip(np.rint(20*(u-mu)/sd),-127,127)/20.
    residual=np.log(target/p.max(1))
    coef=solve(kernel(a,a)+RIDGE*np.eye(len(a)),residual,assume_a="pos")
    return mu,sd,a,coef


def unit(x,model):
    mu,sd,a,coef=model
    log_price=kernel((np.log1p(x)-mu)/sd,a)@coef
    return np.exp(LIMIT*np.tanh(log_price/LIMIT))


def points(p,price):
    u=np.clip((p-LOW)/(HIGH-LOW),0.,1.)
    weight=(1.-u)**2*(1.+2.*u)
    return np.round(p*price[:,None]**weight,2)


def export(model):
    mu,sd,a,coef=model
    def line(row):
        return ",".join(format(v,".17g") for v in row)
    text=["#pragma once","// Generated with price_k.py. Source profiles only, no IDs or song metadata.",
          "namespace chart_radar::v53::articulation::scale {",
          f"inline constexpr double gamma={GAMMA}, limit={LIMIT}, lower={LOW}, upper={HIGH};",
          "inline constexpr double center[]={"+line(mu)+"};",
          "inline constexpr double sigma[]={"+line(sd)+"};",
          "inline constexpr double coefficient[]={"+line(coef)+"};",
          "inline constexpr signed char reference[][120]={"]
    text.extend("    {"+",".join(map(str,row))+"}," for row in np.rint(20*a).astype(int))
    text.extend(["};","}",""])
    return "\n".join(text)


def train(d,measure_k,score_j):
    dev=development(d)
    clocks={md:pair for md,pair in gathered(d) if dev[d.index[md]]}
    ids,x=measure(d,measure_k,clocks)
    check,j=measure(d,score_j,clocks)
    np.testing.assert_array_equal(ids,check)
    return learn(profile(x),moves(x,j[:,:,0],omit="alternating"),d.ruler[ids])


if __name__=="__main__":
    model=train(Study(),*sys.argv[1:])
    (HERE/"model_k.hpp").write_text(export(model))
    print("calibration",model[2].shape)
