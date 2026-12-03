"""Native action contrasts, append-only controls and acceleration."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'range'))
import check_m
if __name__=='__main__':
    exe=Path(sys.argv[1]).resolve()
    check_m.HERE=check_m.controls_f.HERE=check_m.phrases.HERE=HERE
    check_m.controls_f.synthetic(exe)
    check_m.phrases.check(exe)
    check_m.acceleration(exe)
