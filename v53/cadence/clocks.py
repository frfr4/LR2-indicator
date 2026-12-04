"""Pipe existing licensed project observations to a native replay reader."""
from prepare_p import Study
from replay_n import inputs_n
from timeline_k import inputs
import sys
if __name__=='__main__':
    d=Study()
    sys.stdout.writelines(inputs(d,inputs_n(d)))
