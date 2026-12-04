"""Second round, all choices evaluated on the same five family folds."""
from search import Spec,evaluate,load
def grid():
    for view in ['effort','physical','spread','device']:
        for ratio in [.35,.7,1.2]:
            yield f'{view}_read{ratio}',Spec(view,.13,.028,.55,.75,extras=ratio)
    for k,(gamma,ridge) in enumerate([(.025,.002),(.06,.006),(.09,.015),(.2,.055),(.3,.12),(.5,.2)]):
        for r in [0.,.7]:
            yield f'curve{k}_{r}',Spec('effort',gamma,ridge,.55,.75,robust=r,extras=.7)
    for k,(hw,rw,linear,gain) in enumerate([(.35,.7,.75,.5),(.7,.7,.75,.5),(.7,.95,.3,1.),(.35,.95,.3,1.),(.7,.7,1.5,1.),(.35,.7,.75,1.5)]):
        yield f'mix{k}',Spec('effort',.1,.02,hw,.75,linear=linear,gain=gain,extras=rw)
if __name__=='__main__':evaluate(load(),grid(),'refine.tsv')
