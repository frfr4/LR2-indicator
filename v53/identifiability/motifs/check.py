"""작은 합성 시간열에서 C++ 64개 필터 반응을 독립 NumPy 직접합과 대조한다."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
for var in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[var]="1"
import numpy as np
from features import PROTOCOL, SOURCE, bank


def direct(rows,kernels):
    n=len(rows)
    masks=np.array([m for m,_ in rows],int)
    rates=np.array([r for _,r in rows])
    active=(masks[:,None]>>np.arange(8))&1
    out=[]
    for line in kernels.decode().splitlines():
        k,d,bias,*weights=map(float,line.split())
        width=int(k)
        x=active@weights[:8]+(active@weights[8:16])*rates
        raw=np.full(n,bias)
        for t,w in enumerate(weights[16:16+width]):
            offset=(t-width//2)*int(d)
            for i in range(n):
                if 0<=i+offset<n:raw[i]+=w*x[i+offset]
        out.extend([raw.max(),raw.mean(),np.maximum(raw,0).mean(),np.mean(raw>0)])
    return np.array(out)


def shuffled(rows,seed):
    out=rows.copy()
    rng=np.random.RandomState(seed)
    for n in range(len(out),1,-1):
        threshold=(2**32-n)%n
        while True:
            x=int(rng.randint(2**32,dtype=np.uint32))
            if x>=threshold: break
        idx=x%n
        out[n-1],out[idx]=out[idx],out[n-1]
    return out


def main():
    config=json.loads(PROTOCOL.read_text())
    kernels=bank(config)
    # 2·4번은 같은 시각의 키, 128은 독립 스크래치, 129는 스크래치와 동시 건반이다.
    masks=[1,2,4,128,129,63,8,16,32,64,65]
    ticks=np.array([0,4,4,8,16,24,32,40,48,56,64])*1000
    with tempfile.TemporaryDirectory() as folder:
        work=Path(folder)
        (work/"bank").write_bytes(kernels)
        subprocess.run(["c++","-std=c++17","-O3",SOURCE,"-o",work/"extract"],check=True)
        for speed in (1,2,4):
            times=ticks//speed
            rows_by_us={}
            for t,m in zip(times,masks):rows_by_us[t]=rows_by_us.get(t,0)|m
            rows=[]
            for t,m in rows_by_us.items():
                rows.append((m,100000/(t-last) if rows else 0.))
                last=t
            full=" ".join(f"{t} {m&127} {m>>7}" for t,m in zip(times,masks))
            source="fixture "+"0 "*73+"0 "+str(len(masks))+" "+full+"\n"
            output=subprocess.check_output([work/"extract",work/"bank",str(config["shuffle_seed"])],input=source,text=True)
            a=np.array(output.split()[1:],float).reshape(2,-1)
            expected=[len(rows),sum(int(m).bit_count() for m,_ in rows),
                      (times[-1]-times[0])/1e6,np.mean([r for _,r in rows]),25*speed]
            for s,r in enumerate((rows,shuffled(rows,config["shuffle_seed"]))):
                np.testing.assert_allclose(a[s,:5],expected,atol=1e-13,rtol=1e-13)
                np.testing.assert_allclose(a[s,5:],direct(r,kernels),atol=1e-11,rtol=1e-12)
    print("합성 동시 입력·스크래치·3종 배속에서 순서 및 셔플 1,566개 C++ 값 독립 직접합 일치")


if __name__=="__main__":
    main()
