"""제품 S 헤더를 임시 연구 폴더로 복사해 JACK 직접 비용 하나만 바꾼다."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent


def apply(text, before, after):
    if text.count(before) != 1:
        raise ValueError("원본 S 접점이 달라졌습니다")
    return text.replace(before, after)


def build(source, work):
    source = source.resolve()
    work = work.resolve()
    headers = work / "headers"
    if work.is_relative_to(source) or work.is_relative_to(HERE.parents[3]):
        raise ValueError("private 작업 경로가 필요합니다")
    work.mkdir(parents=True, exist_ok=True)
    headers.mkdir(exist_ok=True)
    sources=sorted(source.glob("*.hpp"))
    identity=hashlib.sha256()
    for item in sources:
        identity.update(item.name.encode()+b"\0"+hashlib.sha256(item.read_bytes()).digest())
    if identity.hexdigest()!="4f0dc0868af201a5f95880d026a549dd8a595db56a1a6171effd20d3d0e69e74":
        raise ValueError("기준 v53S의 133개 헤더 지문이 다릅니다")
    for item in sources:
        if item.name != "contact.hpp":
            shutil.copyfile(item, headers / item.name)
    contact = (source / "contact.hpp").read_text()
    contact = apply(contact, '#include "open_n.hpp"', '#include "open_n.hpp"\n#include "handoff.hpp"')
    contact = apply(contact, 'void strike(double now,unsigned k)', 'void strike(double now,unsigned k,bool omit=false)')
    contact = apply(contact, 'if(n==1)singleCost.add', 'if(n==1 && !omit)singleCost.add')
    a = contact.index('    int64_t last=0;', contact.index('template<class Frames> Contact contacts'))
    b = contact.index('    return out;', a)
    contact = contact[:a] + '''    std::vector<chart_radar::jackroles_local::Onset> rows;
    rows.reserve(frames.size());
    for (const auto& f : frames) if (const unsigned k=f.keys&127u) {
        const auto t=static_cast<int64_t>(std::nearbyint(f.t*1.e6));
        if (!rows.empty() && rows.back().tick==t) rows.back().keys|=k;
        else rows.push_back({t,k});
    }
    const auto omit=chart_radar::jackroles_local::completed(rows);
    for(size_t i=0;i<rows.size();++i)
        out.strike(rows[i].tick*1.e-6,rows[i].keys,omit[i]!=0);
''' + contact[b:]
    (headers/"contact.hpp").write_text(contact)
    shutil.copyfile(HERE/"handoff.hpp", headers/"handoff.hpp")
    subprocess.run(["c++","-O3","-std=c++17","-I"+str(headers),str(HERE/"score.cpp"),
                    "-o",str(work/"score")],check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    build(args.source, args.work)
