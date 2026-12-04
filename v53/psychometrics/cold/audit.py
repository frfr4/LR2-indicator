"""평가 차분 BEST를 모두 반전하여 같은 조건의 선수/차분 확률이 변하는지 확인한다."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('cold_run', HERE/'run.py')
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)
np = run.np


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ('prepared','nested','motif_cache','output'):
        ap.add_argument(k,type=Path)
    args = ap.parse_args()
    prep,nested,motifs,output = [getattr(args,k).resolve() for k in ('prepared','nested','motif_cache','output')]
    os.chdir(prep)
    with np.load('s_inputs.npz',allow_pickle=False) as f:
        keep = f['dev'] & (f['fold']!=4)
        d = {k:f[k][keep] for k in ('md','family','fold')}
        d['m'] = f['m']
    with np.load(nested/'select0.npz',allow_pickle=False) as f:
        val = f['val'][keep]
        s = f['base'][keep]
        s[~val] = np.nan
    ids,raw,_ = run.load_features(prep/'clocks',motifs)
    assert np.array_equal(ids[keep],d['md'])
    x = raw[keep,0,:]
    refs = run.curve.official_entries(prep/'entries.json')
    reserve = np.array([int(hashlib.sha256(('cold-profile/'+g).encode()).hexdigest(),16)%3==0 for g in d['family']])
    u,i,lamp = run.curve.joined(d)
    order = np.argsort(i,kind='stable')
    offsets = np.r_[0,np.cumsum(np.bincount(i,minlength=len(x)))]
    result = dict(gauge='easy',fold=0,panel=0,flipped_records=int(val[i].sum()),runs=2)
    hashes = []
    for poison in (False,True):
        y = lamp>=2
        # 모델에 들어가는 공개 레코드 자체에서도 바깥 곡을 제거한다.
        train_refs = {d['md'][k]:refs[d['md'][k]] for k in np.flatnonzero(~val) if d['md'][k] in refs}
        if poison:
            y[val[i]] = ~y[val[i]]
        known = np.array([md in train_refs and train_refs[md]['clearDifficulty'].get('easy') is not None for md in d['md']])
        anc, cal = known & ~reserve, known & reserve
        slope = np.zeros(len(x))
        level = np.zeros(len(x))
        for k in np.flatnonzero(anc):
            entry = train_refs[d['md'][k]]
            slope[k],level[k] = entry['chartDiscrimination'],entry['clearDifficulty']['easy']
        theta,counts=run.curve.ability(u,i,y,slope,level,anc)
        h = hashlib.sha256()
        def capture(users, levels, loading, theta, real, shuffled, held_y):
            offset=3.*(theta[users]-levels)
            h.update(np.array([levels]).tobytes())
            h.update(loading.tobytes())
            eta=np.column_stack([offset,offset+real[users]@loading,offset+shuffled[users]@loading])
            h.update(eta.tobytes())
            return []
        run.score = capture
        row=run.one_panel(d,0,'easy',0,train_refs,s,x,(u,i,order,offsets),y,theta,counts,slope,level,anc,cal,val)
        hashes.append(h.hexdigest())
        result.update(inference_charts=len(row['scored']))
    if hashes[0]!=hashes[1]:
        raise ValueError('바깥 BEST 반전이 추론값을 변경했습니다')
    result['unchanged']=True
    if output.exists() and json.loads(output.read_text())!=result:
        raise ValueError('기존 진단 결과 불일치')
    run.atomic(output,result)
    print(result)


if __name__=='__main__':
    main()
