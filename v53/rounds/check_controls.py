"""Reuse both S control suites, writing only this version's results."""
from common import HERE,Path,sys
import layout_controls,gauge_controls
if __name__=='__main__':
    controls={'layout':layout_controls,'total':gauge_controls}
    module=controls[sys.argv[1]]
    module.HERE=HERE
    module.main(Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve())
