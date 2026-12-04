"""학습 밖의 BEST와 다른 패널의 같은 차분 결과를 바꾸어 개인차 적합 경로를 검산한다."""
import argparse
import os
from pathlib import Path

from study import np, profiles, placebo, one_chart, curve, atomic


def run(prepared, output):
    if output.is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError("검산 원본은 저장소 밖에 둡니다")
    os.chdir(prepared)
    with np.load('s_inputs.npz',allow_pickle=False) as z:
        keep=z['dev'] & (z['fold']!=4)
        d=dict(md=z['md'][keep])
        known=np.isfinite(z['Y'][keep,0])
        tr=known & (z['fold'][keep]!=0)
        va=known & ~tr
        m=z['m']
    u,i,best=curve.joined(d)
    y=best>=2
    refs=curve.official_entries(Path('entries.json'))
    slope=np.zeros(len(tr));diff=np.zeros(len(tr))
    for k in np.flatnonzero(tr):
        ref=refs[d['md'][k]];slope[k]=ref['chartDiscrimination'];diff[k]=ref['clearDifficulty']['easy']
    theta,n=curve.ability(u,i,y,slope,diff,tr)
    donor=np.random.default_rng(61204).integers(0,2,len(theta))==0
    primary=profiles(u,i,y,theta,n,slope,diff,tr,donor)
    corrupted=np.where(tr[i],y,~y)
    altered_theta,nc=curve.ability(u,i,corrupted,slope,diff,tr)
    checked=profiles(u,i,corrupted,altered_theta,nc,slope,diff,tr,donor)
    if not (np.array_equal(n,nc) and np.array_equal(theta,altered_theta) and np.array_equal(primary,checked)):
        raise ValueError('학습 밖 기록이 선수 좌표에 섞임')
    shuffled=placebo(primary,theta,n,donor)
    trials=0;changed=0
    for item in np.flatnonzero(va):
        ix=(i==item)&(n[u]>=8)
        users=u[ix]; labels=y[ix]
        test=~donor[users]
        a=one_chart(users,labels,theta,primary,shuffled,donor,m)
        b=one_chart(users,labels^test,theta,primary,shuffled,donor,m)
        if a is None: continue
        if [x['star'] for x in a['estimates']]!=[x['star'] for x in b['estimates']]:
            raise ValueError('시험 선수 정답이 차분 추정에 섞임')
        trials+=1
        changed+=a['estimates'][0]['sse']!=b['estimates'][0]['sse']
        if trials==24: break
    if trials!=24 or changed!=trials:
        raise ValueError('보정/시험 패널 검산 부족')
    atomic(output,dict(lamp='easy',fold=0,panel=0,changed_out_of_train_records=int((~tr[i]).sum()),
        ability_identical=True,profile_identical=True,held_charts_checked=trials,
        chart_estimates_identical=True,held_scoring_changed=changed))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prepared',type=Path); parser.add_argument('output',type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    run(args.prepared.resolve(),args.output.resolve())
