// Ordinary 1P chart. Sound, display and stat counters are inert; judgement and HARD are upstream.
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <map>
#include <stdexcept>
#include <vector>
#include "gauge_reference.hpp"

constexpr int SLOTS=16;
struct EXTENDEDPLAYERSTATS {
    int lpr{},cb{},noteCount{},lastFastSlow{},epg{},lpg{},lastHitOffset{},egr{},lgr{},fast{},slow{};
    int egd{},lgd{},ebd{},lbd{},epr{};
};
using EXTENDEDPLAYERSTATSCOURSE=EXTENDEDPLAYERSTATS;
struct NoteStruct {double realTiming{}; int mine{},val{1},stage{},active{}; bool focus{true};};
struct Lane {std::vector<NoteStruct> notes; int size{},note_count{},noteVal{};};
struct Player {
    EXTENDEDPLAYERSTATS extendedStats,extendedColumnStats[8],extendedStatsCourse,extendedColumnStatsCourse[8];
    int lastJudgedColumnIdx{},judgetime[6]{},note_current{},totalnotes{};
    double HP[6]{},judge_damage[6][6]{};
};
struct Sound {int load{};};
struct GamePlay {
    Player player[1]; Lane bmsobj_note[8]; int isCourse{},autojudge_midcount{},autojudge_midsum{};
    Sound keysound[2],sysSound; int autojudge_mid{};
};
struct game {GamePlay gameplay; struct {int chnKey{},chnStageKey[5]{}; struct{Sound mine;} sysSound;} audio; int timer1{};};
template<class... T> void PlaySound(T&&...) {}
template<class... T> void SetTimeLapse(T&&...) {}
template<class... T> void UpdateFastSlowDisplay(T&&...) {}
template<class... T> void recordHit(T&&...) {}
template<class... T> void ApplyJudgeMine(T&&...) {throw std::logic_error("mine unsupported");}
struct Event {int tick,lane,index,grade;bool focus;double hp;};
std::vector<Event> events;
int tick;
int ApplyJudgeNote(int judge,game* g,int p,int lane,int*,int) {
    auto& player=g->gameplay.player[p];
    if(judge>=1)++player.note_current;
    const auto& line=g->gameplay.bmsobj_note[lane];
    const bool focus=line.notes[line.note_count].focus;
    if(focus){
        #include "hp.inc"
    }
    events.push_back({tick,lane,g->gameplay.bmsobj_note[lane].note_count,judge,focus,player.HP[1]});
    return 1;
}
int JudgeToScore(int judge,game* g,int p,int lane,int replay) {
    return ApplyJudgeNote(judge,g,p,lane,&g->timer1,replay);
}
#include "judge.inc"
int main()try {
    int rank,heads,total,n,k;
    double entry;
    if(!(std::cin>>rank>>heads>>total>>entry>>n>>k) || n<1 || k<0) return 1;
    game state{}; auto* gp=&state.gameplay; const int p=0;
    #include "windows.inc"
    const double dmg=chart_radar::hardDamageMultiplier(heads,total);
    #include "damage.inc"
    auto& player=gp->player[p]; player.totalnotes=n;
    std::fill(std::begin(player.HP),std::end(player.HP),entry);
    int first=1000000000,last=0;
    for(int i=0;i<n;++i){
        int lane,focus; double time; if(!(std::cin>>lane>>time>>focus)||lane<0||lane>7)return 2;
        auto& line=gp->bmsobj_note[lane];
        if(!line.notes.empty() && time<=line.notes.back().realTiming)return 3;
        NoteStruct note{time}; note.focus=focus!=0;line.notes.push_back(note); ++line.size;
        first=std::min(first,int(time)); last=std::max(last,int(time)+202);
    }
    std::map<int,unsigned> keys;
    for(int i=0;i<k;++i) {
        int time; unsigned mask; if(!(std::cin>>time>>mask)||!mask||mask>255||keys.count(time))return 4;
        keys[time]=mask; first=std::min(first,time);last=std::max(last,time);
    }
    unsigned previous=0;
    for(tick=first;tick<=last;++tick) {
        const auto it=keys.find(tick); unsigned mask=it==keys.end()?0:it->second;
        if(mask&previous)throw std::logic_error("no key-up tick");
        for(int lane=0;lane<8;++lane) {
            const auto& line=gp->bmsobj_note[lane];
            if(line.note_count<line.size)ProcSinglenote(&state,lane,(mask>>lane)&1u,tick,p);
        }
        if(player.HP[1]<2.)break;
        previous=mask;
    }
    std::cout<<std::setprecision(15);
    for(const auto& e:events)std::cout<<e.tick<<' '<<e.lane<<' '<<e.index<<' '<<e.grade<<' '<<e.focus<<' '<<e.hp<<'\n';
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 5;}
