"""Train the frozen configuration on development families, then export native weights."""
from paired_rounds import *
from training import emit
def export(model,lamp):
    mu,scale,A,alpha,cost=model
    step=np.max(abs(A),axis=0)/1.e8
    step[step==0.]=1.
    q=np.rint(A/step).astype('int32')
    with (HERE/('centers_t_'+lamp+'.hpp')).open('w') as f:
        f.write('#pragma once\n#include <cstdint>\nnamespace chart_radar::v53::player_t::weights::'+lamp+' {\n')
        for k,v in [('mean',mu),('scale',scale),('quantum',step),('alpha',alpha),('cost',cost)]:emit(f,k,v)
        f.write('inline constexpr std::int32_t center[][193]={\n')
        for row in q:f.write('{'+','.join(str(v) for v in row)+'},\n')
        f.write('};\n}\n')
    return mu,scale,q*step,alpha,cost
def run():
    choice=json.loads((OUT/'frozen.json').read_text())
    assert not json.loads((OUT/'axis_decision.json').read_text())['accepted']
    d=load();X=init(d);m=d['m'];s=Trial(**choice['params']);w=choice['weights']
    c=Pair(**choice['gap']) if 'gap' in choice else None
    shift=c.shift*c.subtract if c else 0.
    with (HERE/'weights_t.hpp').open('w') as f:
        f.write('#pragma once\n#include "centers_t_easy.hpp"\n#include "centers_t_hard.hpp"\n')
        f.write('namespace chart_radar::v53::player_t::weights {\n')
        emit(f,'blend',w)
        f.write(f'inline constexpr double gamma={s.gamma},linear={s.linear},rational={s.rational},offset={shift};\n}}\n')
    preds=[[],[]]
    with np.load('s_aux_-1.npz') as a:
        for j,name in enumerate(['easy','hard']):
            model=fit(d,j,s,X[j],d['dev'],a[name])
            if j==0 and c:replace_gap(d,X,s,d['dev'],a[name],model,c)
            for result,params in zip(preds,[model,export(model,name)]):
                p=infer(X[j][0],d['F'][j],params,s)
                if not j:p[:,4]-=shift
                result.append(p)
    exact,native=[predict(raw,m,*w[:3]) for raw in preds]
    diff=np.abs(exact-native).max()
    assert diff<.0001 and np.isfinite(native).all()
    print('max quantization error',diff)
    with open('t_lamps.tsv','w') as f:
        for k,row in zip(d['md'],native):print(k,*row,sep='\t',file=f)
if __name__=='__main__':run()
