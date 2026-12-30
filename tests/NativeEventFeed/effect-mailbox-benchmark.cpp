// Reproduce callback-copy and oversized transient selection cost. This is
// per-voice host code timing, not the actual vendor mixer or game latency.
#include "EffectPcm.hpp"
#include <algorithm>
#include <chrono>
#include <iostream>
#include <vector>
int main(){
    using clock=std::chrono::steady_clock;
    std::cout<<"mailbox_bytes="<<sizeof(hb::EffectMailbox)<<'\n';
    for(unsigned frames: {256u,1024u,2048u,4096u,8192u,65536u}){
        std::vector<float> pcm(std::size_t(frames)*2);
        for(unsigned i=0;i<frames;i++){pcm[i*2]=float(.2*std::sin(i*.017));pcm[i*2+1]=float(.17*std::cos(i*.023));}
        hb::EffectMailbox box;hb::EffectWindow window;
        std::vector<double> times;double check=0;
        const unsigned iterations=frames<=8192?1000:200;
        for(unsigned i=0;i<iterations+50;i++){
            auto start=clock::now();
            bool accepted=box.offerInterleaved(pcm.data(),frames,2,48000);
            auto stop=clock::now();
            if(!accepted||!box.take(window,true))return 2;
            check+=window.pcm[i%window.frames*2];
            if(i>=50)times.push_back(std::chrono::duration<double,std::micro>(stop-start).count());
        }
        std::sort(times.begin(),times.end());
        std::cout<<"frames="<<frames<<" median_us="<<times[times.size()/2]<<" p99_us="<<times[(times.size()-1)*99/100]<<" worst_us="<<times.back()<<" checksum="<<check<<'\n';
    }
}
