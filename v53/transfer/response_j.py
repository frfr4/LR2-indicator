"""Vectorized equivalent of points_j.hpp and same-channel counterfactuals."""
import numpy as np
import audit_j  # set up the frozen parent modules
from calibrate import act


def combine(a,b,p):
    return (a**p+b**p)**(1./p)


def points(x,prior,beta,omit="",wrist=(6.5,650,.5,4,.1),scale=(.18,100,.57,535,10,.105)):
    n,_,_,j,c,s=x[:,:,228:232].transpose(1,2,0)
    y=prior.copy()
    if omit!="flow":
        y[:,0]*=1.+.16*act(n[0],49.5,14)*act(n[1],42,6)
    if omit!="return":
        y[:,3]=combine(y[:,3],426*act(np.sqrt(j[0]*j[1]),7.5,6)*act(prior[:,3],125,6),14)
    if omit!="anchor":
        anchor=725*act(c[0],32,4)*act(c[1],8,6)*act(prior[:,4],370,8)
        y[:,4]=combine(y[:,4],anchor,14)
    if omit!="pair":
        pair=765*act(c[2],35,12)*act(prior[:,4],550,14)
        y[:,4]=combine(y[:,4],pair,22)
    if omit!="wrist":
        mid,height,h,p,reach=wrist
        burden=s[0]**h*s[1]**(1.-h-reach)*(s[2]/5.)**reach
        y[:,5]=combine(y[:,5],height*act(burden,mid,p),12)
    if omit!="phase":
        y[:,5]=combine(y[:,5],440*act(s[3],3.35,7),10)
    if omit!="scale":
        w,m,offset,st,p,deck=scale
        movement=np.sqrt(x[:,:5,219]*x[:,:5,227])
        strain=np.sqrt(x[:,:5,214]*x[:,:5,222])
        effort=(movement/m)**.6*(strain/25.6)**.4
        y[:,:5]*=1.+w*(act(effort,1.,6)-offset)*(1.-act(y[:,:5],st,p))
        y[:,5]*=1.-deck*(1.-act(y[:,5],350,5))
    if omit!="tail":
        y=np.minimum(y,750.)+145.*np.log1p(np.maximum(y-750.,0.)/145.)
    if omit!="risk":
        y*=np.exp(beta*x[:,:,232])
    return np.round(y,2)
