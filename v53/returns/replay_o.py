"""Run either 5-pass native executable. The header and motion data are common."""
from baseline_o import ROOT
from stress_n import replay,Study,Path,sys,np
if __name__=='__main__':
    ids,v=replay(Study(),Path(sys.argv[1]).resolve(),width=6)
    assert v.shape==(2835,5,6)
    np.savez(sys.argv[2],ids=ids,v=v)
    print(len(ids),'charts at original, mirrored, keyboard only, 98% and 102%')
