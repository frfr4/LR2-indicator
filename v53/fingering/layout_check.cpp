#include "model44.hpp"
#include <filesystem>
#include <iostream>
#include <iomanip>
using namespace chart_radar;
namespace f=v53::fingering;
template<class T> void same(const T& a,const T& b) {
    for(size_t i=0;i<a.size();++i)for(size_t j=0;j<a[i].size();++j)
        if(!(std::abs(a[i][j]-b[i][j])<1.e-8))throw std::runtime_error("motion mismatch");
}
int main(int argc,char** argv) try {
    std::cout<<std::setprecision(12)<<"case\torder\theads\tTOTAL\tkb\tcontroller\tNOTES\tTECH\tDELAY\tJACK\tCHORD\tSTAMINA\tSCRATCH\tSOFLAN\tR_easy\tR_hard\tS_easy\tS_hard\n";
    for(int k=1;k<argc;++k) {
        const std::filesystem::path path=argv[k];
        RadarTempo tempo;
        auto chart=decodeChart(path,7,0,&tempo);
        const auto base=v44::measure(chart,tempo);
        for(int p=0;p<6;++p) {
            std::string order=f::orders[p];
            auto moved=chart;
            for(auto& note:moved.notes)if(note.lane>=0&&note.lane<7)
                note.lane=int(order.find(char('1'+note.lane)));
            std::stable_sort(moved.notes.begin(),moved.notes.end(),[](const Note& a,const Note& b) {
                return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};
            });
            const auto m=v44::measure(moved,tempo);
            if(m.heads!=base.heads||m.total!=base.total)throw std::runtime_error("chart changed");
            same(m.sequence,base.sequence);
            double bpm=0.;
            auto frames=v37::timeline(moved,tempo,bpm);
            std::vector<v53::tempo_q::Sample> onsets;
            for(auto& row:frames)onsets.push_back({std::nearbyint(row.t*1.e6)*1.e-6,unsigned(row.keys)&127u,bool(row.scratch)});
            std::cout<<path.stem().string()<<'\t'<<order<<'\t'<<m.heads<<'\t'<<m.total;
            for(int dev=0;dev<2;++dev) {
                same(m.hands[dev],base.hands[2*p+dev]);
                auto mirror=f::play(onsets,m.normalTotal,f::Map("1234567",dev,true),dev);
                same(mirror,base.hands[2*(p^1)+dev]);
                std::cout<<'\t'<<m.hands[dev][f::Fourth][f::Effort];
            }
            const auto scores=v44::scores(m);
            for(auto a:detailOrder)std::cout<<'\t'<<scores[a];
            const auto prev=v53::conversion::predict(m,moved.judgeRank);
            const auto lamp=v44::chartLamps(m,moved.judgeRank);
            std::cout<<'\t'<<prev[0]<<'\t'<<prev[1]<<'\t'<<lamp.easy<<'\t'<<lamp.hard<<'\n';
        }
    }
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 4;}
