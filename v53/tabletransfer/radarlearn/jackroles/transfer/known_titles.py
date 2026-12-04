"""동결 뒤 4키 52원곡의 정규화 제목과 기존 7키 BMS 원본 제목이 중복될 가능성을 센다."""
import argparse
import csv
import json
from pathlib import Path
import re
from bench import ROLES, title_family


def lines(path):
    with path.open() as stream:
        return list(csv.DictReader(stream,delimiter="\t"))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("frozen",type=Path)
    args=p.parse_args()
    root=args.private
    data=root/"radarlearn-20261204/data"
    old=lines(data/"charts.tsv")
    ext=data/"external"
    paths={r["md5"]:ext/r["bms"] for r in lines(ext/"physical-relative.tsv")}
    folders=[root/d for d in ("tabletransfer/charts","identifiability-sources/charts","identifiability-sources/external")]
    for r in old:
        md5=r["md5"]
        paths[md5]=next(d/(md5+".bms") for d in folders if (d/(md5+".bms")).is_file())
    if len(paths)!=7188:raise ValueError("7키 MD5 모집단 불일치")
    names=set()
    for path in paths.values():
        for value in re.findall(rb"^#TITLE[ \t]+([^\r\n]+)",path.read_bytes(),re.I|re.M):
            for codec in ("utf-8-sig","cp932","cp949","cp1252"):
                try:s=value.decode(codec)
                except UnicodeDecodeError:continue
                names.add(title_family(s))
                break
    pairs=json.loads(args.frozen.read_bytes())["pairs"]
    counts={}
    for typ in ("whole","phrase"):
        selected=[x for x in pairs if x["selection"]==typ]
        collisions=[[title_family(x[k]["title"]) in names for k in ("cj","jack_control")] for x in selected]
        rest=[x for x,c in zip(selected,collisions) if not any(c)]
        strata={}
        for group,condition in (("five_packs",False),("official_4850",True)):
            kept=[x for x in rest if (x["cj"]["source"]=="eo:4850")==condition]
            roles={}
            for i,k in enumerate(ROLES):
                diff=[x["cj"]["native"]["1234"][i]-x["jack_control"]["native"]["1234"][i] for x in kept]
                roles[k]=[sum(d>1e-9 for d in diff),sum(abs(d)<=1e-9 for d in diff),sum(d< -1e-9 for d in diff)]
            strata[group]=dict(pairs=len(kept),direction=roles)
        counts[typ]=dict(pairs=len(selected),at_least_one_title_match=sum(any(z) for z in collisions),
                         total_matching_sides=sum(sum(z) for z in collisions),no_known_title_match=strata)
    print(json.dumps(dict(bms_md5s=len(paths),unique_normalized_titles=len(names),summary=counts),indent=2))

if __name__=="__main__":main()
