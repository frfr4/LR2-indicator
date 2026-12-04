"""Install only the U research calculator into a disposable v53S source tree."""
import gzip
import hashlib
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'fingering'))
from install_s import cache_table as parent_cache

HEADERS = ['weights_u.hpp', 'centers_u_easy.hpp.gz', 'centers_u_hard.hpp.gz', 'gauge_u.hpp']


def source(name):
    data = (HERE / name).read_bytes()
    if name.endswith('.gz'):
        data = gzip.decompress(data)
    return data.replace(b'\r\n', b'\n')


def fingerprint():
    h = hashlib.sha256(parent_cache().encode())
    for name in [*HEADERS, 'native.patch', 'install_u.py']:
        h.update(source(name))
    return h.hexdigest()[:16]


def cache_table():
    return 'radar_v53u_' + fingerprint() + '_chart'


def install(root):
    if parent_cache() != 'radar_v53s_11f9f99114b3356a_chart':
        raise ValueError('Unexpected parent calculator')
    headers = root / 'LR2/chart_radar'
    if parent_cache() not in (headers / 'catalog.hpp').read_text() or (headers / 'gauge_u.hpp').exists():
        raise ValueError('Start from an unmodified S source tree')
    patch = source('native.patch').replace(b'v53u_SOURCE', b'v53u_' + fingerprint().encode())
    for line in patch.decode().splitlines():
        if line.startswith('--- a/'):
            path = root / line[6:]
            data = path.read_bytes()
            if b'\r\n' in data:
                path.write_bytes(data.replace(b'\r\n', b'\n'))
    for options in (['--check'], []):
        subprocess.run(['git', 'apply', *options, '--ignore-space-change', '-'],
                       cwd=root, input=patch, check=True)
    for name in HEADERS:
        (headers / name.removesuffix('.gz')).write_bytes(source(name))
    print('Installed', cache_table())


if __name__ == '__main__':
    install(Path(sys.argv[1]).resolve())
