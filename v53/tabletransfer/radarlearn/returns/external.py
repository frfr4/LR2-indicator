"""라벨이 없는 MD5/원본 경로 명세로 동결 S+returns를 평가하며 입력·출력 지문을 남긴다."""
import argparse
import hashlib
import subprocess
from pathlib import Path
from extract import rows,sha,write,AXES

def infer(work,manifest):
    inventory=rows(manifest)
    if len(inventory)!=len({r['md5'] for r in inventory}):raise ValueError('중복 MD5')
    source=[]
    for r in inventory:
        p=Path(r['bms']);data=p.read_bytes()
        if p.stem!=r['md5'] or hashlib.md5(data).hexdigest()!=r['md5']:raise ValueError('외부 원본 불일치')
        source.append(str(p)+'\n')
    raw=subprocess.check_output([work/'external',work/'weights.txt'],input=''.join(source),text=True)
    output=work/'external-predictions.partial'
    output.write_text(raw)
    result=rows(output)
    if list(result[0])!=['md5',*AXES] or [r['md5'] for r in inventory]!=[r['md5'] for r in result]:
        raise ValueError('외부 예측 행 유실')
    output=output.replace(work/'external-predictions.tsv')
    write(work/'external-manifest.json',dict(charts=len(result),inputs=sha(manifest),source=sha(Path(__file__)),
        exe=sha(work/'external'),weights=sha(work/'weights.txt'),predictions=sha(output)))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('work',type=Path);p.add_argument('manifest',type=Path);a=p.parse_args()
    infer(a.work,a.manifest)
