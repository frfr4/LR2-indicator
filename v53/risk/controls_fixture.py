"""Small valid BMS fixtures with controlled lane sequences and note ends."""
import importlib.util
import sys
from pathlib import Path

def fixture():
    path=Path(__file__).resolve().parents[1]/"human/controls.py"
    if str(path.parent) not in sys.path:sys.path.append(str(path.parent))
    spec=importlib.util.spec_from_file_location("motion_fixtures",path)
    controls=importlib.util.module_from_spec(spec);spec.loader.exec_module(controls)
    body=controls.body
    one=[1,2,4,2];both=[1,16,2,16]
    regular=body(both,[12])
    def release(end):
        # Identical LN starts and following taps, only the time available after release changes.
        text=body([2,4],[12],n=320)
        for bar in range(1,20):
            ln=["00"]*192;ln[0]=ln[end]="01"
            tap=["00"]*192;tap[96]="01"
            text+=(f"#{bar:03}51:"+"".join(ln)+"\n"+f"#{bar:03}11:"+"".join(tap)+"\n").encode()
        return text+b"#LNTYPE 1\n"
    return dict(one_hand=body(one,[12]),alternating=regular,jack=body([1],[12]),
                mirror=body(one,[12],reverse=True),scratch=body([v|128 for v in both],[12]),
                low_total=regular.replace(b"#TOTAL 400",b"#TOTAL 90"),high_total=regular.replace(b"#TOTAL 400",b"#TOTAL 600"),
                short_release=release(92),long_release=release(48),
                stream=body([1,2,4,8,16,32,64],[12]),stagger=body([1,2,4,8,16,32,64],[4,20]),
                fixed=body([3],[12]),changing=body([3,5,3,9],[12]),fast_jack=body([1],[8]))
