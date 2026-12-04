"""Apply the seven existing S vs T checks unchanged, using the U catalog."""
import numpy as np
from engine import ROOT, load, redirect, save, dump
from evaluate_t import tables, report, players
from unrated import evaluate
from decision import compare
import audit_u as audit


def main():
    redirect(ROOT)
    audit.selection()
    d = load()
    assert not set(d['family'][d['dev']]) & set(d['family'][~d['dev']])
    s, u = tables(d, ROOT / 'charts-v53u.tsv.gz')
    effort = d['hand'][:, :, :, 1, 8]
    spread = (np.ptp(effort, axis=1) / effort.mean(1)).mean(1)
    report(d, s, u, spread, 'U', save)
    players(d, s, u, spread, 'U', save)
    evaluate(d, s, u, 'U', save)
    decision = compare(ROOT, 'U')
    dump(ROOT / 'decision.json', decision)
    print(decision)


if __name__ == '__main__':
    main()
