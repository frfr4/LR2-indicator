#include "model44.hpp"
#include "features.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
namespace cr=chart_radar;
namespace n=cr::v56::notes;
int main(int argc,char** argv)try {
    std::cout<<std::setprecision(17);
    for(int a=1;a<argc;++a) {
        const std::filesystem::path path(argv[a]);const auto md=path.stem().string();
        cr::RadarTempo timing;
        const auto original=cr::decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&timing);
        const auto raw=cr::v53::independent::keyboard(original,timing);
        std::vector<n::Row> rows;for(const auto& r:raw)rows.push_back({r.t,unsigned(r.keys)&127u});
        for(const char* order:{"1234567","7654321","1357246","6427531","1324657","7564231"}) {
            for(bool nominal:{false,true}) {
                auto chart=original;
                for(auto& note:chart.notes)if(note.lane>=0&&note.lane<7)
                    note.lane=int(std::string(order).find(char('1'+note.lane)));
                std::stable_sort(chart.notes.begin(),chart.notes.end(),[](const auto& a,const auto& b) {
                    return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};
                });
                if(nominal)chart.total=cr::defaultGaugeTotal(cr::gaugeNoteCount(chart));
                const auto measured=cr::v44::measure(chart,timing);
                for(bool controller:{false,true}) {
                    const auto f=n::measure(rows,order,controller,measured.notesDisplay);
                    std::cout<<"{\"id\":\""<<md<<"\",\"layout\":\""<<order<<"\",\"device\":\""
                        <<(controller?"controller":"keyboard")<<"\",\"total_condition\":\""
                        <<(nominal?"default":"actual")<<"\",\"TOTAL\":"<<chart.total
                        <<",\"poor_loss\":"<<measured.poor<<",\"features\":[";
                    for(size_t j=0;j<f.size();++j){if(j)std::cout<<',';std::cout<<f[j];}
                    std::cout<<"]}\n";
                }
            }
        }
    }
    return !std::cout.good();
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
