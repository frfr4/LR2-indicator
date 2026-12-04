"""쌍 손실의 잔차 기준 S를 개발 원곡군 이중 분할과 훈련 전용 BEST로 생성한다."""
import argparse
import fcntl
import hashlib
import inspect
import json
import os
from pathlib import Path
import platform
import sys
import tempfile

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
import scipy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "learningcurve"))
import run as curve
from train import explicit_splits


def atomic(path, writer):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as buf:
        tmp = Path(buf.name)
        try:
            writer(buf)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    tmp.replace(path)


def canonical(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2)+"\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(prepared):
    sources = curve.source_manifest()
    # 다른 실험의 계산 코드를 바꾸어도 이 데이터의 분할 정의만 같다면 재사용할 수 있다.
    for name in ("train", "evidence"):
        sources.pop("v53/pairloss/"+name+".py", None)
    sources["v53/pairloss/train.py#explicit_splits"] = sha(inspect.getsource(explicit_splits).encode())
    return dict(inputs={f:curve.digest(prepared / f) for f in ("s_inputs.npz","entries.json","observations.zip")},
                sources=sources, python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                inner_groups=3, basis="S 80% + R 20%", reserved="dev fold 4 and all non-development")


def read(prepared):
    with np.load(prepared / "s_inputs.npz", allow_pickle=False) as z:
        index = {k:z[k] for k in ("dev","fold","family")}
        keep = index["dev"] & (index["fold"] != 4)
        d = {k:z[k][keep] for k in ("md","Y","family","pop","hand","sequence")}
        d.update(Z=z["Z"][:,keep], F=z["F"][:,keep], m=z["m"], declared_total=z["L"][keep,34])
    if len(keep) != 2835 or sum(index["dev"]) != 2027:
        raise ValueError("고정 S 데이터의 행 수가 다릅니다.")
    if set(index["family"][keep]) & set(index["family"][~keep]):
        raise ValueError("보류곡과 개발 원곡군 중복")
    return keep, index, d


def assert_partition(d, tr, va):
    if not tr.any() or not va.any() or np.any(tr & va):
        raise ValueError("입력 분할 오류")
    if set(d["family"][tr]) & set(d["family"][va]):
        raise ValueError("학습·평가 원곡군 중복")


def predict(d, matrices, observations, refs, tr, va):
    assert_partition(d, tr, va)
    # fit_fold에 넘기기 전 지력·보조값용 자료도 적용 범위를 강제한다.
    mask = tr[observations[1]]
    train_obs = tuple(a[mask] for a in observations)
    assert tr[train_obs[1]].all() and not va[train_obs[1]].any()
    train_refs = {k:refs[k] for k in d["md"][tr] if k in refs}
    fitted = curve.fit_fold(d, matrices, train_obs, train_refs, tr, va)
    rows = fitted["row"]
    return fitted["prediction"][va[rows]]


def checked_fit(cache, tag, signature, d, matrices, obs, refs, tr, va, poison=False):
    path = cache / (tag+".npz")
    entry_key = sha(signature.encode()+tr.tobytes()+va.tobytes())
    if not path.exists():
        p = predict(d, matrices, obs, refs, tr, va)
        if poison:
            changed = d["Y"].copy()
            changed[~tr] = [1000000., -2000000.]
            replay = predict(dict(d, Y=changed), matrices, obs, refs, tr, va)
            if not np.array_equal(replay, p):
                raise ValueError("학습 밖 정답 교체가 S 예측을 변경했습니다.")
        atomic(path, lambda f: np.savez(f, predict=p, key=entry_key,
                                        prediction_sha=sha(p.tobytes()), poison=poison))
    with np.load(path, allow_pickle=False) as ckpt:
        p = ckpt["predict"]
        if (str(ckpt["key"]) != entry_key or p.shape != (va.sum(),2) or not np.isfinite(p).all() or
                str(ckpt["prediction_sha"]) != sha(p.tobytes()) or bool(ckpt["poison"]) != poison):
            raise ValueError(f"{tag} 중단점 지문/형식 불일치")
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("prepared", type=Path)
    ap.add_argument("root", type=Path, help="비공개 출력 루트. dataset/에 원래 2,835행으로 저장")
    args = ap.parse_args()
    prepared, root = args.prepared.resolve(), args.root.resolve()
    if root.is_relative_to(HERE.parents[1]):
        ap.error("출력은 저장소 밖 비공개 폴더에 둡니다.")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chdir(prepared)
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        execute(prepared, root)


