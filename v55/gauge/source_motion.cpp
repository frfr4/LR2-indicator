// Decode original BMS with the adopted parser; emit aggregate motion diagnostics.
#include "read_sp7.hpp"
#include <iomanip>
#include <iostream>
#include <limits>

int main(int argc,char** argv) try {
    namespace cr=chart_radar;
    std::cout<<std::setprecision(17);
    for(int a=1;a<argc;++a) {
        std::filesystem::path path(argv[a]);const auto md=path.stem().string();
        const unsigned seed=unsigned(std::stoul(md.substr(0,8),nullptr,16));
        cr::RadarTempo timing;auto chart=cr::decodeChart(path,7,seed,&timing);
        std::array<double,8> occupied;occupied.fill(-std::numeric_limits<double>::infinity());
        std::vector<cr::Note> notes;std::vector<std::pair<double,double>> wheelHolds;
        unsigned holds=0,wheels=0,wheelHoldCount=0,keysUnderWheel=0;
        double holdSeconds=0.,wheelSeconds=0.,lastEnd=0.;
        for(const auto& n:chart.notes) {
            if(n.lane<0||n.lane>=8||n.start<=occupied[n.lane])continue;
            occupied[n.lane]=n.end;notes.push_back(n);lastEnd=std::max(lastEnd,n.end);
            if(n.lane==7)++wheels;
            if(n.end>n.start) {
                ++holds;holdSeconds+=n.end-n.start;
                if(n.lane==7){++wheelHoldCount;wheelSeconds+=n.end-n.start;wheelHolds.emplace_back(n.start,n.end);}
            }
        }
        if(notes.empty())throw std::runtime_error("Empty selected source");
        for(const auto& n:notes)if(n.lane<7)
            for(const auto& h:wheelHolds)if(n.start>h.first&&n.start<h.second){++keysUnderWheel;break;}
        std::size_t left1=0,left4=0,tempoIndex=0,peak1=0,peak4=0,late8=0;
        double peak4End=0.,bpmMin=std::numeric_limits<double>::infinity(),bpmMax=0.;
        std::array<double,8> before;before.fill(-1e100);
        unsigned rapidReturns=0,keyboardHeads=0;
        for(std::size_t i=0;i<notes.size();++i) {
            const auto& n=notes[i];
            while(left1<i&&notes[left1].start<=n.start-1.)++left1;
            while(left4<i&&notes[left4].start<=n.start-4.)++left4;
            peak1=std::max(peak1,i-left1+1);
            if(i-left4+1>peak4){peak4=i-left4+1;peak4End=n.start;}
            late8+=n.start>=notes.back().start-8.;
            while(tempoIndex+1<timing.tempos.size()&&timing.tempos[tempoIndex+1].first<=n.start)++tempoIndex;
            bpmMin=std::min(bpmMin,timing.tempos[tempoIndex].second);
            bpmMax=std::max(bpmMax,timing.tempos[tempoIndex].second);
            if(n.lane<7){++keyboardHeads;rapidReturns+=n.start-before[n.lane]<=.100000000001;}
            before[n.lane]=n.start;
        }
        unsigned changes=0;double stopSeconds=0.;
        for(const auto& c:chart.changes)if(c.time>=notes.front().start&&c.time<=notes.back().start){++changes;stopSeconds+=c.stop;}
        const auto span=notes.back().start-notes.front().start;
        std::cout<<"{\"md5\":\""<<md<<"\",\"heads\":"<<notes.size()<<",\"rank\":"<<chart.judgeRank
            <<",\"TOTAL\":"<<chart.total<<",\"head_span_seconds\":"<<span
            <<",\"occupied_span_seconds\":"<<lastEnd-notes.front().start
            <<",\"scratch_heads\":"<<wheels<<",\"LN_heads\":"<<holds
            <<",\"LN_lane_seconds\":"<<holdSeconds<<",\"scratch_LN_heads\":"<<wheelHoldCount
            <<",\"scratch_LN_seconds\":"<<wheelSeconds<<",\"key_heads_while_scratch_held\":"<<keysUnderWheel
            <<",\"peak_1s_heads\":"<<peak1<<",\"peak_4s_heads\":"<<peak4
            <<",\"peak_4s_end_fraction\":"<<(span>0?(peak4End-notes.front().start)/span:0.)
            <<",\"last_8s_heads\":"<<late8<<",\"keyboard_heads\":"<<keyboardHeads
            <<",\"same_lane_return_le100ms\":"<<rapidReturns<<",\"bpm_min_at_heads\":"<<bpmMin
            <<",\"bpm_max_at_heads\":"<<bpmMax<<",\"playable_span_changes\":"<<changes
            <<",\"stop_seconds_inside_playable_span\":"<<stopSeconds<<"}\n";
    }
    return !std::cout.good();
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
