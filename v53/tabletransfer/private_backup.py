"""표 연구 원본과 체크포인트를 Git 밖에서 각각 묶고, 해시를 확인한 파일만 복원한다."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import tarfile
import tempfile

DATA = {"charts","tables","komasan","topcheck","chart-SHA256SUMS","chart-manifest.jsonl",
        "raw-inventory.json","native.tsv","native-state.json","splits.tsv","split-manifest.json",
        "family-metadata-v1","family-source-v2","family-source-links.tsv","family-source-aggregate.json"}
REPO = Path(__file__).resolve().parents[2]
MANIFEST = "TABLETRANSFER-MANIFEST.json"


def outside(path):
    path=path.resolve()
    if path.is_relative_to(REPO):
        raise ValueError("원자료와 묶음은 공개 저장소 밖에 보존해야 합니다")
    return path


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def pack(root, archive, kind):
    root,archive=outside(root),outside(archive)
    trees=[root]
    if kind=="jackruns":
        trees=[root/"jackruns-20261204",root/"radarlearn-20261204/jackruns/sources"]
    elif kind=="fingerqueue":
        trees=[root/"fingerqueue-20261204",root/"jackroles-recovery-20261204"]
        evidence=root/"fingerqueue-evidence-20261204"
        if evidence.is_dir():
            trees.append(evidence)
    if any(archive.is_relative_to(tree) for tree in trees) or archive.exists():
        raise ValueError("새 묶음은 입력 트리 바깥의 새 파일명을 사용합니다")
    if kind=="jackruns":
        required=("model/frozen.json","alternation/frozen.json","validation/model-receipt.json",
                  "validation/alternation-receipt.json","counterfactual/windows.json")
        if not all((trees[0]/name).is_file() for name in required) or not (trees[1]/"train.tsv").is_file():
            raise ValueError("동결한 재타 연구와 분리된 근거 폴더가 필요합니다")
    elif kind=="fingerqueue":
        required=((trees[0],"training.json"),(trees[0],"validation/result.json"),(trees[0],"frozen.json"),
                  (trees[1],"frozen.json"),(trees[1],"public/results.json"))
        if not all((tree/name).is_file() for tree,name in required):
            raise ValueError("게이지 및 레이더의 동결 평가가 필요합니다")
    elif kind=="radarlearn":
        required=("validation/sealed.json","validation/external-sealed.json","data/charts.tsv",
                  "data/external/native.tsv","delta/frozen.json","multiaxis/frozen.json",
                  "phrases/frozen.json","returns/frozen.json")
        if not all((root/name).is_file() for name in required):
            raise ValueError("네 모델과 외부 평가가 동결된 학습 폴더가 필요합니다")
    elif not (root/"chart-SHA256SUMS").is_file():
        raise ValueError("완료된 표 연구 폴더가 필요합니다")
    files={}
    top_skip={"when-native.py","watcher-pid","guard-no-label-material"}
    for f in sorted(p for tree in trees for p in tree.rglob("*")):
        rel=f.relative_to(root)
        first=rel.parts[0]
        if kind in ("inputs","runs") and ((first in DATA)!=(kind=="inputs") or first in top_skip or first.startswith("mock-")):
            continue
        if f.is_symlink():
            # 이 두 실행기는 다른 비공개 트리를 임시 링크로 연결해 감사한 뒤 결과 파일을 따로 보존한다.
            transient=(Path("jackruns-20261204/boundary-replay"),
                       Path("radarlearn-20261204/jackruns/sources/additional/family-audit"))
            if kind=="jackruns" and any(rel.is_relative_to(d) for d in transient):
                continue
            raise ValueError(f"기호 링크는 묶음에 넣을 수 없습니다: {rel}")
        if not f.is_file() or f.suffix==".lock" or f.name.startswith(".nfs"):
            continue
        files[rel.as_posix()]={"bytes":f.stat().st_size,"sha256":digest(f)}
    manifest=json.dumps({"format":1,"kind":kind,"files":files},ensure_ascii=False,sort_keys=True).encode()
    with tempfile.NamedTemporaryFile(dir=archive.parent) as temp:
        with tarfile.open(fileobj=temp,mode="w:gz",compresslevel=3) as tar:
            info=tarfile.TarInfo(MANIFEST)
            info.size=len(manifest)
            info.mode=0o600
            tar.addfile(info,io.BytesIO(manifest))
            for name, meta in files.items():
                p=root/name
                info=tarfile.TarInfo(name)
                info.size=meta["bytes"]
                info.mode=0o700 if os.access(p,os.X_OK) else 0o600
                with p.open("rb") as f:
                    tar.addfile(info,f)
        temp.flush()
        # 생성 중 변경되었거나 손상된 파일이 있으면 묶음을 발행하기 전에 감지한다.
        read(Path(temp.name),None,quiet=True)
        os.link(temp.name,archive)
    print(kind,len(files),"파일",archive.stat().st_size,"바이트",digest(archive))


def read(archive, target, quiet=False):
    archive=outside(archive)
    if target is not None:
        target=outside(target)
        target.mkdir(mode=0o700,parents=True,exist_ok=True)
    count=0
    added=0
    with tarfile.open(archive,mode="r|gz") as tar:
        members=iter(tar)
        manifest=next(members)
        if manifest.name!=MANIFEST or not manifest.isfile() or manifest.size>64*1024*1024:
            raise ValueError("묶음 명세 오류")
        doc=json.loads(tar.extractfile(manifest).read())
        if doc["format"]!=1:
            raise ValueError("알 수 없는 묶음 형식")
        wanted=dict(doc["files"])
        for member in members:
            rel=PurePosixPath(member.name)
            if rel.is_absolute() or ".." in rel.parts or rel.as_posix()!=member.name or not member.isfile():
                raise ValueError("파일 경로/유형 오류")
            meta=wanted.pop(member.name)
            if member.size!=meta["bytes"]:
                raise ValueError("파일 크기 불일치")
            dst=target/member.name if target else None
            writing=False
            if dst is not None:
                if dst.resolve()!=dst or not dst.resolve().is_relative_to(target):
                    raise ValueError("대상 경로에 기호 링크가 있습니다")
                dst.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                if dst.exists():
                    if not dst.is_file() or digest(dst)!=meta["sha256"]:
                        raise ValueError("기존 파일과 충돌: "+member.name)
                else:
                    writing=True
            h=hashlib.sha256()
            with tar.extractfile(member) as f:
                if writing:
                    with tempfile.NamedTemporaryFile(dir=dst.parent) as tmp:
                        while chunk:=f.read(1024*1024):
                            tmp.write(chunk)
                            h.update(chunk)
                        if h.hexdigest()!=meta["sha256"]:
                            raise ValueError("SHA-256 불일치: "+member.name)
                        tmp.flush()
                        os.chmod(tmp.name,member.mode&0o700)
                        os.link(tmp.name,dst)
                    added+=1
                elif hashlib.file_digest(f,"sha256").hexdigest()!=meta["sha256"]:
                    raise ValueError("SHA-256 불일치: "+member.name)
            count+=1
        if wanted:
            raise ValueError("묶음에 누락된 파일이 있습니다")
    if not quiet:
        print(count,"파일 SHA-256 검증,",added,"파일 복원")


if __name__=="__main__":
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("pack","restore","verify"):
        a=sub.add_parser(name)
        if name=="pack":
            a.add_argument("root",type=Path)
            a.add_argument("kind",choices=("inputs","runs","radarlearn","jackruns","fingerqueue"))
        a.add_argument("archive",type=Path)
        if name=="restore":
            a.add_argument("target",type=Path)
    args=p.parse_args()
    if args.cmd=="pack":
        pack(args.root,args.archive,args.kind)
    else:
        read(args.archive,getattr(args,"target",None))
