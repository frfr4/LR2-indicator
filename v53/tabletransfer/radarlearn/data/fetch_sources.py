"""표의 공식 헤더가 가리키는 데이터를 비공개 공간에 체크섬과 함께 복구한다."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request,urlopen

HEADERS={
    "khibine":("https://khibine.tobiiro.jp/header.json","a4ca06e833a25bab51fe5d13922dfe3ed50aab7570adc2410b3d772cdf797886"),
    "normal2":("https://bmsnormal2.syuriken.jp/js/header.json","c22fda6e634256b5e734d4be07df1683219f485e58d1c724995187718faeebef"),
    "gachi":("https://akaza2nd.github.io/zetsu/header.json","8c0b086c855af0bf36586ffeef4b6ff8658023f8220a8d67de394830c80a1e41"),
}


def get(url):
    with urlopen(Request(url,headers={"User-Agent":"OpenLR2 chart research (public difficulty tables)"}),timeout=30) as response:
        return response.read()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    out=p.parse_args().private.resolve()/"radarlearn-20261204/data/sources"
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    for key,(url,expected) in HEADERS.items():
        path=out/(key+".json")
        if path.is_file():
            body=path.read_bytes()
        else:
            head=get(url)
            entry=json.loads(head.decode("utf-8-sig"))["data_url"]
            body=get(urljoin(url,entry))
        if hashlib.sha256(body).hexdigest()!=expected:
            raise ValueError(f"동결 스냅샷과 다릅니다. 보존본을 복원하세요 {key}")
        if not path.exists():
            with path.open("xb") as f:f.write(body)
        print(key,len(json.loads(body.decode("utf-8-sig"))),expected)


if __name__=="__main__":main()