def execute(prepared, root):
    provenance = fingerprint(prepared)
    raw = canonical(provenance)
    signature = sha(raw)
    dataset, cache = root/"dataset", root/"checkpoints"
    for p in (dataset, cache):
        p.mkdir(mode=0o700, exist_ok=True)
    origin = root/"provenance.json"
    if origin.exists() and origin.read_bytes() != raw:
        raise ValueError("입력·소스·수치 환경 지문이 기존 출력과 다릅니다. 새 비공개 루트를 사용하세요.")
    if not origin.exists():
        if any(dataset.iterdir()) or any(cache.iterdir()):
            raise ValueError("기존 산출물의 출처 지문을 확인할 수 없습니다.")
        atomic(origin, lambda f:f.write(raw))

    keep, index, d = read(prepared)
    obs = curve.joined(d)
    if not np.all((obs[1] >= 0) & (obs[1] < keep.sum())):
        raise ValueError("보류곡 BEST가 입력에 들어왔습니다.")
    refs = curve.official_entries(prepared/"entries.json")
    matrices = [(curve.design(d,j,curve.MODEL),curve.design(d,j,curve.Spec("none"))) for j in (0,1)]
    splits = [(k,tr,va) for k,tr,va in explicit_splits(index) if k not in ("challenge","external")]
    splits.append(("final", keep, np.zeros_like(keep)))
    expected = [f"{tag}{i}" for tag in ("select","confirm") for i in range(4)] + ["final"]
    if [k for k,_,_ in splits] != expected:
        raise ValueError("잔차 실험 분할 정의가 예상과 다릅니다.")
    report = {}
    for tag, train, val in splits:
        if np.any((train|val)&~keep):
            raise ValueError("보류 자료 편입")
        tr, va = train[keep], val[keep]
        if va.any():
            assert_partition(d, tr, va)
        group = np.array([int(sha(("pairloss-nested-v1/"+tag+"/"+fam).encode())[:16],16)%3
                          for fam in d["family"]])
        p = np.full((keep.sum(),2), np.nan)
        for i in range(3):
            score = tr & (group == i)
            fit = tr & (group != i)
            p[score] = checked_fit(cache, f"{tag}-inner{i}", signature, d, matrices, obs, refs,
                                   fit, score, poison=(tag=="select0" and i==0))
        if va.any():
            p[va] = checked_fit(cache, tag+"-outer", signature, d, matrices, obs, refs, tr, va)
        base = np.full((len(keep),2), np.nan)
        base[keep] = p
        if not np.isfinite(base[train|val]).all() or not np.isnan(base[~(train|val)]).all():
            raise ValueError("S 잔차 기준 예측 누락/범위 오류")
        result = dataset / (tag+".npz")
        if not result.exists():
            atomic(result, lambda f:np.savez(f, train=train, val=val, base=base))
        else:
            with np.load(result, allow_pickle=False) as old:
                if (not np.array_equal(old["train"],train) or not np.array_equal(old["val"],val) or
                        not np.array_equal(old["base"],base,equal_nan=True)):
                    raise ValueError(f"{tag} 공개된 비공개 결과가 체크포인트와 다릅니다.")
        report[tag] = dict(train=int(tr.sum()), val=int(va.sum()), sha256=curve.digest(result))
        print(f"{tag} 완료, 학습 차분 {tr.sum()}, 평가 차분 {va.sum()}", flush=True)
    manifest = dict(signature=signature, splits=report, nested_refits=35, contamination_replays=1,
                    tested_hyperparameters=0, rows=len(keep), allowed=int(keep.sum()))
    atomic(dataset/"manifest.json", lambda f:f.write(canonical(manifest)))


if __name__ == "__main__":
    main()
