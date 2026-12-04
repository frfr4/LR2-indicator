#include "measure.hpp"
#include <iostream>
#include <set>

using namespace endurance_study;
void check(bool condition,const char* message) {
    if (!condition) throw std::runtime_error(message);
}
bool close(double a,double b) {return std::abs(a-b)<1.e-9;}

std::multiset<std::pair<double,double>> pairs(const std::vector<Step>& steps) {
    std::multiset<std::pair<double,double>> result;
    for (auto s:steps) result.emplace(s.dt,s.work);
    return result;
}

Play arrangement(unsigned count,unsigned variant) {
    Play result;
    for (auto& h:result) h.steps.push_back({0.,.5});
    for (unsigned i=0;i<2*count;++i) {
        const bool expensive=variant==0?i<count:variant==1?i>=count:i%2==0;
        result[0].steps.push_back({.1,expensive?4.:.5});
        result[1].steps.push_back({.1,.5});
    }
    return result;
}

int main() try {
    const auto early=arrangement(8,0),late=arrangement(8,1),alternate=arrangement(8,2);
    for (unsigned h=0;h<2;++h) {
        check(pairs(early[h].steps)==pairs(late[h].steps) && pairs(early[h].steps)==pairs(alternate[h].steps),
              "fixed local work and own-hand intervals");
        const auto perm=permutation(early[h].steps.size());
        std::vector<Step> null;
        for (auto i:perm) null.push_back(early[h].steps[i]);
        check(perm.front()==0 && pairs(null)==pairs(early[h].steps),"fixed-first permutation");
        for (auto n:{size_t(0),size_t(1),size_t(2),size_t(50)}) {
            auto p=permutation(n);std::sort(p.begin(),p.end());
            for(size_t j=0;j<n;++j) check(p[j]==j,"invalid permutation");
        }
    }
    const auto re=debt(early),rl=debt(late),ra=debt(alternate),longer=debt(arrangement(64,0));
    check(re[1][0]>ra[1][0] && rl[1][2]>re[1][2] && longer[1][0]>7.*re[1][0],
          "blocked/alternating/late/longer");
    Play symmetric=early;
    std::swap(symmetric[0],symmetric[1]);
    check(debt(symmetric)==re,"hand reflection");
    Play idle=late;
    idle[0].trailing=100.;
    const auto recovered=debt(idle);
    check(recovered[1][0]==rl[1][0] && recovered[1][2]<=.5,"final actual rest");
    Play flat;
    for (unsigned h=0;h<2;++h) {
        flat[h].steps.push_back({0.,2.});
        for(unsigned i=0;i<100;++i) flat[h].steps.push_back({.1,4.});
    }
    check(debt(flat)==debt(flat,true),"uniform null");
    std::vector<es::Edge> events={{0.,1,0,0,0,0},{.125,64,0,0,0,0},{.375,64,0,0,0,0},{.5,1,0,0,0,0}};
    const auto timeline=impulses(events,f::Map("1234567",false),false);
    check(timeline[0].steps.size()==2 && timeline[1].steps.size()==2 &&
          close(timeline[0].steps[1].dt,.5) && close(timeline[1].steps[1].dt,.25) &&
          close(timeline[1].trailing,.125),"other hand altered actual restrike intervals");
    // Preserve onsets and move only the wheel tail before/after a left-key press.
    std::vector<es::Edge> earlyWheel={{0.,128,128,0,0,128},{.05,0,0,128,128,0},{.1,1,0,0,0,0},{.2,64,0,0,0,0}};
    std::vector<es::Edge> lateWheel={{0.,128,128,0,0,128},{.1,1,0,0,128,128},{.15,0,0,128,128,0},{.2,64,0,0,0,0}};
    for (bool pad:{false,true}) {
        auto a=impulses(earlyWheel,f::Map("1234567",pad),pad);
        auto b=impulses(lateWheel,f::Map("1234567",pad),pad);
        check(a[0].steps.size()==b[0].steps.size() && close(b[0].steps[1].work-a[0].steps[1].work,pad?1.70:1.05),
              "held turntable constraint");
    }
    std::cout<<"{\"blocked_peak_r24\":"<<re[1][0]<<",\"alternate_peak_r24\":"<<ra[1][0]
             <<",\"early_terminal_r24\":"<<re[1][2]<<",\"late_terminal_r24\":"<<rl[1][2]
             <<",\"longer_block_peak_r24\":"<<longer[1][0]<<"}\n";
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
