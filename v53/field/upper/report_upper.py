"""Reuse the versioned catalog comparison against the frozen field results."""
import sys
from upper_l import OUT, create, display
from report_unit import report

if __name__=="__main__":
    report(*sys.argv[1:],out=OUT,version="L2",build=create,display=display)
