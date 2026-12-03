"""Replace the sparse final interval by a monotone soft continuation."""
from pathlib import Path
import sys

import numpy as np

TOP=Path(__file__).resolve().parent
sys.path.insert(0,str(TOP.parent/"ruler"))
from ruler_l import Study, PRIMARY, learn, load, LOW, HIGH
from catalog_unit import create as table
from cohort_l import write, panels, select, blind, timed, NAMES

OUT=TOP/"results"


def smooth(x):
    t=np.clip(x,0.,1.)
    return t*t*(3.-2.*t)


def display(x,model,start=750.,width=75.):
    shift=smooth((x-LOW)/(HIGH-LOW))*smooth((800.-x)/100.)*np.interp(x,*model)
    return np.minimum(start,x)+width*np.log1p(np.maximum(0.,x-start)/width)+shift


def create(d):
    return table(d,display,OUT,"v53l2")


if __name__=="__main__":
    print(create(Study())[1])
