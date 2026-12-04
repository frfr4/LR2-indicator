"""Apply R on top of Q. No network, workflow, packaging, or Windows build."""
import hashlib,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'tempo'))
from install_q import cache_table as parent_cache
HEADERS=['load_r.hpp','axis_weights.hpp','axis_r.hpp','gauge_r.hpp','weights_r.hpp']
def fingerprint():
    h=hashlib.sha256(parent_cache().encode())
    for name in [*HEADERS,'native.patch','install_r.py']:
        h.update((HERE/name).read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()[:16]
def cache_table():
    return 'radar_v53r_'+fingerprint()+'_chart'
def install(root):
    assert parent_cache()=='radar_v53q_dd311408164fe7bd_chart'
    patch=(HERE/'native.patch').read_bytes().replace(b'\r\n',b'\n').replace(b'v53r_SOURCE',b'v53r_'+fingerprint().encode())
    for line in patch.decode().splitlines():
        if line.startswith('--- a/'):
            file=root/line[6:]
            file.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
    for opts in (['--check'],[]):
        subprocess.run(['git','apply',*opts,'--ignore-space-change','-'],cwd=root,input=patch,check=True)
    for name in HEADERS:shutil.copyfile(HERE/name,root/'LR2/chart_radar'/name)
if __name__=='__main__':install(Path(sys.argv[1]).resolve())
