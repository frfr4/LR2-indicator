"""confirm EASY의 고난도 오차 증가가 어느 물리 입력에서 발생했는지 동결 결과를 대조한다."""
import argparse
import json
from pathlib import Path

import numpy as np

from run import HERE, METRICS, cents, digest, features, fit, load_scope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('prepared','nested','snapshot','output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    fixed = json.loads((HERE/'result.json').read_text())
    if digest(args.prepared) != fixed['input_sha256']['s_inputs.npz'] or digest(args.snapshot/'manifest.json') != fixed['extraction_manifest_sha256']:
        raise ValueError('동결 실험의 진단용 입력이 다릅니다')
    for name in ('full.tsv','heads.tsv','status.tsv'):
        if digest(args.snapshot/name) != fixed['input_sha256'][name]:
            raise ValueError('원본 특징 지문 불일치')
    keep, md, families, y = load_scope(args.prepared)
    x = features(args.snapshot, md)[0].reshape(len(md), 20)
    manifest = json.loads((args.nested/'manifest.json').read_text())
    new = np.zeros(len(md))
    old = np.zeros(len(md))
    train_sets = {}
    for i in range(4):
        tag = f'confirm{i}'
        path = args.nested/(tag+'.npz')
        if digest(path) != manifest['splits'][tag]['sha256']:
            raise ValueError('고정 S 분할 지문 불일치')
        with np.load(path, allow_pickle=False) as z:
            tr,va,base = z['train'][keep],z['val'][keep],z['base'][keep,0]
        beta,_ = fit(x[tr], y[tr,0]-base[tr], families[tr])
        old[va],new[va] = base[va], base[va] + x[va]@beta
        tr &= np.isfinite(y[:,0]) & np.any(x != 0, axis=1)
        train_sets[tag] = (tr,va,beta)
    a = np.abs(cents(new) - cents(y[:,0]))
    b = np.abs(cents(old) - cents(y[:,0]))
    frozen = fixed['partitions']['confirm']['metrics']['EASY']['all']['models']
    for e,model in ((a,'full'),(b,'S')):
        assert np.nansum(e) == frozen[model]['sum_abs_cents']
    worst = int(np.nanargmax(a))
    tr, va, beta = next(item for item in train_sets.values() if item[1][worst])
    contribution = (x[worst] * beta).reshape(2,10).sum(axis=0)
    metrics = []
    for i in np.argsort(-np.abs(contribution))[:3]:
        ratios = []
        for k in (int(i), int(i)+10):
            upper = x[tr,k].max()
            ratios.append(round(float(x[worst,k]/upper), 5) if upper > 0 else None)
        metrics.append(dict(feature=METRICS[i], signed_adjustment=round(float(contribution[i]), 5),
                            feature_multiple_of_training_max_per_device=ratios))
    same = families == families[worst]
    visible = same & np.isfinite(y[:,0])
    rest = (~same) & np.isfinite(y[:,0])
    data = dict(scope='confirm EASY 전체 모델 사후 실패 진단', repeat_fits=4,
                newly_tested_models=0, worst_family_public_charts=int(visible.sum()),
                public_band='25~28' if 25<=y[worst,0]<=28 else '그 외',
                worst_chart_S_error=float(b[worst]/100), worst_chart_full_error=float(a[worst]/100),
                worst_chart_signed_adjustment=round(float(new[worst]-old[worst]), 5),
                worst_chart_top_contributors=metrics,
                all_families_error_sum_change=round(float(np.nansum(a-b)/100), 5),
                worst_family_error_sum_change=round(float(np.nansum((a-b)[same])/100), 5),
                remaining_families_error_sum_change=round(float((a-b)[rest].sum()/100), 5),
                train_active_charts=int(tr.sum()), train_active_families=len(set(families[tr])))
    payload = json.dumps(data, ensure_ascii=False, indent=2)+'\n'
    if args.output.exists() and args.output.read_text() != payload:
        raise ValueError('기존 결과와 다릅니다. 새 경로를 지정하세요')
    args.output.write_text(payload)


if __name__ == '__main__':
    main()
