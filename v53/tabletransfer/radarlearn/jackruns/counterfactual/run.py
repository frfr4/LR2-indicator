"""동결한 48원곡의 대칭 편집 결과를 원본별로 원자 저장·재개한다."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def main(work,reverse=False):
    manifest=work/'windows.json';source=json.loads(manifest.read_bytes())
    sig=hashlib.sha256((sha(manifest)+sha(work/'probe')).encode()).hexdigest()
    output=work/'scores'/sig;output.mkdir(parents=True,exist_ok=True)
    charts=source['selected'][::-1] if reverse else source['selected']
    for i,r in enumerate(charts):
        path=Path(r['path']);dst=output/(r['md5']+'.tsv')
        if sha(path)!=r['sha256']:raise ValueError('원본 변경')
        if dst.exists():lines=dst.read_text()
        else:
            lines=subprocess.check_output([work/'probe',path,*[str(r[k]) for k in ('row','a','b')]],text=True)
        vals=[line.split('\t') for line in lines.splitlines()]
        if len(vals)!=42 or len({tuple(v[:4]) for v in vals})!=42 or any(v[0]!=r['md5'] or len(v)!=10 for v in vals):
            raise ValueError('검산 누락')
        if not dst.exists():
            with tempfile.NamedTemporaryFile('w',dir=output,delete=False) as f:
                f.write(lines);tmp=Path(f.name)
            tmp.replace(dst)
        print(f'{i+1}/{len(source["selected"])}',flush=True)
    print(sig)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('work',type=Path)
    p.add_argument('--reverse',action='store_true',help='다른 작업자가 앞쪽에서 진행 중일 때 뒤에서 체크포인트를 채운다')
    args=p.parse_args();main(args.work,args.reverse)
