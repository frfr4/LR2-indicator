// Compiled against deployed v54. All observations are read-only research output.
#include "model44.hpp"
#include "features.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace v=cr::v53;
namespace n=cr::v56::notes;

void emit(const std::string& id,const std::vector<n::Row>& rows,const char* order,
          double rate,const cr::v44::Sections* native=nullptr,int rank=2) {
    auto scaled=rows;
    for(auto& r:scaled)r.t/=rate;
    for(bool controller:{false,true}) {
        const auto features=n::measure(scaled,order,controller,native?native->notesDisplay:n::display(scaled,order));
        std::cout<<"{\"id\":\""<<id<<"\",\"layout\":\""<<order<<"\",\"rate\":"<<rate
                 <<",\"device\":\""<<(controller?"controller":"keyboard")<<"\",\"rows\":"<<rows.size()
                 <<",\"features\":[";
        for(size_t j=0;j<features.size();++j) {if(j)std::cout<<',';std::cout<<features[j];}
        std::cout<<']';
        if(native) {
            const auto score=cr::v44::scores(*native);
            const auto lamps=cr::v44::chartLamps(*native,rank);
            std::cout<<",\"baseline\":[";
            for(size_t j=0;j<cr::detailOrder.size();++j) {if(j)std::cout<<',';std::cout<<score[cr::detailOrder[j]];}
            const auto& d=native->notesDisplay;
            std::cout<<"],\"baseline_notes_raw\":"<<v::balance::scaled(0,v::returns_o::points(0,d.reading),d.peak,d.work)
                     <<",\"baseline_jack_raw\":"<<v::balance::scaled(3,native->actions[3][v::field::Gesture+2],0.,0.)
                     <<",\"lamps\":["<<lamps.easy<<','<<lamps.hard<<']';
        }
        std::cout<<"}\n";
    }
}

int main(int argc,char** argv)try {
    bool clock=false,matrix=false,native=false;
    std::vector<std::string> paths;
    for(int i=1;i<argc;++i) {
        const std::string arg(argv[i]);
        if(arg=="--clock")clock=true;
        else if(arg=="--matrix")matrix=true;
        else if(arg=="--native")native=true;
        else paths.push_back(arg);
    }
    std::cout<<std::setprecision(17);
    const std::vector<const char*> layouts=matrix?std::vector<const char*>{"1234567","7654321","1357246","6427531","1324657","7564231"}:
        std::vector<const char*>{"1234567"};
    const std::vector<double> rates=matrix?std::vector<double>{.98,1.,1.02}:std::vector<double>{1.};
    if(clock) {
        for(std::string md;std::cin>>md;) {
            double total;v::Motion hand{};size_t size;
            if(!(std::cin>>total))return 2;
            for(auto& channel:hand.signal)for(auto& value:channel)if(!(std::cin>>value))return 2;
            if(!(std::cin>>size))return 2;
            std::vector<n::Row> rows(size);
            for(auto& r:rows) {int64_t us;if(!(std::cin>>us>>r.keys))return 2;r.t=us*1.e-6;}
            if(!(std::cin>>size))return 2;
            std::vector<n::Full> full;
            for(size_t i=0;i<size;++i) {int64_t us;unsigned keys,scratch;if(!(std::cin>>us>>keys>>scratch))return 2;full.push_back({us*1.e-6,keys,bool(scratch)});}
            const auto observed=v::returns_o::observeAt(rows,hand,full,total);
            const auto display=cr::v54::notes::measure(rows,observed[0],0.,0.);
            for(bool controller:{false,true}) {
                const auto f=n::measure(rows,"1234567",controller,display);
                std::cout<<"{\"id\":\""<<md<<"\",\"layout\":\"1234567\",\"rate\":1,\"device\":\""<<(controller?"controller":"keyboard")<<"\",\"features\":[";
                for(size_t j=0;j<f.size();++j){if(j)std::cout<<',';std::cout<<f[j];}
                std::cout<<"]}\n";
            }
        }
        return std::cin.eof()?0:2;
    }
    for(const auto& file:paths) {
        const std::filesystem::path path(file);
        const auto id=path.stem().string();
        const unsigned seed=id.size()==32?static_cast<unsigned>(std::stoul(id.substr(0,8),nullptr,16)):0;
        cr::RadarTempo timing;
        const auto original=cr::decodeChart(path,7,seed,&timing);
        const auto raw=v::independent::keyboard(original,timing);
        std::vector<n::Row> rows;
        for(const auto& r:raw)rows.push_back({r.t,unsigned(r.keys)&127u});
        for(const char* order:layouts)for(double rate:rates) {
            cr::v44::Sections measured{};
            if(native) {
                auto chart=original;auto tempo=timing;
                for(auto& note:chart.notes) {
                    note.start/=rate;note.end/=rate;
                    if(note.lane>=0&&note.lane<7)note.lane=int(std::string(order).find(char('1'+note.lane)));
                }
                std::stable_sort(chart.notes.begin(),chart.notes.end(),[](const auto& a,const auto& b) {
                    return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};
                });
                for(auto& c:chart.changes) {c.time/=rate;c.stop/=rate;}
                tempo.mainVotes.clear();for(auto [bpm,count]:timing.mainVotes)tempo.mainVotes[bpm*rate]+=count;
                for(auto& [time,bpm]:tempo.tempos) {time/=rate;bpm*=rate;}
                for(auto& [beat,bpm]:tempo.beatTempos)bpm*=rate;
                measured=cr::v44::measure(chart,tempo);
            }
            emit(id,rows,order,rate,native?&measured:nullptr,original.judgeRank);
        }
    }
    return std::cout.good()?0:1;
}catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 2;}
