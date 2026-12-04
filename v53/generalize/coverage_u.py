"""Compute strict user tolerances in integer hundredths, including empty reference bands."""
import csv
import gzip
import io
from decimal import Decimal

from audit_u import HERE, OUT, read


def cents(raw):
    x = 100*Decimal(raw)
    assert x == int(x)
    return int(x)


def report():
    with gzip.open(HERE.parent / 'cadence/results/all.tsv.gz', 'rt', encoding='utf-8') as f:
        oj = {r['md5']: float(r['oj'] or -1) for r in csv.DictReader(f, delimiter='\t')}
    rows = read('lamps.tsv.gz')
    assert set(oj) == {r['md5'] for r in rows}
    stream = io.StringIO()
    write = csv.writer(stream, delimiter='\t', lineterminator='\n').writerow
    write(['lamp', 'subset', 'clocks_in_oj_tier', 'held_in_oj_tier', 'held_rated',
           'strict_eligible', 'S_mae', 'U_mae', 'S_strict', 'U_strict'])
    for lamp in ('easy', 'hard'):
        ref = 'reference_'+lamp
        def record(label, selected, counts=('NA', 'NA')):
            eligible = [r for r in selected if cents(r[ref]) <= 2800]
            errors, matches = [], []
            for model in ['S', 'U']:
                def err(r):
                    return abs(cents(r[model+'_'+lamp]) - cents(r[ref]))
                errors.append(round(sum(map(err, selected))/(100*len(selected)), 5) if selected else 'NA')
                matches.append(sum(err(r) < (30 if cents(r[ref]) < 2500 else 20) for r in eligible)
                               if eligible else 'NA')
            write([lamp, label, *counts, len(selected), len(eligible), *errors, *matches])
        held = [r for r in rows if r['development'] == '0' and r[ref] != 'NA']
        for name, test in [('all', lambda x: True), ('below1', lambda x: x < 100),
                           ('1to3', lambda x: 100 <= x < 400), ('4to14', lambda x: 400 <= x < 1500),
                           ('15to23', lambda x: 1500 <= x < 2400), ('24plus', lambda x: x >= 2400),
                           ('below25', lambda x: x < 2500), ('25to28', lambda x: 2500 <= x <= 2800),
                           ('above26', lambda x: x > 2600), ('above28', lambda x: x > 2800)]:
            record(name, [r for r in held if test(cents(r[ref]))])
        for level in (6, 7, 8):
            group = [r for r in rows if oj[r['md5']] == level]
            outside = [r for r in group if r['development'] == '0']
            record(f'OJ{level}', [r for r in outside if r[ref] != 'NA'], (len(group), len(outside)))
    return stream.getvalue()


if __name__ == '__main__':
    (OUT / 'coverage.tsv').write_text(report(), encoding='utf-8', newline='')
