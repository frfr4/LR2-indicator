"""고정된 개발 원곡군 분할에서 LN 꼬리 차이로 중첩 S의 잔차를 설명한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
SIGNATURE = '2268d339dbbc0972f6c9fffbbfccafc25ae27a1da704732882c861722c847d20'
ORDERS = ('1234567', '7654321', '1357246', '6427531', '1324657', '7564231')
DEVICES = ('keyboard', 'controller')
METRICS = ('fingers_seconds_per_head', 'pinned_taps_per_head', 'adjacent_taps_per_head',
           'pivot_chords_per_head', 'scratch_interference_per_head', 'release_with_attack_per_head',
           'release_return_per_head', 'hand_tail_mean', 'hand_peak', 'pinned_work_rms')
CATEGORIES = ('source_missing', 'not_in_extract', 'decode_error', 'empty_chart', 'no_hold', 'hold_zero', 'hold_active')
MODELS = ('S', 'duration', 'full')
LAMPS = ('EASY', 'HARD', 'gap')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def keyed(path, header, allowed, convert):
    result = {}
    with path.open(newline='') as f:
        reader = csv.reader(f, delimiter='\t')
        if next(reader) != header:
            raise ValueError(f'{path.name} 헤더가 고정 특징 명세와 다릅니다')
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f'{path.name} 열 수 불일치')
            if row[0] in allowed:
                if row[0] in result:
                    raise ValueError(f'{path.name} 중복 행')
                result[row[0]] = convert(row[1:])
    return result


def features(root, md):
    allowed = set(md)
    status = keyed(root / 'status.tsv', ['md5','heads','hold_starts','code'], allowed,
                   lambda v: (int(v[0]), int(v[1]), v[2]))
    header = ['md5'] + [f'{o}_{d}_{m}' for o in ORDERS for d in DEVICES for m in METRICS]
    tables = [keyed(root / (name+'.tsv'), header, allowed, lambda row: np.array(row, dtype=float))
              for name in ('full', 'heads')]
    ok = {k for k, (_, _, code) in status.items() if code == 'ok'}
    if any(set(t) != ok for t in tables):
        raise ValueError('성공 상태와 두 특징 표의 차분이 다릅니다')
    x = np.zeros((len(md), 2, 10))
    kinds = []
    for i, k in enumerate(md):
        if k not in status:
            typestr = 'not_in_extract'
        else:
            heads, holds, code = status[k]
            if not (0 <= holds <= heads):
                raise ValueError('시작·LN 수 불일치')
            if code == 'missing':
                typestr = 'source_missing'
            elif code != 'ok':
                typestr = 'decode_error'
            else:
                f, h = tables[0][k], tables[1][k]
                if np.any(h != 0) or not np.all(np.isfinite(f) & (f >= 0)):
                    raise ValueError('꼬리 제거 대조/물리량 검산 실패')
                x[i] = (f - h).reshape(6, 2, 10).mean(axis=0)
                if holds == 0 and x[i].any():
                    raise ValueError('LN이 없는 차분에서 새 비용 발생')
                typestr = ('empty_chart' if heads == 0 else 'no_hold' if holds == 0
                           else 'hold_active' if x[i].any() else 'hold_zero')
        kinds.append(typestr)
    return x, np.array(kinds)


def fit(x, residual, families):
    """훈련 자료만 받아 원곡군당 동일 가중 Huber + ridge의 유일해를 구한다."""
    keep = np.isfinite(residual) & np.any(x != 0, axis=1)
    x, residual, families = x[keep], residual[keep], families[keep]
    coef = np.zeros(x.shape[1])
    info = dict(rows=len(x), families=len(set(families)), columns=0, iterations=0,
                positive=0, negative=0, design_rank=0, fit=0)
    if not len(x):
        return coef, info
    _, idx, counts = np.unique(families, return_counts=True, return_inverse=True)
    weight = 1.0 / counts[idx]
    weight /= weight.sum()
    scale = np.sqrt(weight @ (x * x))
    cols = scale > 0
    z = x[:, cols] / scale[cols]
    info['design_rank'] = int(np.linalg.matrix_rank(z))
    beta = np.zeros(z.shape[1])
    eye = np.eye(len(beta))
    for step in range(1, 101):
        w = weight / np.maximum(1., np.abs(residual - z @ beta))
        update = np.linalg.solve(z.T @ (w[:,None] * z) + eye, z.T @ (w * residual))
        diff = np.max(np.abs(update - beta))
        beta = update
        if diff <= 1e-10:
            break
    else:
        raise ValueError('Huber 적합 미수렴')
    coef[cols] = beta / scale[cols]
    info.update(columns=int(cols.sum()), iterations=step, positive=int(sum(coef > 0)),
                negative=int(sum(coef < 0)), fit=1)
    return coef, info


def cents(values):
    return np.rint(100 * values)


def bootstrap(diff, families):
    """같은 원곡군 표본에서 세 대조의 곡군 내 차분 합과 차분 수를 함께 추출한다."""
    names, idx, count = np.unique(families, return_inverse=True, return_counts=True)
    if len(names) < 2:
        return [None] * diff.shape[1]
    if not np.any(diff):
        return [[0.0, 0.0] for _ in range(diff.shape[1])]
    totals = np.column_stack([np.bincount(idx, weights=col, minlength=len(names)) for col in diff.T])
    rng = np.random.default_rng(53161204)
    sample = []
    for _ in range(50):
        draw = rng.integers(len(names), size=(100, len(names)))
        sample.append(totals[draw].sum(axis=1) / count[draw].sum(axis=1)[:,None] / 100)
    return np.percentile(np.concatenate(sample), [2.5, 97.5], axis=0).T.round(8).tolist()


def statistics(y, p, groups, mask, with_ci):
    valid = mask & np.isfinite(y)
    yr = y[valid]
    gs = groups[valid]
    error = np.abs(p[valid] - yr[:,None])
    out = dict(n=int(valid.sum()), families=len(set(gs)), models={})
    for i, model in enumerate(MODELS):
        e = error[:,i]
        if len(e):
            median, p90 = np.percentile(e, [50, 90]) / 100
            metric = dict(sum_abs_cents=int(e.sum()), mae=round(float(e.mean()/100),8),
                          median=float(median), p90=round(float(p90),8), worst=float(e.max()/100))
        else:
            metric = dict(sum_abs_cents=0, mae=None, median=None, p90=None, worst=None)
        out['models'][model] = metric
    if with_ci:
        diff = error[:,[1,2,2]] - error[:,[0,0,1]]
        out['delta_mae_ci95'] = dict(zip(('duration_minus_S', 'full_minus_S', 'full_minus_duration'),
                                          bootstrap(diff, gs)))
    return out, valid, error


def summary(y, p, groups, kinds):
    regions = {'all': np.ones(len(y), dtype=bool), 'recovered_decoded': np.isin(kinds, ['empty_chart','no_hold','hold_zero','hold_active']),
               'hold_any': np.isin(kinds, ['hold_zero','hold_active'])}
    regions.update({s: kinds == s for s in CATEGORIES})
    y0, p0 = cents(y), cents(p)
    targets = [y0[:,0], y0[:,1], y0[:,1]-y0[:,0]]
    predictions = [p0[:,:,0], p0[:,:,1], p0[:,:,1]-p0[:,:,0]]
    report = {}
    for lamp, target, pred in zip(LAMPS, targets, predictions):
        lamp_regions = dict(regions)
        if lamp != 'gap':
            for name,mask in [('below3', target < 300), ('3to10', (target >= 300)&(target < 1000)),
                              ('10to20', (target >= 1000)&(target < 2000)),
                              ('20to25', (target >= 2000)&(target < 2500)),
                              ('25to28', (target >= 2500)&(target <= 2800)), ('above28', target > 2800)]:
                lamp_regions[name] = mask
        entries = {}
        for name, mask in lamp_regions.items():
            record, valid, err = statistics(target, pred, groups, mask, with_ci=name in regions)
            if name not in regions:
                record['source_counts'] = {s: int((valid & (kinds == s)).sum()) for s in CATEGORIES}
            if lamp != 'gap':
                yy = target[valid]
                eligible = yy <= 2800
                record['strict_eligible'] = int(eligible.sum())
                for i,model in enumerate(MODELS):
                    hit = eligible & (err[:,i] < np.where(yy < 2500, 30, 20))
                    record['models'][model]['strict_hits'] = int(hit.sum())
            entries[name] = record
        report[lamp] = entries
    return report


def load_scope(prepared):
    with np.load(prepared, allow_pickle=False) as z:
        keep = z['dev'] & (z['fold'] != 4)
        if keep.shape != (2835,) or keep.sum() != 1640:
            raise ValueError('고정 개발 차분 수가 다릅니다')
        families = z['family']
        if set(families[keep]) & set(families[~keep]):
            raise ValueError('봉인군과 개발 곡군 중복')
        return keep, z['md'][keep], families[keep], z['Y'][keep]


def evaluate(prepared, nested, source):
    manifest = json.loads((nested/'manifest.json').read_text())
    provenance = nested.parent/'provenance.json'
    if (manifest['signature'] != SIGNATURE or digest(provenance) != SIGNATURE or
            digest(prepared) != json.loads(provenance.read_text())['inputs']['s_inputs.npz']):
        raise ValueError('S 입력·소스 버전 불일치')
    extraction_path = source/'manifest.json'
    extraction = json.loads(extraction_path.read_text())
    if extraction['fingerprints']['scope'] != 'development' or extraction['fingerprints']['data'] != digest(prepared):
        raise ValueError('원본 복구 범위 또는 입력 판본 불일치')
    for name in ('full.tsv', 'heads.tsv', 'status.tsv'):
        if digest(source/name) != extraction['outputs'][name]:
            raise ValueError(f'{name} 원본 추출 서명 불일치')
    keep, md, families, y = load_scope(prepared)
    x, kinds = features(source, md)
    report = dict(protocol_sha256=digest(HERE/'protocol.md'), runner_sha256=digest(Path(__file__)),
                  input_sha256={p.name:digest(p) for p in [prepared,nested/'manifest.json',
                                  *[source/f for f in ('full.tsv','heads.tsv','status.tsv')]]},
                  charts=len(md), families=len(set(families)), scope={k:int(sum(kinds == k)) for k in CATEGORIES},
                  independent_external_charts=0, new_hyperparameter_searches=0, actual_fits=0, partitions={})
    report['extraction_manifest_sha256'] = digest(extraction_path)
    for part in ('select','confirm'):
        hits = np.zeros(len(md), dtype=int)
        predictions = np.full((len(md), len(MODELS), 2), np.nan)
        fold_info = {}
        for i in range(4):
            tag = f'{part}{i}'
            path = nested/(tag+'.npz')
            if digest(path) != manifest['splits'][tag]['sha256']:
                raise ValueError(f'{tag} SHA 불일치')
            with np.load(path, allow_pickle=False) as z:
                a,b,base = z['train'], z['val'], z['base']
            if np.any(a & b) or not np.array_equal(a|b,keep) or not np.isnan(base[~keep]).all():
                raise ValueError('중첩 훈련·평가 범위 불일치')
            tr, va, base = a[keep], b[keep], base[keep]
            if set(families[tr]) & set(families[va]) or not np.isfinite(base).all():
                raise ValueError('S 기준 분할 오염/불완전')
            hits[va] += 1
            predictions[va,0,:] = base[va]
            folds = {}
            for j, model in enumerate(MODELS[1:], 1):
                design = x[:,:,0] if model == 'duration' else x.reshape(len(x), -1)
                available = np.any(design != 0, axis=1)
                inputs = design[tr]
                for g,lamp in enumerate(LAMPS[:2]):
                    beta, info = fit(inputs, y[tr,g]-base[tr,g], families[tr])
                    added = design[va] @ beta
                    out = base[va,g].copy()
                    active = available[va]
                    out[active] += added[active]
                    predictions[va,j,g] = out
                    if not np.array_equal(out[~active], base[va,g][~active]):
                        raise ValueError('새 정보가 없는 차분의 S 변경')
                    score = available & va & np.isfinite(y[:,g])
                    info.update(outer_active_charts=int(score.sum()), outer_active_families=len(set(families[score])))
                    folds[f'{model}_{lamp}'] = info
                    report['actual_fits'] += info['fit']
            fold_info[tag] = folds
        if not (hits == 1).all() or not np.isfinite(predictions).all():
            raise ValueError('검증군 중복/누락')
        metrics = summary(y, predictions, families, kinds)
        rules = {}
        for lamp in LAMPS:
            values = metrics[lamp]['all']['models']
            rules[lamp+'_mae_improved'] = values['full']['sum_abs_cents'] < values['S']['sum_abs_cents']
            if lamp != 'gap':
                rules[lamp+'_strict_preserved'] = values['full']['strict_hits'] >= values['S']['strict_hits']
        report['partitions'][part] = dict(folds=fold_info, metrics=metrics, submission_rules=rules)
    report['eligible_for_external'] = all(all(p['submission_rules'].values()) for p in report['partitions'].values())
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('prepared', 'nested', 'source', 'output'):
        ap.add_argument(name, type=Path)
    args = ap.parse_args()
    out = evaluate(args.prepared, args.nested, args.source)
    payload = (json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode()
    if args.output.exists():
        if args.output.read_bytes() != payload:
            raise ValueError('기존 결과와 다릅니다. 새 경로를 지정하십시오')
    else:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as f:
            f.write(payload)
        Path(f.name).replace(args.output)
    print('개발 차분', out['charts'], '실제 적합', out['actual_fits'], '외부 자격', out['eligible_for_external'])


if __name__ == '__main__':
    main()
