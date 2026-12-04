"""동결 최종 적합에서 적합 제외 정답을 합성 값으로 교란해 계수의 독립성을 검사한다."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import numpy as np
from campaign import trial
from exact import exact_fit
from movement_inputs import MODEL,common,data,features,base_fold,design,save_npz


def main():
    root=Path(sys.argv[1]).resolve()
    d=data()
    outside=~d['dev']
    d['Y'][outside]=np.column_stack((np.linspace(-1e4,1e4,outside.sum()),np.linspace(1e4,-1e4,outside.sum())))
    neutral,costs=features(d,root/'exposure.tsv')
    out=[]
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        for stage in (root,root/'exact'):
            spec=json.loads((stage/'model.json').read_text())
            cache=root/spec['screen_sha256']
            f=Path(tmp)/(stage.name+'.npz')
            if stage==root:
                mask,p=trial(d,neutral,costs,spec['params'],spec['candidate'],0,-1,cache,f)
            else:
                z,w=design(d,0,MODEL)
                train,mask,path,old,part=base_fold(d,0,-1,cache)
                with np.load(path) as a:
                    p,m=exact_fit(d,np.c_[z,neutral],w,costs,spec['params'],train,mask,a['easy'],old,part)
                save_npz(f,**dict(zip(('mean','scale','centers','alpha','price'),m)))
            expected=np.loadtxt(stage/'predictions.tsv',skiprows=1,usecols=(1,2))
            sha=hashlib.sha256(f.read_bytes()).hexdigest()
            assert mask.all() and sha==spec['weights_sha256']
            error=float(np.max(np.abs(p-expected)))
            assert error<1e-11
            out.append({'candidate':spec['candidate'],'weights_sha256':sha,'max_delta_to_decimal_snapshot':error})
    common.dump(root/'isolation.json',{'replaced_outside_labels':int(outside.sum())*2,'models':out})

if __name__=='__main__':
    main()
