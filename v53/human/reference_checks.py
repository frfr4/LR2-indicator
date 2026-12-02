"""Check the empirical pressure scale against matched movements and direct native inputs."""
import argparse
import json
from pathlib import Path

import numpy as np

from controls import measured_cases
from demand import GROUPS, actions
from profile import new_chart, reference_for
from reference import GRADES, pressures
from study import Cohort


def run(args):
    names, motion = measured_cases(args.headers.resolve())
    labels, groups, keyboard, platter = actions(motion)
    ix = dict(zip(names,range(len(names))))
    c = Cohort()
    keys = {md:i for i,md in enumerate(c.keys)}
    if len(args.bms) == 0:
        raise ValueError("at least one preserved real chart is required")
    compared = set()
    for path in args.bms:
        ids, direct = new_chart(path, args.exporter)
        md = ids[0]
        if md in compared or md not in keys:
            raise ValueError("duplicate or unknown external MD5 "+md)
        np.testing.assert_allclose(direct[0],c.motion[keys[md]],rtol=1e-8,atol=1e-8)
        compared.add(md)

    result = {"real_charts_checked":sorted(compared), "controls":{}}
    for gauge in ("hard","easy"):
        for device,raw in (("keyboard",keyboard),("platter",platter)):
            history = {}
            for grade in GRADES:
                r = reference_for(args.reference,labels,gauge,device,grade)
                score,_ = pressures(raw,groups,r)
                def action(name,g):return score[ix[name],GROUPS.index(g)]
                checks = {
                    "alternation_increases_distributed_NOTES":action("stream","NOTES")>action("jack","NOTES"),
                    "same_key_increases_JACK":action("jack","JACK")>action("stream","JACK"),
                    "faster_jack_increases_JACK":action("fast_jack","JACK")>action("jack","JACK"),
                    "grip_change_increases_CHORD":action("changing","CHORD")>action("fixed","CHORD"),
                    "stagger_increases_DELAY":action("stagger","DELAY")>action("stream","DELAY"),
                    "rest_reduces_STAMINA":action("rested","STAMINA")<action("stream","STAMINA"),
                    "scratch_increases_SCRATCH":action("scratch","SCRATCH")>action("stream","SCRATCH"),
                    "scratch_preserves_key_axes":np.allclose(np.delete(score[ix["scratch"]],GROUPS.index("SCRATCH")),
                                                             np.delete(score[ix["stream"]],GROUPS.index("SCRATCH"))),
                    "mirror_preserves_demands":np.allclose(score[ix["mirror"]],score[ix["changing"]])}
                for name,ok in checks.items():
                    history.setdefault(name,[]).append(bool(ok))
            result["controls"][gauge+"_"+device] = {name:dict(passed=sum(v), tested=len(v),
                failed_grades=GRADES[~np.array(v)].tolist()) for name,v in history.items()}
    args.out.write_text(json.dumps(result,indent=2)+"\n")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("headers","exporter","reference","out"):
        p.add_argument(name,type=Path)
    p.add_argument("bms",nargs="+",type=Path)
    run(p.parse_args())
