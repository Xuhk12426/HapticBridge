#include "../../integrations/authorized-native/Feed.hpp"
#include <cassert>
#include <chrono>
#include <iostream>
#include <limits>
using namespace hb;
static void wait(std::size_t ms=15){std::this_thread::sleep_for(std::chrono::milliseconds(ms));}
template<typename F> static void accepted(F f) {
    for(int i=0;i<100;i++){if(f())return;wait(2);}
    throw std::runtime_error("fixture enqueue not accepted");
}
int main(int argc,char** argv) {
    if(argc!=2&&argc!=3) return 2;
    std::filesystem::path root(argv[1]);
    if(argc==3&&std::string_view(argv[2])=="rolling"){
        Writer rolling(root/"rolling-native.jsonl",Adapter::Generic,1024,true);
        Voice cue(rolling,"engine.rolling",Category::Engine);
        for(int i=0;i<60;i++){accepted([&]{return cue.tick(.4,1,Spatial{{2,0,0},{0,0,0},{1,0,0}});});wait(25);}
        cue.end();wait(50);rolling.close();
        assert(rolling.rollovers()>=3&&!rolling.full()&&!rolling.failed());
        assert(std::filesystem::file_size(root/"rolling-native.jsonl")<=1024);
        std::cout<<"PASS native rolling publisher, rotations "<<rolling.rollovers()<<"\n";return 0;
    }
    assert(project({{1,0,0},{0,0,0},{1,0,0}})==1);
    assert(project({{0,0,0},{0,0,0},{1,0,0}})==0);
    assert(!project({{1,0,0},{0,0,0},{0,0,0}}));
    for (auto adapter:{Adapter::FmodStudio,Adapter::Wwise}) {
        auto path=root/(std::string(name(adapter))+".jsonl");
        Writer feed(path,adapter);
        try{Writer other(path,adapter);return 3;}catch(const std::runtime_error&){}
        assert(!feed.put({"bad/name",1,Phase::Start,Category::Impact,1,1,0}));
        assert(!feed.put({"good",1,Phase::Start,Category::Impact,std::numeric_limits<double>::quiet_NaN(),1,0}));
        Voice cue(feed,"footstep",Category::Impact);
        Voice other(feed,"footstep",Category::Impact);
        accepted([&]{return cue.tick(.4,1,Spatial{{-2,0,0},{0,0,0},{1,0,0}});});wait();
        accepted([&]{return other.tick(.4,1,Spatial{{2,0,0},{0,0,0},{1,0,0}});});wait();
        accepted([&]{return cue.tick(.35,1,Spatial{{2,0,0},{0,0,0},{1,0,0}});});wait();
        cue.end();wait();other.end();wait();
        accepted([&]{return cue.tick(.3,1);});wait();cue.end();wait(); // unknown direction, reused event new ID
        feed.close();assert(!feed.failed()&&!feed.full());assert(feed.dropped()>=2);
    }
    Writer limited(root/"limited.jsonl",Adapter::Generic,1024);
    for(int i=0;i<50;i++){limited.put({"cue",i+1,Phase::Start,Category::Impact,.5,1,0});wait(3);}
    limited.close(); assert(limited.full()&&limited.dropped()>0);
    assert(std::filesystem::file_size(root/"limited.jsonl")<=1024);
    std::cout<<"PASS native exporter projection, concurrent IDs, move/reuse, unknown direction, limits and exclusive create\n";
}
