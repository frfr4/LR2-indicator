"""Check independent C++/Python values, then change only timed-source gauge columns."""
import gzip
import hashlib
import numpy as np

import audit_u as audit
from engine import ROOT, S, read_table, load, atomic, dump
from install_u import cache_table


def cents(x):
    # std::round for positive and negative values.
    return np.copysign(np.floor(np.abs(x)*100 + .5), x).astype(np.int64)


def main():
    d = load()
    for path in ('native_u.tsv', 'u_lamps.tsv'):
        assert np.array_equal(np.loadtxt(path, dtype=str, usecols=0), d['md'])
    full = np.loadtxt('native_u.tsv', usecols=range(1, 19))
    python = np.loadtxt('u_lamps.tsv', usecols=range(1, 5))
    assert np.isfinite(full).all() and np.isfinite(python).all()
    z, prior = full[:, :2], full[:, 2:4]
    assert np.array_equal(cents(prior), cents(d['R']))
    assert np.array_equal(full[:, 4:12], d['radar'])
    speed = full[:, 12:].reshape(-1, 3, 2)
    assert (np.diff(speed, axis=1) >= 0).all()
    assert np.array_equal(cents(speed[:, 1]), cents(d['radar'][:, 3:5]))
    share = audit.selection()['weights'][3]
    exact, packed = [(1.-share)*a + share*prior for a in np.split(python, 2, axis=1)]
    delta = float(np.max(abs(z - packed)))
    packing = float(np.max(abs(z - exact)))
    print('Native vs packed / uncompressed Python:', delta, packing)
    assert delta < 1e-7 and packing < 1e-5
    assert np.array_equal(cents(z), cents(packed)) and np.array_equal(cents(z), cents(exact))
    source = read_table(S / 'results/charts-v53s.tsv.gz')
    assert np.array_equal(source[d['T'], 0], d['md'])
    assert np.array_equal(source[d['T'], 1:9].astype(float), d['radar'])
    updated = source.tolist()
    for i, pair in zip(np.flatnonzero(d['T']), cents(z), strict=True):
        updated[i][12:14] = [f'{x/100:.2f}' for x in pair[::-1]]
    data = ''.join('\t'.join(row)+'\n' for row in updated).encode()
    atomic(ROOT / 'charts-v53u.tsv.gz', gzip.compress(data, mtime=0))
    dump(ROOT / 'native.json', dict(charts=len(source), clocks=len(z), cache=cache_table(),
        catalog_sha256=hashlib.sha256(data).hexdigest(), native_vs_packed_max=delta,
        native_vs_original_max=packing, display_differences=int(np.sum(cents(z) != cents(exact))),
        speed_pairs=2*len(speed), speed_reversals=int((np.diff(speed, axis=1) < 0).sum())))


if __name__ == '__main__':
    main()
