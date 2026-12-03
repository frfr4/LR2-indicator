"""Vectorized equivalent of points_j.hpp and same-channel counterfactuals."""
import numpy as np
from audit_j import Study
from calibrate import act


def combine(a,b,p):
    return (a**p+b**p)**(1./p)


def points(x,prior,beta,omit="",wrist=(6.5,650,.5,4,.1),scale=(.18,100,.57,535,10,.105)):
    n,_,_,j,c,s=x[:,:,228:232].transpose(1,2,0)
    y=prior.copy()
    if omit!="flow":
        y[:,0]*=1.+.11*act(n[0],42,8)*act(n[1],40,8)
    if omit!="return":
        y[:,3]=combine(y[:,3],423*act(np.sqrt(j[0]*j[1]),7.5,6),14)
    if omit!="anchor":
        y[:,4]=combine(y[:,4],715*act(np.sqrt(c[0]*c[1]),26,8),14)
    if omit!="wrist":
        mid,height,h,p,reach=wrist
        burden=s[0]**h*s[1]**(1.-h-reach)*(s[2]/5.)**reach
        y[:,5]=combine(y[:,5],height*act(burden,mid,p),12)
    if omit!="phase":
        y[:,5]=combine(y[:,5],440*act(s[3],3.35,7),10)
    if omit!="scale":
        w,m,offset,st,p,deck=scale
        movement=np.sqrt(x[:,:5,219]*x[:,:5,227])
        y[:,:5]*=1.+w*(act(movement,m,6)-offset)*(1.-act(y[:,:5],st,p))
        y[:,5]*=1.-deck*(1.-act(y[:,5],350,5))
    if omit!="tail":
        y=np.minimum(y,750.)+145.*np.log1p(np.maximum(y-750.,0.)/145.)
    if omit!="risk":
        y*=np.exp(beta*x[:,:,232])
    return np.round(y,2)
