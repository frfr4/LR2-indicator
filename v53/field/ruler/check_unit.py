"""Exercise the L.1 game loader and previous movement regression cases."""
from pathlib import Path
import argparse
from ruler_l import ROOT
from cache_unit import cache_table
from check_l import ablation, catalog, controls_f, phrases

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("direct",type=Path)
    p.add_argument("--pairs",type=Path)
    p.add_argument("--game",type=Path,nargs=2)
    p.add_argument("--workers",type=int,default=1)
    args=p.parse_args()
    controls_f.HERE=phrases.HERE=ROOT
    controls_f.synthetic(args.direct)
    phrases.check(args.direct)
    if args.pairs:
        ablation(args.pairs,ROOT)
    if args.game:
        catalog(*args.game,ROOT,"v53l1",cache_table(),args.workers)
