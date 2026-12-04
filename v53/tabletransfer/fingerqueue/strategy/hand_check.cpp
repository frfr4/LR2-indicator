#define main strategy_cli_main
#include "hand.cpp"
#undef main

int main() {
    const std::vector<Press> full{{0.,1,0},{.125,2,1},{.25,9,0},{.375,3,0},
                                {.5,1,0},{.625,0,1},{.75,64,0},{.875,65,1}};
    auto warm=full;
    warm[0].focus=warm[1].focus=false;
    warm[5].focus=false;
    double worst=0.; unsigned cells=0;
    auto same=[&](double a,double b) {
        const double err=std::abs(a-b);
        worst=std::max(worst,err);
        if(err>1.e-10*std::max(1.,std::abs(b)))throw std::runtime_error("reference mismatch");
        ++cells;
    };
    for(const auto* order:f::orders)for(bool pad:{false,true}) {
        const f::Map map(order,pad);
        const auto old=f::play(full,300.,map,pad);
        const auto now=measure(full,map,pad,false);
        for(unsigned j=0;j<f::Channels;++j) {
            same(now.mean[j],old[f::Mean][j]);
            same(now.fourth[j],old[f::Fourth][j]);
            same(now.peak[j],old[f::Peak][j]);
        }
        const auto got=measure(warm,map,pad,false);
        const auto mirror=measure(warm,map,pad,true);
        if(got.actions!=5 || got.keyPresses!=8 || got.scratches!=1 || got.maxGrip!=2)
            throw std::runtime_error("focus totals mismatch");
        same(got.minSameKeyMs,125.);
        f::Vector sum{}, fourth{}, peak{}, before{};
        double heads=0., focused=0.;
        std::vector<Press> prefix;
        for(const auto& row:warm) {
            const double n=f::count(row.keys)+unsigned(row.scratch);
            prefix.push_back(row);
            const auto p=f::play(prefix,300.,map,pad);
            for(unsigned j=0;j<f::Channels;++j) {
                // Recover this event's load from black-box original play prefix means.
                const double v=(p[f::Mean][j]*(heads+n)-before[j]*heads)/n;
                if(row.focus) {sum[j]+=n*v;fourth[j]+=n*f::fourth(v);peak[j]=std::max(peak[j],v);}
                before[j]=p[f::Mean][j];
            }
            heads+=n;
            if(row.focus)focused+=n;
        }
        for(unsigned j=0;j<f::Channels;++j) {
            same(got.mean[j],sum[j]/focused);
            same(got.fourth[j],f::root(fourth[j]/focused));
            same(got.peak[j],peak[j]);
            if(got.mean[j]!=mirror.mean[j] || got.fourth[j]!=mirror.fourth[j] || got.peak[j]!=mirror.peak[j])
                throw std::runtime_error("whole reflection mismatch");
            cells+=3;
        }
    }
    const std::vector<Press> edge{{0.,1,0,false},{.05,1,0,true}};
    const auto e=measure(edge,f::Map("1234567",false),false,false);
    if(e.actions!=1 || e.keyPresses!=1 || e.minSameKeyMs!=50. || !(e.mean[f::Return]>0.))
        throw std::runtime_error("context-to-focus rehit lost");
    const auto isolated=measure(std::vector<Press>{{.05,1,0,true}},f::Map("1234567",false),false,false);
    if(isolated.minSameKeyMs!=-1. || isolated.mean[f::Return]!=0.)
        throw std::runtime_error("isolated row mismatch");
    std::cout<<"comparison_cells="<<cells<<" max_absolute_error="<<std::setprecision(17)<<worst
             <<" whole_reflections=12 context_rehit_ms="<<e.minSameKeyMs<<"\n";
}
