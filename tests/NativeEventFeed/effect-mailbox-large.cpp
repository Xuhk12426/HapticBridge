#include "../../integrations/authorized-native/EffectPcm.hpp"
#include <cassert>
#include <iostream>
#include <vector>

int main(){
    constexpr unsigned frames=3072;
    std::vector<float> l(frames),r(frames),interleaved(frames*2);
    // An early burst entirely predates the latest 1024-frame window.
    // Transient retention must capture actual PCM, not synthesize a pulse.
    for(unsigned i=384;i<1408;i++){
        l[i]=float(.2*std::sin(6.283185307179586*9000*(i-384)/48000));
        r[i]=-l[i];
    }
    for(unsigned i=0;i<frames;i++){interleaved[2*i]=l[i];interleaved[2*i+1]=r[i];}
    const float* channels[]={l.data(),r.data()};
    const auto original=interleaved;
    hb::EffectMailbox mailbox;hb::EffectWindow window;
    double rms=0;
    assert(mailbox.offerPlanar(channels,frames,2,48000));
    assert(mailbox.take(window,true));
    auto spectrum=hb::analyze(window,rms);
    assert(spectrum&&rms>.13&&rms<.15&&(*spectrum)[11]>.9);
    assert(mailbox.offerInterleaved(interleaved.data(),frames,2,48000));
    assert(mailbox.take(window,true));
    spectrum=hb::analyze(window,rms);
    assert(spectrum&&rms>.13&&rms<.15&&(*spectrum)[11]>.9);
    assert(interleaved==original);
    // Sustained observation sees the newest actual source window, not
    // the stale early burst. Neither input/playing audio has changed.
    assert(mailbox.offerInterleaved(interleaved.data(),frames,2,48000));
    assert(mailbox.take(window,false));
    assert(!hb::analyze(window,rms)&&rms==0);
    assert(mailbox.offerPlanar(channels,frames,2,48000));
    assert(mailbox.take(window,false));
    assert(!hb::analyze(window,rms)&&rms==0);
    // A constant digital bias is not physical acoustic activity. The
    // window itself must not manufacture an apparent low-frequency cue.
    hb::EffectWindow dc{};dc.frames=1024;dc.channels=2;dc.rate=48000;
    dc.pcm.fill(.25f);
    assert(!hb::analyze(dc,rms)&&rms==0&&!hb::measuredSilence(dc));
    std::cout<<"PASS measured early long-buffer transient, planar/interleaved, newest continuous window, unchanged input\n";
}
