"""Estimate chart challenge from anonymous outcomes on a common observed-player ability scale."""
import hashlib
import io
import json
from zipfile import ZipFile

import numpy as np
from scipy.special import expit
from player_check import OBS, checked, flags

GRID=np.arange(-60,81)/10


def observations(path,c):
    with ZipFile(io.BytesIO(checked(path,OBS))) as archive:
        saved=np.load(io.BytesIO(archive.read("observations.npz")))
        info=json.loads(archive.read("counts.json"))
        keys=saved["md5"]; users=saved["u"]; items=saved["i"]; lamps=saved["lamp"]
    ix={k:i for i,k in enumerate(c.keys)}
    mapping=np.array([ix.get(k,-1) for k in keys])
    selected=mapping[items]>=0
    assert info["matched_rows"]==len(items) and info["players"]==users.max()+1
    return users[selected],mapping[items[selected]].astype(np.int32),lamps[selected]


def fit_ability(user,item,y,a,b,nusers):
    strength=np.zeros(nusers); counts=np.bincount(user,minlength=nusers)
    for _ in range(10):
        gradient=-.7*strength; info=np.full(nusers,.7)
        for start in range(0,len(user),250000):
            sl=slice(start,start+250000);u=user[sl];j=item[sl];disc=a[j]
            prob=expit(disc*(strength[u]-b[j]))
            gradient+=np.bincount(u,weights=disc*(y[sl]-prob),minlength=nusers)
            info+=np.bincount(u,weights=disc*disc*prob*(1-prob),minlength=nusers)
        strength+=np.clip(gradient/info,-1.,1.)
    return strength,counts


def outcomes(c,official,obs,gauge):
    user,item,lamp=obs; n=len(c.keys)
    seed=np.array([int(hashlib.sha256(("v53/ability/"+f).encode()).hexdigest()[:8],16)%3 for f in c.family])
    valid=np.array([k in official and official[k]["clearDifficultyStarRatings"][gauge] is not None for k in c.keys])
    a=np.array([official[k]["chartDiscrimination"] if k in official else 0. for k in c.keys])
    b=np.array([official[k]["clearDifficulty"][gauge] if k in official else 0. for k in c.keys])
    usable=np.ones(n,bool)
    if gauge=="easy":
        rules=flags()
        usable=np.array([not (rules.get(k,0)&8) for k in c.keys])
    anchor=valid & usable & (c.split=="development") & (seed==0)
    anchor_family=np.isin(c.family,c.family[anchor])
    used=anchor[item]; y=lamp >= (2 if gauge=="easy" else 4)
    strength,support=fit_ability(user[used],item[used],y[used],a,b,int(user.max())+1)
    candidate=(~anchor_family & usable)[item] & (support[user]>=8)
    ability=strength[user[candidate]]
    u=user[candidate]; j=item[candidate]; success=y[candidate]
    group=np.clip(np.rint(10*ability).astype(int)+60,0,len(GRID)-1)
    hist=[]
    for split, member in (("development",u%5!=0),("holdout",u%5==0)):
        select=member & (c.split[j]==split)
        cell=j[select]*len(GRID)+group[select]
        count=np.bincount(cell,minlength=n*len(GRID)).reshape(n,-1)
        passed=np.bincount(cell,weights=success[select],minlength=n*len(GRID)).reshape(n,-1)
        hist.append((count,passed,len(np.unique(u[select]))))
    info=dict(anchor_charts=int(anchor.sum()),anchor_families=len(set(c.family[anchor])),
              anchor_records=int(used.sum()),qualified_players=int((support>=8).sum()),
              ability_grid_step=.1,theta_clipped_records=int(((ability<-6)|(ability>8)).sum()))
    return hist,float(np.median(a[anchor])),info


def observed_threshold(count,passed,slope):
    # Offset at 50% success for best lamps, conditional on reference-chart ability.
    # A weak zero-centred prior keeps all-success / all-fail estimates finite.
    theta=np.zeros(len(count));success=passed.sum(1);total=count.sum(1)
    for _ in range(15):
        p=expit(slope*(GRID[None,:]-theta[:,None]))
        g=slope*((count*p).sum(1)-success)-theta/9
        h=slope*slope*(count*p*(1-p)).sum(1)+1/9
        theta+=np.clip(g/h,-1.,1.)
    reliable=(total>=30)&(success>=3)&(total-success>=3)
    return theta,reliable
