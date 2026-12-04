"""동일 선수가 친 개발 차분 쌍과 차분별 물리 특징. 계산은 Git 밖에서 실행한다."""
from pathlib import Path
import hashlib
import io
import json
from zipfile import ZipFile

import numpy as np
from scipy.spatial.distance import cdist

OBS = "46c151f5536f8c0e2ca2702003e229a712e81bfb3df81bd26e0a7018d08db945"


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def physical(data, gauge):
    # 한 차분 안에서만 6배치×2장비를 요약한다. gauge의 실제 비용은 별도 입력이다.
    h = data["hand"]
    rows = [1, 4, 5] if gauge == 0 else [0, 1, 2]
    channels = [1, 2, 3, 4, 5, 6, 7, 8, 9]
    profile = h[:, :, :, rows, :][..., channels]
    mean = profile.mean((1, 2))
    bank = [np.log1p(mean).reshape(len(h), -1)]
    timing = data["sequence"][:, [3, 4, 5] if gauge == 0 else [0, 1, 2]].reshape(len(h), -1)
    bank.append(np.log1p(timing))
    bank.append(np.log1p(profile[:, :, 1].mean(1)) - np.log1p(profile[:, :, 0].mean(1)))
    bank.append(np.log1p(profile.max(1)) - np.log1p(profile.min(1)))
    # Z contains S's matched neutral body, gesture, suffix and scratch features.
    neutral = data["Z"][gauge]
    return [np.ascontiguousarray(x.reshape(len(h), -1)) for x in [neutral, *bank]]


def features(bank, train, view):
    # 축소 기저는 오직 해당 학습 분할에서만 정한다. 마지막 선형항이 외삽을 허용한다.
    mode, geometry = divmod(view, 3)
    groups = [[0, 1], [0, 1, 2], [0, 1, 3], [0, 1, 2, 3, 4]][mode]
    raw = np.column_stack([bank[i] for i in groups])
    raw = (raw - raw[train].mean(0)) / np.where(raw[train].std(0) > 1e-8, raw[train].std(0), 1.)
    _, directions = np.linalg.eigh(raw[train].T @ raw[train])
    axes = raw @ directions[:, -24:][:, ::-1]
    axes /= np.maximum(axes[train].std(0), 1e-8)
    parts = [axes]
    if geometry >= 1:
        # 구간선형 손동작 상호작용. 두 끝에서 기울기는 열려 있다.
        cut = np.quantile(axes[train, :12], [.25, .75], axis=0)
        parts.extend([np.maximum(0., axes[:, :12] - q) for q in cut])
    if geometry == 2:
        parts.append(axes[:, :8] * np.roll(axes[:, :8], 1, axis=1))
    return np.column_stack(parts)


def packed_records(ids, obs, allowed):
    if sha(obs) != OBS:
        raise ValueError("BEST 원본 SHA-256 불일치")
    with ZipFile(obs) as z, np.load(io.BytesIO(z.read("observations.npz")), allow_pickle=False) as d:
        index = dict(zip(ids[allowed], np.flatnonzero(allowed)))
        mapping = np.array([index.get(k, -1) for k in d["md5"]])
        mapped = mapping[d["i"]]
        take = mapped >= 0
        chart, user, lamp = mapped[take], d["u"][take], d["lamp"][take]
    width = (int(user.max()) // 64 + 1) * 64
    grid = np.zeros((len(ids), width), np.uint8)
    grid[chart, user] = lamp
    if np.count_nonzero(grid) != len(lamp):
        raise ValueError("중복된 BEST 또는 유효하지 않은 램프")
    def pack(mask):
        return np.packbits(mask, axis=1).view(np.uint64)
    return pack(grid > 0), pack(grid >= 2), pack(grid >= 4)


def comparison_pairs(train, hand, fam):
    """훈련 차분 안에서 손 부담이 가까운 원곡군의 차분을 찾는다."""
    ids = np.flatnonzero(train)
    scale = hand[train].std(0)
    z = (hand[train] - hand[train].mean(0)) / np.where(scale > 1e-8, scale, 1.)
    distance = cdist(z, z, "sqeuclidean")
    distance[fam[ids, None] == fam[ids]] = np.inf
    order = np.argsort(distance, axis=1, kind="stable")
    # 비슷한 패턴의 직접 대조와 멀리 떨어진 부하의 양 끝을 모두 포함한다.
    neighbours = order[:, [*range(16), 20, 24, 32, 48, 64, 96, 128, 192]]
    a = np.repeat(ids, neighbours.shape[1])
    b = ids[neighbours.ravel()]
    pairs = np.unique(np.sort(np.column_stack([a, b]), axis=1), axis=0)
    assert train[pairs].all() and (fam[pairs[:,0]] != fam[pairs[:,1]]).all()
    return pairs.T


def counts(pairs, packed):
    a, b = pairs
    played, easy, hard = packed
    pieces = []
    for start in range(0, len(a), 128):
        i, j = a[start:start+128], b[start:start+128]
        left, right = played[i], played[j]
        def n(mask):
            return np.bitwise_count(mask).sum(axis=1, dtype=np.int32)
        values = [n(left & right)]
        for success in (easy, hard):
            si, sj = success[i], success[j]
            values.extend([n(si & right & ~sj), n(sj & left & ~si)])
        pieces.append(np.column_stack(values))
    return np.vstack(pieces)
