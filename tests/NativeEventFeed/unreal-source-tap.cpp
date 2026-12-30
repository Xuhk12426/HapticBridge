#include "../../integrations/authorized-native/UnrealSourceTap.hpp"
#include <cassert>
#include <iostream>
int main(int argc,char** argv){
    if(argc!=2)return 2;
    std::array<float,2048> input{},out{};
    for(unsigned i=0;i<1024;i++){input[i*2]=.2f*std::sin(6.283185307179586*9000*i/48000);input[i*2+1]=input[i*2];}
    hb::UnrealSourceTap excluded;assert(!excluded.init(2,48000,false));
    assert(!excluded.process(input.data(),out.data(),2048));assert(input==out);
    hb::UnrealSourceTap tap;assert(tap.init(2,48000,true));out.fill(0);
    assert(tap.process(input.data(),out.data(),2048));assert(input==out);
    // No effect on original listening data; mailbox bounded, silent later
    // window cannot erase the actual transient captured on this instance.
    input.fill(0);assert(tap.process(input.data(),out.data(),2048));assert(input==out);
    hb::Writer writer(std::filesystem::path(argv[1])/"UnrealSource.jsonl",hb::Adapter::Generic);
    hb::Voice voice(writer,"fixture.source",hb::Category::Impact);
    assert(tap.poll(voice,1,1,hb::Spatial{{2,0,0},{0,0,0},{1,0,0}},true));
    assert(!tap.process(input.data(),out.data(),2048));assert(input==out);assert(!tap.poll(voice,1,1,std::nullopt,true));
    writer.close();
    std::cout<<"PASS UE documented source-effect contract fixture, excluded route unchanged, transient captured; no Unreal SDK/game claim\n";
}
