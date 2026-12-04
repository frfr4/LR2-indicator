"""공개 집계표에서 원곡 단위의 EASY 환산 차이를 그린다."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D


def draw(source, output):
    for family in ("Noto Sans CJK KR", "Noto Sans CJK JP", "Malgun Gothic"):
        if any(f.name==family for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"]=family
            break
    plt.rcParams.update({"axes.unicode_minus":False,"font.size":11})
    with source.open() as f:
        rows=list(csv.DictReader(f,delimiter="\t"))
    fig,axes=plt.subplots(2,1,figsize=(11,6.4),sharey=True)
    fig.subplots_adjust(left=.09,right=.97,top=.86,bottom=.16,hspace=.50)
    names=(("satellite","새틀라이트와 제1발광","sl"),("stella","스텔라와 대응표의 발광·오버조이","st"))
    for ax,(key,title,prefix) in zip(axes,names):
        subset=[r for r in rows if r["table"]==key]
        level=[int(r["grade"]) for r in subset]
        full=[float(r["S_difference"]) for r in subset]
        matched=[float(r["S_minus_2020_relative_to_peer"]) for r in subset]
        ax.axhline(0,color="#5d6875",lw=1.1)
        ax.vlines(level,full,matched,color="#bfc9d2",lw=2,zorder=1)
        ax.scatter(level,full,color="#27659c",s=43,zorder=3)
        for r,x,y in zip(subset,level,matched):
            enough=int(r["same_2020_easy_reference_n"])>=2 and int(r["same_2020_easy_targets"])>=2
            ax.scatter(x,y,marker="D",s=39,facecolor="#ab4a19" if enough else "white",
                       edgecolor="#ab4a19",linewidth=1.5,zorder=4)
        ax.set_xticks(level,labels=[prefix+str(i) for i in level])
        ax.set_ylim(-3.15,1.20)
        ax.set_yticks([-3,-2,-1,0,1])
        ax.set_ylabel("EASY 차이")
        ax.set_title(title,loc="left",weight="bold",fontsize=13)
        ax.spines[["top","right","bottom"]].set_visible(False)
        ax.spines["left"].set_color("#c0c9d0")
        ax.tick_params(axis="both",length=0)
        ax.grid(axis="y",color="#e8ebef",lw=.8,zorder=0)
    fig.suptitle("대응 등급의 다른 원곡과 비교한 v53S EASY",x=.09,y=.98,ha="left",fontsize=18,weight="bold")
    legend=[Line2D([],[],marker="o",linestyle="",color="#27659c",label="두 등급의 S 중앙값 차이"),
            Line2D([],[],marker="D",linestyle="",color="#ab4a19",label="2020년 공개 EASY가 0.20 이내인 차분끼리 비교한 잔차 차이"),
            Line2D([],[],marker="D",linestyle="",markerfacecolor="white",color="#ab4a19",label="비교 가능한 대조 차분 1개")]
    fig.legend(handles=legend,ncol=2,loc="lower left",bbox_to_anchor=(.08,.005),frameon=False,fontsize=10)
    fig.savefig(output,dpi=150,facecolor="white",metadata={"Software":"OpenLR2 difficulty research"})
    plt.close(fig)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    draw(a.source,a.output)
