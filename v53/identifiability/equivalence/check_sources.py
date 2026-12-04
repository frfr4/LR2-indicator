"""원본 MD5를 검증한 개발 BMS에서 두 타건 시계를 다시 추출해 보관 시계와 직접 대조한다."""
import argparse
from collections import Counter
import csv
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

import numpy as np

HERE=Path(__file__).resolve().parent
EXTRACT=HERE.parents[1]/"articulation/extract.cpp"
EXPECTED_CLOCK="848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7"
EXPECTED_INPUTS="ba4bd35b580b30417871fd60aed606863301872af4fe7fd326f828c32d95d716"
CACHE_FIELDS=("status","full_times","key_masks","scratch","key_times","key_frame_masks","residual")


def sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name)
        f.write(data)
    os.replace(temp,path)


def protected_path(root):
    if root.resolve().is_relative_to(HERE.parents[2]):
        raise ValueError("원본 및 검산 중단점은 저장소 외부 비공개 폴더에 둡니다.")


def compiler(headers,private):
    flags=["c++","-std=c++17","-O2","-I"+str(headers),"-I"+str(headers.parents[1]/"dep/sqlite")]
    deps=subprocess.check_output([*flags,"-MM",str(EXTRACT)],text=True).replace("\\\n"," ")
    paths=[Path(name) for name in shlex.split(deps.partition(":")[2])]
    versions={p.name:sha(p) for p in paths}
    if len(versions)!=len(paths): raise ValueError("컴파일 헤더 이름 중복")
    versions["compiler"]=subprocess.check_output(["c++","--version"],text=True).splitlines()[0]
    sqlite=os.environ.get("SQLITE_LIB", "-lsqlite3")
    versions["flags"]=["-std=c++17","-O2",sqlite]
    stamp=hashlib.sha256(json.dumps(versions,sort_keys=True).encode()).hexdigest()
    binary=private/("extract-"+stamp)
    if not binary.exists():
        with tempfile.TemporaryDirectory(dir=private) as folder:
            tmp=Path(folder)/"extract"
            subprocess.run([*flags,str(EXTRACT),sqlite,"-o",str(tmp)],check=True)
            tmp.replace(binary)
    return binary,stamp


def universe(prepared):
    inputs = prepared / "s_inputs.npz"
    if sha(inputs) != EXPECTED_INPUTS:
        raise ValueError("개발 분할 입력 지문 불일치")
    with np.load(inputs,allow_pickle=False) as f:
        dev=f["dev"]
        ids=f["md"][dev]
        labeled=np.isfinite(f["Y"][dev]).any(axis=1)
    if dev.shape!=(2835,) or len(set(ids))!=len(ids) or len(ids)!=2027 or labeled.sum()!=991:
        raise ValueError("개발 원곡군 입력 불일치")
    return dict(zip(ids,map(bool,labeled)))


def archived(path,allowed):
    rows={}
    h=hashlib.sha256()
    with path.open("rb") as f:
        for row in f:
            h.update(row)
            name=row[:32].decode("ascii")
            if name not in allowed: continue
            if name in rows: raise ValueError("개발 보관 시계 MD5 중복")
            parts=row.rstrip(b"\r\n").split(b"\t")
            size=int(parts[74]);end=75+size
            keys=np.fromstring(b" ".join(parts[75:end]),dtype=np.int64,sep=" ").reshape(-1,2)
            full=np.fromstring(b" ".join(parts[end+1:]),dtype=np.int64,sep=" ").reshape(-1,3)
            if len(keys)!=size or len(full)!=int(parts[end]): raise ValueError("시계 행 길이 불일치")
            rows[name]=(keys,full)
    if h.hexdigest()!=EXPECTED_CLOCK or rows.keys()!=allowed.keys():
        raise ValueError("보관 시계 지문/개발 MD5 불일치")
    return rows


def compare(line,name,reference):
    fields=line.split(b"\t",1)
    if fields[0].decode("ascii")!=name or len(fields)!=2: raise ValueError("원본 출력의 MD5/열 불일치")
    raw=np.fromstring(fields[1],dtype=np.int64,sep=" ").reshape(-1,3)
    delta,bits,corr=raw.T
    if np.any((bits<1)|(bits>255)) or np.any(delta<0) or np.any(abs(corr)>1): raise ValueError("판독기 값 범위 위반")
    us=np.cumsum(delta,dtype=np.int64);mask=bits&127;wheel=bits>>7;use=mask!=0
    if np.any(corr[~use]!=0): raise ValueError("스크래치 전용 행에 키 시각 보정이 있음")
    recovered=us[use]-us[use][0]+corr[use] if use.any() else us[use]
    keys,full=reference
    old_key=full[:,1]!=0
    if not np.array_equal(full[old_key,1],keys[:,1]): raise ValueError("보관 시계의 전체/키 입력 순서 불일치")
    old_residual=keys[:,0]-(full[old_key,0]-full[old_key,0][0]) if old_key.any() else keys[:,0]
    pairs=[(us,full[:,0]),(mask,full[:,1]),(wheel,full[:,2]),(recovered,keys[:,0]),(mask[use],keys[:,1]),
           (corr[use],old_residual)]
    flags=[bool(np.array_equal(a,b)) for a,b in pairs]
    result=dict(zip(CACHE_FIELDS,["exact" if all(flags) else "clock_mismatch",*flags]))
    result.update(key_rows=int(use.sum()),minus_one_us=int((corr[use]==-1).sum()),plus_one_us=int((corr[use]==1).sum()))
    return result


