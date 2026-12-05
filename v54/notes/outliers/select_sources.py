"""Select post-hoc regression fixtures and restore exact public BMS originals.

Selection depends on the completed catalog comparison, so this is not an
independent human-difficulty evaluation. Original bytes stay outside Git.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import urllib.request

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
API="https://bms-score-viewer-backend.sayakaisbaka.workers.dev/bms/score/get?md5="


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def catalog(path):
    raw=gzip.decompress(path.read_bytes())
    return {r[0]:r for line in raw.decode().splitlines() if (r:=line.split("\t"))},sha(raw)


def main(args):
    private=args.private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Raw originals must remain outside the repository")
    private.mkdir(parents=True,exist_ok=True)
    old,old_sha=catalog(REPO/"v53/fingering/results/charts-v53s.tsv.gz")
    new,new_sha=catalog(REPO/"v54/results/charts-v54.tsv.gz")
    changes=[{"md5":md,"S":float(old[md][1]),"v54":float(r[1]),
              "delta":round(float(r[1])-float(old[md][1]),2)}
             for md,r in new.items() if r[-1]=="timed"]
    ordered=sorted(changes,key=lambda r:(r["delta"],r["md5"]))
    upper=sorted((r for r in changes if max(r["S"],r["v54"])>1000),
                 key=lambda r:(-abs(r["delta"]),r["md5"]))[:4]
    selected={}
    for role,rows in (("largest_decrease",ordered[:1]),
                      ("largest_increase",ordered[-1:]),
                      ("second_largest_decrease",ordered[1:2]),
                      ("top_four_absolute_change_above_1000",upper)):
        for row in rows:
            selected.setdefault(row["md5"],dict(row,selection=[]))["selection"].append(role)
    if len(selected)!=6:
        raise ValueError("Frozen selection no longer contains six unique charts")

    def restore(row):
        path=private/(row["md5"]+".bms")
        if path.exists():
            raw=path.read_bytes()
        else:
            request=urllib.request.Request(API+row["md5"],headers={
                "User-Agent":"OpenLR2 v54 checksum-verified regression fixture"})
            with urllib.request.urlopen(request,timeout=30) as response:
                payload=response.read(16_000_001)
            if len(payload)>16_000_000:
                raise ValueError("Public source exceeds size limit")
            raw=base64.b64decode(json.loads(payload)["data"],validate=True)
        if hashlib.md5(raw).hexdigest()!=row["md5"]:
            raise ValueError("Original MD5 mismatch: "+row["md5"])
        path.write_bytes(raw)
        text=None
        for encoding in ("utf-8-sig","cp932","cp949"):
            try:
                text=raw.decode(encoding)
                break
            except UnicodeDecodeError:
                pass
        if text is None:
            text=raw.decode("cp932",errors="replace")
        headers={}
        for line in text.splitlines():
            parts=line.strip().split(None,1)
            if len(parts)==2 and parts[0].upper() in ("#TITLE","#SUBTITLE","#ARTIST"):
                headers[parts[0].upper()[1:].lower()]=parts[1]
        return dict(row,**headers,sha256=sha(raw),bytes=len(raw),source=API+row["md5"])

    with ThreadPoolExecutor(max_workers=3) as pool:
        charts=list(pool.map(restore,selected.values()))
    result={"schema":"v54-notes-posthoc-outliers-1",
            "selection":"completed-catalog score differences; regression fixtures only",
            "new_human_validation":False,"actual_fits":0,
            "source_catalog_sha256":old_sha,"new_catalog_sha256":new_sha,
            "charts":charts}
    write(HERE/"sources.json",result)
    write(private/"sources.json",result)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private",type=Path)
    main(parser.parse_args())
