"""Refit the preselected U15_00 on development families only. Export chart-only weights."""
import gzip
import io
from pathlib import Path
import numpy as np

import audit_u as audit
from joint import inputs
from engine import BASE, Trial, load, init, fit, infer, predict, atomic
from training import emit


def encode(model, name):
    mean, scale, centers, alpha, cost = model
    assert centers.shape[1] == 193 and (cost >= 0).all()
    step = np.max(np.abs(centers), axis=0) / 1e9
    step[step == 0] = 1.
    q = np.rint(centers / step)
    assert abs(q).max() <= 1e9
    q = q.astype(np.int32)
    out = io.StringIO()
    out.write('#pragma once\n#include <cstdint>\n')
    out.write('namespace chart_radar::v53::player_u::weights::' + name + ' {\n')
    for key, value in [('mean', mean), ('scale', scale), ('quantum', step),
                       ('alpha', alpha), ('cost', cost)]:
        emit(out, key, value)
    out.write('inline constexpr std::int32_t center[][193]={\n')
    for row in q:
        out.write('{' + ','.join(map(str, row)) + '},\n')
    out.write('};\n}\n')
    return (mean, scale, q*step, alpha, cost), out.getvalue().encode()


def train(d, choice):
    # The same masking and transformation as the joint family search.
    train_mask = d['dev']
    assert train_mask.sum() == 2027 and len(train_mask) == 2835
    assert not set(d['family'][train_mask]) & set(d['family'][~train_mask])
    features = inputs(d, init(d), choice)
    assert np.isnan(d['Y'][~train_mask]).all()
    spec = Trial(**choice['params'])
    weights = choice['weights']
    raw, packed, headers = [], [], {}
    with np.load('s_aux_-1.npz', allow_pickle=False) as aux:
        for j, name in enumerate(['easy', 'hard']):
            assert not np.isfinite(aux[name][~train_mask, 0]).any()
            model = fit(d, j, spec, features[j], train_mask, aux[name])
            compact, header = encode(model, name)
            headers[f'centers_u_{name}.hpp.gz'] = gzip.compress(header, mtime=0)
            print(name, 'centers', model[2].shape, 'cost', model[4].round(6).tolist())
            for dest, params in [(raw, model), (packed, compact)]:
                dest.append(infer(features[j][0], d['F'][j], params, spec))
    out = io.StringIO()
    out.write('#pragma once\n#include "centers_u_easy.hpp"\n#include "centers_u_hard.hpp"\n')
    out.write('namespace chart_radar::v53::player_u::weights {\n')
    emit(out, 'blend', weights)
    for key in ['gamma', 'linear', 'rational', 'early', 'late', 'device']:
        value = choice[key] if key in choice else getattr(spec, key)
        out.write(f'inline constexpr double {key}={value:.17g};\n')
    out.write('}\n')
    headers['weights_u.hpp'] = out.getvalue().encode()
    exact, native = [predict(values, d['m'], *weights[:3]) for values in (raw, packed)]
    assert np.isfinite(native).all() and np.max(abs(exact-native)) < 1e-5
    return exact, native, headers


def main():
    choice = audit.selection()
    assert not any(audit.load_json(n + '_final.json')['qualified'] for n in ('direct', 'lamp', 'axis'))
    d = load()
    exact, native, headers = train(d, choice)
    # Verify the complete exported model is independent of the excluded labels.
    poisoned = load()
    poisoned['Y'][~poisoned['dev']] = [123., -456.]
    e2, n2, h2 = train(poisoned, choice)
    assert h2 == headers and np.array_equal(n2, native) and np.array_equal(e2, exact)
    for path, data in headers.items():
        atomic(BASE / path, data)
    with Path('u_lamps.tsv').open('w') as f:
        for key, a, b in zip(d['md'], exact, native, strict=True):
            print(key, *a, *b, sep='\t', file=f)
    print('Held labels cannot change fitted weights. Max packing error:', abs(exact-native).max())


if __name__ == '__main__':
    main()