def decode(binary,paths,reference):
    names=[p.stem for p in paths]
    try:
        run=subprocess.run([binary,*paths],capture_output=True,timeout=max(45,8*len(paths)),check=True)
        rows=run.stdout.splitlines()
        if len(rows)!=len(names): raise ValueError("원본 판독 행 수 불일치")
        return {name:compare(line,name,reference[name]) for name,line in zip(names,rows)}
    except (ValueError,subprocess.SubprocessError) as exc:
        if len(paths)>1:
            # 한 손상 파일 때문에 같은 배치의 정상 파일도 누락하지 않도록 분리한다.
            return {k:v for p in paths for k,v in decode(binary,[p],reference).items()}
        return {names[0]:{"status":"decode_error","reason":str(exc)[:450]}}


def publish(private,rows,allowed,stamp,public):
    out=io.StringIO()
    w=csv.writer(out,delimiter="\t",lineterminator="\n")
    w.writerow(["md5","source_sha256",*CACHE_FIELDS])
    for k in sorted(allowed):
        r=rows.get(k,{"status":"source_missing"})
        w.writerow([k,r.get("source_sha256",""),*(r.get(c,"") for c in CACHE_FIELDS)])
    atomic(private/"status.tsv",out.getvalue().encode())
    stats={}
    for group,keys in (("all",list(allowed)),("public_rating",[k for k in allowed if allowed[k]]),
                       ("no_public_rating",[k for k in allowed if not allowed[k]])):
        tally=Counter(rows.get(k,{}).get("status","source_missing") for k in keys)
        stats[group]={name:tally[name] for name in ("exact","clock_mismatch","decode_error","source_md5_mismatch","source_missing")}
        stats[group]["total"]=len(keys)
    diff={name:sum(x.get("status")=="clock_mismatch" and not x[name] for x in rows.values()) for name in CACHE_FIELDS[1:]}
    exact=[r for r in rows.values() if r["status"]=="exact"]
    corrected={k:sum(r[k] for r in exact) for k in ("key_rows","minus_one_us","plus_one_us")}
    corrected["charts_with_nonzero"]=sum((r["minus_one_us"]+r["plus_one_us"])>0 for r in exact)
    report=dict(groups=stats,verified_keyboard_rounding=corrected,components_with_mismatches=diff,decoder_sha256=sha(EXTRACT),clocks_sha256=EXPECTED_CLOCK,
                provenance_sha256=stamp,available_source_bytes=sum(r.get("bytes",0) for r in rows.values()))
    data=(json.dumps(report,indent=2,sort_keys=True)+"\n").encode()
    atomic(private/"summary.json",data)
    if public: atomic(public,data)
    return stats


def execute(a):
    allowed=universe(a.prepared)
    reference=archived(a.prepared/"clocks",allowed)
    binary,tool_stamp=compiler(a.headers,a.private)
    identity=dict(program=sha(Path(__file__)),compiler_and_headers=tool_stamp,decoder=sha(binary),split_inputs=EXPECTED_INPUTS,
                  clocks=EXPECTED_CLOCK,numpy=np.__version__,development=hashlib.sha256("".join(sorted(allowed)).encode()).hexdigest())
    signature=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    cache=a.private/("checks-"+signature+".json")
    prior=json.loads(cache.read_text()) if cache.exists() else {}
    # 현재 있는 원본의 실제 내용 해시까지 맞을 때만 이전 판독을 재사용한다.
    rows={}; new=[]
    for key in sorted(allowed):
        path=a.charts/(key+".bms")
        if not path.is_file(): continue
        raw=path.read_bytes()
        fp=hashlib.sha256(raw).hexdigest()
        if hashlib.md5(raw).hexdigest()!=key:
            rows[key]=dict(status="source_md5_mismatch",source_sha256=fp,bytes=len(raw))
        elif prior.get(key,{}).get("source_sha256")==fp and prior[key]["status"] in ("exact","clock_mismatch"):
            rows[key]=prior[key]
        else:new.append((path,fp,len(raw)))
    for start in range(0,len(new),24):
        sample=new[start:start+24]
        decoded=decode(binary,[p for p,_,_ in sample],reference)
        for p,fp,size in sample:
            if sha(p)!=fp: raise ValueError("실행 중 원본 변경: "+p.stem)
            rows[p.stem]=dict(**decoded[p.stem],source_sha256=fp,bytes=size)
        atomic(cache,json.dumps(prior|rows,sort_keys=True).encode())
    atomic(a.private/"identity.json",(json.dumps(identity,sort_keys=True,indent=2)+"\n").encode())
    print(json.dumps(publish(a.private,rows,allowed,signature,a.public),ensure_ascii=False))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("prepared","charts","headers","private"):
        ap.add_argument(name,type=Path)
    ap.add_argument("--public",type=Path,help="익명 집계만 복사할 파일")
    a=ap.parse_args()
    protected_path(a.private);protected_path(a.charts)
    a.private.mkdir(parents=True,mode=0o700,exist_ok=True)
    with (a.private/"compare.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        execute(a)


if __name__=="__main__":
    main()
