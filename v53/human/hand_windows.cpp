// Locate actual same-hand work. Keep each centre-key assignment fixed for the entire chart.
#include "model44.hpp"
#include <algorithm>
#include <array>
#include <iomanip>
#include <iostream>
#include <limits>

using namespace chart_radar;
namespace {
enum Measure { HandKeys, HeldKeyOverlap, GripChange, ScratchCoincidence, ScratchHoldKeys, CountMeasures };
using Counts = std::array<int,CountMeasures>;
const std::array<const char*,CountMeasures> names{
    "key_heads","keys_while_other_fingers_held","moving_chord","same_row_scratch_and_keys","keys_during_scratch_hold"
};
struct Event {
    long long at;
    Counts counts{};
    double repeat = std::numeric_limits<double>::infinity();
    double release = std::numeric_limits<double>::infinity();
};

std::vector<Event> events(const DecodedChart& chart, unsigned side) {
    std::vector<Event> out;
    std::array<double,8> last, held;
    last.fill(-1.e10);
    held.fill(-1.e10);
    unsigned previous = 0;
    for (size_t i=0; i<chart.notes.size();) {
        const double t = chart.notes[i].start;
        unsigned active=0, mask=0;
        for (size_t k=0; k<held.size(); ++k) if (held[k]>t+1.e-7) active |= 1u<<k;
        auto until=held;
        do {
            const auto& note=chart.notes[i++];
            if (note.lane>=0 && note.lane<8) {
                mask |= 1u<<note.lane;
                if (note.end>note.start+1.e-7) until[note.lane]=std::max(until[note.lane],note.end);
            }
        } while (i<chart.notes.size() && chart.notes[i].start <= t+.0000005);
        const unsigned keys=mask&side;
        const int n=v47::motorPop(keys);
        Event e{std::llround(1.e6*(t-chart.notes.front().start))};
        e.counts[HandKeys]=n;
        e.counts[HeldKeyOverlap]=(active&side&~keys) ? n : 0;
        e.counts[GripChange]=(v47::motorPop(previous)>=2 && n>=2 && (previous&keys) && previous!=keys) ? 1 : 0;
        e.counts[ScratchCoincidence]=(mask&128u) ? n : 0;
        e.counts[ScratchHoldKeys]=(active&128u) ? n : 0;
        for(int lane=0;lane<7;++lane) if(keys&(1u<<lane)) {
            if(last[lane]>-1.e9) e.repeat=std::min(e.repeat,t-last[lane]);
            // BMS gives release time for long notes. A normal note only has an onset.
            if(held[lane]>-1.e9 && held[lane]<=t+1.e-7 && held[lane]>last[lane])
                e.release=std::min(e.release,std::max(0.,t-held[lane]));
            last[lane]=t;
        }
        if(keys) previous=keys;
        held=until;
        if(n) out.push_back(e);
    }
    return out;
}

void windows(const std::vector<Event>& v, const std::string& id, const char* center,
             const char* side, int width) {
    Counts sum{}, best{};
    std::array<std::pair<size_t,size_t>,CountMeasures> spans{};
    size_t right=0;
    for(size_t left=0;left<v.size();++left) {
        while(right<v.size() && v[right].at<v[left].at+1000000LL*width) {
            for(size_t k=0;k<sum.size();++k) sum[k]+=v[right].counts[k];
            ++right;
        }
        for(size_t k=0;k<sum.size();++k) if(sum[k]>best[k]) {
            best[k]=sum[k];
            spans[k]={left,right};
        }
        for(size_t k=0;k<sum.size();++k) sum[k]-=v[left].counts[k];
    }
    for(size_t k=0;k<best.size();++k) {
        std::cout<<id<<'\t'<<center<<'\t'<<side<<'\t'<<width<<'\t'<<names[k]<<'\t'<<best[k];
        if(best[k]==0) { std::cout<<"\t\t\t\t\n";continue; }
        const auto [begin,end]=spans[k];
        double repeat=std::numeric_limits<double>::infinity(),release=repeat;
        for(size_t i=begin;i<end;++i) {
            repeat=std::min(repeat,v[i].repeat);
            release=std::min(release,v[i].release);
        }
        const double start=v[begin].at/1.e6;
        std::cout<<'\t'<<start<<'\t'<<start+width<<'\t';
        if(std::isfinite(repeat)) std::cout<<repeat*1000.;
        std::cout<<'\t';
        if(std::isfinite(release)) std::cout<<release*1000.;
        std::cout<<'\n';
    }
}
}

int main(int argc,char** argv) try {
    if(argc<2) return 1;
    std::cout<<std::fixed<<std::setprecision(6)
        <<"md5\tcenter_key_hand\tobserved_hand\twindow_s\tmeasure\tcount\tstart_s\tend_s\tmin_same_lane_onset_interval_ms\tmin_long_note_release_to_next_same_lane_ms\n";
    for(int i=1;i<argc;++i) {
        const std::filesystem::path path(argv[i]);
        const auto id=path.stem().string();
        if(id.size()!=32 || id.find_first_not_of("0123456789abcdefABCDEF")!=std::string::npos)
            throw std::runtime_error("expected a BMS named with its content MD5");
        RadarTempo tempo;
        const auto chart=decodeChart(path,7,unsigned(std::stoul(id.substr(0,8),nullptr,16)),&tempo);
        if(chart.notes.empty()) throw std::runtime_error("empty chart "+id);
        for(unsigned left:{7u,15u}) for(bool right:{false,true}) {
            const auto ev=events(chart,right ? 127u^left : left);
            for(int width:{1,4,12}) windows(ev,id,left==15u?"left":"right",right?"right":"left",width);
        }
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 3; }
