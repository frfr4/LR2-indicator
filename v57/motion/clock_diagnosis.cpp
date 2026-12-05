// Read-only counterfactuals for native shape-canonicalization and support.
#define main original_motion_probe_main
#include "probe.cpp"
#undef main
#include "return_support.hpp"
namespace rs=cr::v57::return_support;

int main()try {
    std::cout<<std::setprecision(17);
    for(auto [id,rows]:fixtures()) {
        if(id!="disjoint_plus_remote_single"&&id!="prefix_disjoint_gap1.500000"&&
           id!="slow_axis_with_accompaniment"&&id!="handoff2"&&id!="single4")continue;
        const auto original=v::tempo_q::source(rows);const v::tempo_q::Clock frozen(original);
        for(double speed:{.98,1.,1.02}) {
            auto scaled=rows;for(auto& r:scaled)r.t/=speed;
            const auto actual=v::tempo_q::source(scaled);const v::tempo_q::Clock clock(actual);
            auto oneSource=original;for(auto& r:oneSource)r.t/=speed;const v::tempo_q::Clock once(oneSource);
            double shapeDifference=0.,onceShapeDifference=0.,rounding=0.;
            for(size_t i=0;i<clock.shape.size();++i){shapeDifference=std::max(shapeDifference,std::abs(clock.shape[i].t-frozen.shape[i].t));rounding=std::max(rounding,std::abs(scaled[i].t-actual[i].t));}
            for(size_t i=0;i<once.shape.size();++i)onceShapeDifference=std::max(onceShapeDifference,std::abs(once.shape[i].t-frozen.shape[i].t));
            const auto own=v::tempo_q::integrate(clock.logRate,[&](int i){return clock.sample(v::tempo_q::origin+i*v::tempo_q::step,300.);});
            const auto one=v::tempo_q::integrate(once.logRate,[&](int i){return once.sample(v::tempo_q::origin+i*v::tempo_q::step,300.);});
            const auto fixed=v::tempo_q::integrate(frozen.logRate+std::log(speed),[&](int i){return frozen.sample(v::tempo_q::origin+i*v::tempo_q::step,300.);});
            const auto support=rs::measure(scaled,300.);
            std::cout<<"{\"kind\":\"clock\",\"id\":"<<quote(id)<<",\"speed\":"<<speed<<",\"log_rate\":"<<clock.logRate
                <<",\"source_rounding_max_seconds\":"<<rounding<<",\"shape_max_seconds\":"<<shapeDifference
                <<",\"once_source_shape_max_seconds\":"<<onceShapeDifference<<",\"once_source_JACK\":"<<v::balance::scaled(3,one[0],0.,0.)
                <<",\"native_JACK\":"<<v::balance::scaled(3,own[0],0.,0.)<<",\"same_frozen_shape_JACK\":"<<v::balance::scaled(3,fixed[0],0.,0.)
                <<",\"actual_pair_support_JACK\":"<<v::balance::scaled(3,support[0],0.,0.)<<",\"sample_diagnostics\":[";
            for(int i=0;i<10;++i){if(i)std::cout<<',';const double u=v::tempo_q::origin+i*v::tempo_q::step;
                auto x=clock.shape,y=frozen.shape;for(auto& r:x)r.t*=std::exp(-u);for(auto& r:y)r.t*=std::exp(-u);
                auto a=v::returns_o::observeAt(x,v::Motion{},x,300.)[3],b=v::returns_o::observeAt(y,v::Motion{},y,300.)[3];
                const auto ca=v::jack_recovery::scope(x,a),cb=v::jack_recovery::scope(y,b);const auto sa=rs::inspect(x);
                std::cout<<"{\"u\":"<<u<<",\"native_blocks\":"<<ca.blocks<<",\"native_supported_blocks\":"<<ca.supported_blocks
                    <<",\"frozen_blocks\":"<<cb.blocks<<",\"frozen_supported_blocks\":"<<cb.supported_blocks
                    <<",\"pair_supported_blocks\":"<<sa.supported_blocks<<",\"native_pressure\":"<<v::open_n::pressure(a)
                    <<",\"frozen_pressure\":"<<v::open_n::pressure(b)<<",\"native_effort\":"<<v::returns_o::effortAt(3,a,true)
                    <<",\"frozen_effort\":"<<v::returns_o::effortAt(3,b,true)<<'}';}
            std::cout<<"]}\n";
        }
    }
    for(auto [id,rows]:fixtures())if(id=="two_pairs_with_long_rest"){
        const auto original=synthetic(rows,300.);const auto a=cr::v44::measure(original,fixedTempo());auto nominal=original;nominal.total=a.normalTotal;
        const auto b=cr::v44::measure(nominal,fixedTempo());v::conversion::Input ai{},bi{};
        v::conversion::estimate(a,2,v::conversion::neutralActions(a),&ai);v::conversion::estimate(b,2,v::conversion::neutralActions(b),&bi);
        std::cout<<"{\"kind\":\"sparse_TOTAL\",\"actual_valid\":"<<(ai.valid?"true":"false")<<",\"normal_valid\":"<<(bi.valid?"true":"false")
            <<",\"actual_TOTAL\":"<<a.total<<",\"normal_TOTAL\":"<<a.normalTotal<<",\"actual_gauge\":";list(a.gaugePath);std::cout<<",\"normal_gauge\":";list(b.gaugePath);
        std::cout<<",\"changed_coordinates\":[";bool comma=false;
        for(size_t i=0;i<ai.easy.size();++i)if(ai.easy[i]!=bi.easy[i]||ai.hard[i]!=bi.hard[i]){if(comma)std::cout<<',';comma=true;std::cout<<"{\"i\":"<<i<<",\"actual\":["<<ai.easy[i]<<','<<ai.hard[i]<<"],\"normal\":["<<bi.easy[i]<<','<<bi.hard[i]<<"]}";}
        std::cout<<"]}\n";
    }
    return !std::cout.good();
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
