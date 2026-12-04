"""S의 게임용 단노트 판정 함수와 HARD 초기화·HP 갱신 블록을 그대로 임시 C++ 헤더로 가져온다."""
import argparse
from pathlib import Path
import subprocess


def part(text, first, following):
    start=text.index(first)
    return text[start:text.index(following,start)]


def build(source,out):
    out.mkdir(parents=True,exist_ok=True)
    scene=(source/"LR2/Scene04_Play.cpp").read_text()
    load=(source/"LR2/LR2_bmsload.cpp").read_text()
    judge=part(scene,"int ProcSinglenote(game *g,", "int ProcLongnote(game *g,")
    table=part(load[load.index("//set judgetime and judgedamage"):],"switch (rank)", "if (cfg->play.m_gambol")
    hard=part(load,"gp->player[p].judge_damage[1][5] = 0.1;", "gp->player[p].judge_damage[2][5]")
    hp=part(scene,"for (int gauge = 0; gauge < 6; gauge++)", "if (g->config.play.m_gas)")
    for name,body in {"judge":judge,"windows":table,"damage":hard,"hp":hp}.items():
        (out/(name+".inc")).write_text(body)
    subprocess.run(["c++","-std=c++17","-O2","-I"+str(out),"-I"+str(source/"LR2/chart_radar"),
                    str(Path(__file__).with_name("engine.cpp")),"-o",str(out/"engine")],check=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path);parser.add_argument("out",type=Path)
    a=parser.parse_args();build(a.source.resolve(),a.out.resolve())
