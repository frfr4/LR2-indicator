"""Correct the unit of provisional keyboard points using bare key pressure."""
from copy import copy
import numpy as np
from sklearn.metrics.pairwise import rbf_kernel
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

from inspect_motion import F  # make the preserved F training modules available
from train import apply, provisional, train
from calibration import context


def population(d):
    return d.high & ~d.timed & d.other & (d.c.split == "development")


def pressure(motion):
    # export53.cpp physically removes the platter first. In physicalInputs
    # the first 19 entries are skipped. Use only duration, heads, three
    # density measures and the 120 bare pressure quantiles.
    return np.column_stack([motion[:,136:141],motion[:,165:285]])


def kernel(a,b):
    n=a.shape[1]
    return (a@b.T/n + rbf_kernel(a,b,gamma=.12/n) + rbf_kernel(a,b,gamma=.45/n))


def learn(d, estimated):
    take=population(d)
    values=pressure(d.c.motion[take])
    scaler=StandardScaler().fit(values)
    points=np.clip(scaler.transform(values),-6.,6.)
    # Only the training target uses a maximum. At inference, the unit
    # depends solely on physical keyboard measurements.
    residual=np.log(d.ruler[take]/estimated[take,:5].max(1))
    gram=kernel(points,points)
    coef=np.linalg.solve(gram+.2*np.eye(len(gram)),residual)
    return scaler,points,coef


def units(motion, model):
    scaler,points,coef=model
    u=np.clip(scaler.transform(pressure(motion)),-6.,6.)
    return np.exp(kernel(u,points)@coef)


def apply_units(estimated, unit):
    out=estimated.copy()
    out[:,:5]=np.round(estimated[:,:5]*unit[:,None],2)
    return out


def model_for(d, features, ids):
    model=train(d,features,ids)
    estimates=apply(features,model,context(d,features))
    mapped=apply_units(estimates,units(d.c.motion,learn(d,estimates)))
    return estimates,mapped


def provisional_checks(d, x):
    # Refit both the old provisional conversion and the residual model.
    # No chart in a held-out family supplies a target to either step.
    features=provisional(d,x[:,:,:40])
    ids=np.flatnonzero(population(d))
    before=np.zeros((len(ids),6))
    after=np.zeros_like(before)
    for tr,te in GroupKFold(5).split(ids,groups=d.c.family[ids]):
        split=copy(d)
        split.high=d.high & ~np.isin(d.c.family,d.c.family[ids[te]])
        np.testing.assert_array_equal(np.flatnonzero(population(split)),ids[tr])
        a,b=model_for(split,features,d.reviewed)
        before[te],after[te]=a[ids[te]],b[ids[te]]
    return ids,before,after
