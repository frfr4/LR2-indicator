"""Freeze the family-CV selection. Quantize input centres, never scores."""
from select_s import BASE,replace
from search import *
MODEL=replace(BASE,robust=.8)
BLEND=(1.,.5,.30)
def save_model(model,name):
    mu,scale,x,alpha,price=model
    step=abs(x).max(0)/100000000.
    step=np.where(step>0,step,1.)
    q=np.rint(x/step)
    assert np.max(abs(q))<=100000000
    q=q.astype(np.int32)
    with (HERE/('centers_'+name+'.hpp')).open('w') as f:
        f.write('#pragma once\n#include <cstdint>\nnamespace chart_radar::v53::player_s::weights::'+name+' {\n')
        for k,v in [('mean',mu),('scale',scale),('quantum',step),('alpha',alpha),('cost',price)]:emit(f,k,v)
        f.write('inline constexpr std::int32_t center[]['+str(x.shape[1])+']={\n')
        for row in q:f.write('{'+','.join(str(v) for v in row)+'},\n')
        f.write('};\n}\n')
    return mu,scale,q*step,alpha,price

def fit_final(d):
    s=MODEL;raw=[];original=[]
    with (HERE/'weights_s.hpp').open('w') as f:
        f.write('#pragma once\n#include "centers_easy.hpp"\n#include "centers_hard.hpp"\n')
        f.write('namespace chart_radar::v53::player_s::weights {\n')
        emit(f,'ruler',d['m']);emit(f,'blend',BLEND)
        f.write(f'inline constexpr double gamma={s.gamma},linear={s.linear};\n}}\n')
    with np.load('s_aux_-1.npz') as aux:
        for j,name in enumerate(['easy','hard']):
            z,w=design(d,j,s)
            model=learn(z,w,d['F'][j],j,s,d['pop'],d['Y'][:,j],d['dev'],d['m'],aux[name],d['Y'][:,1] if not j else None)
            native=save_model(model,name)
            print(name,'centers x features',native[2].shape,'costs',native[4].round(5).tolist())
            raw.append(infer(z,d['F'][j],native,s));original.append(infer(z,d['F'][j],model,s))
    v=predict(raw,d['m'],*BLEND)
    exact=predict(original,d['m'],*BLEND)
    print('quantization delta',np.max(abs(exact-v)),np.mean(abs(exact-v)),flush=True)
    assert np.isfinite(v).all()
    with open('s_lamps.tsv','w') as f:
        for k,a,b in zip(d['md'],v,exact):print(k,*a,*b,file=f,sep='\t')
    u=~d['dev']
    print('external',*metric(v[u],d['Y'][u]))
    print('range',np.quantile(v,[0,.01,.5,.99,1],axis=0),'inversions',sum(v[:,0]>v[:,1]))
    for j in [0,1]:
        y=d['Y'][:,j]
        for lo,hi in [(0,6),(6,15),(15,24),(24,25),(25,29)]:
            t=u&(y>=lo)&(y<hi)
            print(j,lo,t.sum(),*[round(abs(a[t,j]-y[t]).mean(),4) for a in [d['R'],v]])
if __name__=='__main__':fit_final(load())
