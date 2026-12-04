"""Apply T on top of S. No network, workflow, packaging, or Windows build."""
import hashlib,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'fingering'))
from install_s import cache_table as parent_cache
HEADERS=['weights_t.hpp','centers_t_easy.hpp','centers_t_hard.hpp','gauge_t.hpp']
def fingerprint():
    h=hashlib.sha256(parent_cache().encode())
    for name in [*HEADERS,'native.patch','install_t.py']:
        h.update((HERE/name).read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()[:16]
def cache_table():
    return 'radar_v53t_'+fingerprint()+'_chart'
def install(root):
    assert parent_cache()=='radar_v53s_11f9f99114b3356a_chart'
    patch=(HERE/'native.patch').read_bytes().replace(b'\r\n',b'\n').replace(b'v53t_SOURCE',b'v53t_'+fingerprint().encode())
    for line in patch.decode().splitlines():
        if line.startswith('--- a/'):
            file=root/line[6:]
            file.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
    for opts in (['--check'],[]):
        subprocess.run(['git','apply',*opts,'--ignore-space-change','-'],cwd=root,input=patch,check=True)
    for name in HEADERS:shutil.copyfile(HERE/name,root/'LR2/chart_radar'/name)
if __name__=='__main__':install(Path(sys.argv[1]).resolve())
