"""보정 패널의 EASY 개인차가 바꾼 보조 정답만 계산한다. 보호군 정답은 열지 않는다."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile

from study import HERE, atomic, curve, digest, estimate, np, profiles, stars


def build(prep):
    os.chdir(prep)
    with np.load('s_inputs.npz',allow_pickle=False) as z:
        keep=z['dev'] & (z['fold']!=4)
        d={'md':z['md'][keep]}
        y=z['Y'][keep,0]
        m=z['m']
    with np.load('s_aux_4.npz',allow_pickle=False) as z:
        aux=z['easy'][keep,0]
    if keep.sum()!=1640:
        raise ValueError('기존 보호 원곡군 배정과 다릅니다')
    tr=np.isfinite(y)
    target=np.isfinite(aux) & ~tr
    if (tr&target).any():
        raise ValueError('공개 정답과 보조 정답 중복')
    refs=curve.official_entries(Path('entries.json'))
    slope=np.zeros(len(y)); difficulty=np.zeros(len(y))
    for k in np.flatnonzero(tr):
        ref=refs[d['md'][k]]
        slope[k]=ref['chartDiscrimination']
        difficulty[k]=ref['clearDifficulty']['easy']
    u,i,v=curve.joined(d); passed=v>=2
    theta,counts=curve.ability(u,i,passed,slope,difficulty,tr)
    panels=np.random.default_rng(61204).integers(0,2,len(theta))
    offsets=np.r_[0,np.cumsum(np.bincount(i,minlength=len(y)))]
    order=np.argsort(i,kind='stable')
    adjustments=np.full((len(y),2),np.nan)
    for panel in range(2):
        donors=panels==panel
        z=profiles(u,i,passed,theta,counts,slope,difficulty,tr,donors)
        for k in np.flatnonzero(target):
            ix=order[offsets[k]:offsets[k+1]]
            ix=ix[donors[u[ix]] & (counts[u[ix]]>=8)]
            ids=u[ix]
            labels=passed[ix].astype(float)
            if len(ix)<60 or min(labels.sum(),len(ix)-labels.sum())<6:
                continue
            center=theta[ids].mean()
            x=np.column_stack((np.ones(len(ix)),theta[ids]-center))
            beta0=estimate(x,labels)
            beta1=estimate(np.column_stack((x,z[ids])),labels)
            if min(beta0[1],beta1[1])>1.:
                location=center-np.array([beta0[0]/beta0[1],beta1[0]/beta1[1]])
                s=stars(location,m)
                adjustments[k,panel]=s[1]-s[0]
    results=[]
    for k in np.flatnonzero(~tr):
        if not target[k]: code='no_existing_aux'
        elif not np.isfinite(adjustments[k]).all(): code='insufficient'
        else: code='supported'
        delta=float(adjustments[k].mean()) if code=='supported' else 0.
        results.append((str(d['md'][k]),delta,code))
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prepared',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    prep=args.prepared.resolve();dest=args.output.resolve()
    if dest.is_relative_to(HERE.parents[1]): raise ValueError('개인 추정은 비공개 경로에 둡니다.')
    os.umask(0o077);dest.mkdir(parents=True,exist_ok=True)
    lock=(dest/'lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    filename='easy_adjustments.tsv'
    identity={str(p.name):digest(p) for p in (Path(__file__),HERE/'study.py',HERE/'protocol.md',
        prep/'s_aux_4.npz',prep/'entries.json',prep/'observations.zip',prep/'s_inputs.npz',HERE.parent/'fingering/players_fit.py')}
    manifest=dest/'adjustments-manifest.json'
    if manifest.exists():
        prev=json.loads(manifest.read_text())
        if prev['inputs']!=identity or prev['sha256']!=digest(dest/filename):
            raise ValueError('다른 입력 또는 체크포인트입니다. 새 폴더가 필요합니다.')
        print(prev['counts']);return
    results=build(prep)
    with tempfile.NamedTemporaryFile(dir=dest,mode='w',delete=False) as fp:
        w=csv.writer(fp,lineterminator='\n',delimiter='\t')
        w.writerow(('md5','delta','status'));w.writerows(results)
    Path(fp.name).replace(dest/filename)
    counts={s:sum(k==s for _,_,k in results) for s in ('supported','insufficient','no_existing_aux')}
    atomic(manifest,dict(inputs=identity,sha256=digest(dest/filename),counts=counts))
    print(counts,flush=True)


if __name__=='__main__':
    main()
