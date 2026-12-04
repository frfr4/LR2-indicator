#define main fingerqueue_catalog
#include "measure.cpp"
#undef main

bool close(double a,double b) { return std::abs(a-b)<1e-9; }
int main() {
    const f::Map keys("1234567",false);
    auto rows=[](std::initializer_list<unsigned> keys,double interval) {
        std::vector<es::Edge> result;
        for(auto mask:keys) result.push_back({result.size()*interval,mask});
        return result;
    };
    const auto solo=rows({1,1,1,1,1},1./12);
    const auto exchange=rows({1,1,2,2,4,4},1./12);
    const auto relay=rows({1,1,3,2},.08);
    if (!close(waits(solo,keys,false,.110,true,5)[1],4*(.110-1./12)) ||
        !close(waits(exchange,keys,false,.110,true,6)[1],.110-1./12) ||
        !close(waits(solo,keys,false,.060,true,5)[1],0.)) return 1;
    if (!close(waits(relay,keys,false,.110,true,5)[1],.09) ||
        !close(waits(relay,keys,false,.110,false,5)[1],.06)) return 1;
    const auto far=rows({1,1,9,8},.08);
    if (!close(waits(far,keys,false,.110,true,5)[1],waits(far,keys,false,.110,false,5)[1])) return 1;
    const std::vector<es::Edge> held={{0.,1,1},{.4,0,0,1,1,0},{.43,1}};
    if (!close(waits(held,keys,false,.11,true,2)[1],.08)) return 1;
    std::cout<<"동일 속도 짤연타와 5타·그립 동기화·양손·LN 회복 확인\n";
}
