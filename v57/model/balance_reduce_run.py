"""Run frozen R5 with the unchanged user-directed balance evaluator."""
import argparse
from pathlib import Path
import balance_run
from balance_reduce import fit

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("metadata",type=Path);p.add_argument("repo",type=Path)
    p.add_argument("round");p.add_argument("lock",type=Path)
    # Explicit estimator injection; the input, OOF and acceptance paths remain
    # the exact previously reviewed balance_run implementation.
    balance_run.fit=fit
    balance_run.main(p.parse_args())
