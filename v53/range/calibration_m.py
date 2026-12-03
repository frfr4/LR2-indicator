"""Rebuild the 479-chart action references and replay archived timing inputs."""
import csv
import gzip
from pathlib import Path
import sys
import numpy as np

from cache_m import HERE
from upper_l import TOP, Study, PRIMARY, NAMES, write
from clock_l import clocks
from timeline_k import decode, measure
from price_k import development
from evaluate_g import reference

OUT=HERE/"results"


def original(d):
    with gzip.open(TOP/"results/charts-v53l2.tsv.gz","rt") as f:
        rows=[s.split() for s in f]
    assert [r[0] for r in rows]==d.keys and len(rows)==6238
    return rows


def extra(d,rows):
    return {row[0] for i,row in enumerate(rows)
            if row[-1]=="summary" and (d.stats[i]["oj"] or float(row[12])>=27)}


def source(d,rows):
    expected=extra(d,rows)
    events=clocks(d)
    for part in sorted((HERE/"events").glob("*.tsv.gz")):
        with gzip.open(part,"rt") as f:
            for line in f:
                md,clock=decode(line)
                expected.remove(md)
                assert md not in events
                events[md]=clock
    assert not expected and len(events)==2755
    return events


def load(d,path):
    rows={}
    with Path(path).open() as f:
        for line in f:
            md,*values=line.split()
            assert md not in rows
            rows[md]=values
    ids=sorted(d.index[md] for md in rows)
    return np.asarray(ids),np.asarray([rows[d.keys[i]] for i in ids],float).reshape(len(ids),6,9)


def header(d,ids,x):
    with (TOP/"results/support.tsv").open() as f:
        support=[r["md5"] for r in csv.DictReader(f,delimiter="\t")]
    auxiliary=np.isin(d.keys,support)
    dev=development(d)|auxiliary
    assert dev.sum()==479 and dev[ids].sum()==479 and auxiliary.sum()==11
    y=d.ruler.copy()
    y[auxiliary]=reference(d.hard[auxiliary])
    sample=x[dev[ids]]
    def line(vals):
        return ",".join(format(v,'.8f') for v in vals)
    scale=(sample[:,:,2].max(),sample[:,:,3].max(),sample[:,5,4].max(),y[dev].max())
    rates=sample[:,:,5:8].max(0)
    assert rates.min()>0.
    return ("""#pragma once
// calibration_m.py. Keyboard and wrist references from the 479 L.2 development charts.
namespace chart_radar::v53::range_m::anchor {
inline constexpr double motor=%.8f, pressure=%.8f, wrist=%.8f, points=%.8f;
inline constexpr double rate[6][3]={
"""%scale+"".join("    {"+line(row)+"},\n" for row in rates)+"};\n}\n")


if __name__=="__main__":
    d=Study()
    rows=original(d)
    ids,x=measure(d,Path(sys.argv[1]),source(d,rows))
    assert x.shape==(2755,6,9)
    assert header(d,ids,x)==(HERE/"anchors_m.hpp").read_text()
    if len(sys.argv)>2:
        original_ids,direct=load(d,sys.argv[2])
        np.testing.assert_array_equal(ids,original_ids)
        np.testing.assert_array_equal(x[:,:,:2],direct[:,:,:2])
        np.testing.assert_allclose(x[:,:,2:],direct[:,:,2:],atol=1.e-6,rtol=1.e-7)
    np.savez(sys.argv[3] if len(sys.argv)>3 else "range-m.npz",ids=ids,x=x)
    print(len(ids),"clock replays and anchor reconstruction passed")
