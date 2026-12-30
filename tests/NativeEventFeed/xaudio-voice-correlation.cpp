#include "../../integrations/runtime-xaudio2/SourceVoiceCursor.hpp"
#include <cassert>
#include <iostream>
int main(){
    using namespace hb;
    using namespace hb::runtime;
    std::array<short,1024> a{}, b{};
    a.fill(8192);b.fill(-8192);
    XAudioPcmView va{reinterpret_cast<const unsigned char*>(a.data()),sizeof(a),2,1,48000};
    XAudioPcmView vb{reinterpret_cast<const unsigned char*>(b.data()),sizeof(b),2,1,48000};
    SourceVoiceCursor cursor;EffectWindow out;
    assert(!cursor.submit(1,va,false));cursor.begin();
    assert(cursor.submit(1,va,false)&&cursor.submit(2,vb,true));
    assert(cursor.snapshot({1,2,0,true},out)&&out.pcm[0]==.25f);
    assert(!cursor.snapshot({2,2,500,true},out));
    assert(!cursor.snapshot({1,2,500,false},out)); // stopped -> no vibration
    assert(cursor.snapshot({1,2,500,true},out));
    assert(cursor.end(1));
    assert(cursor.snapshot({2,1,1024,true},out)&&out.pcm[0]==-.25f);
    assert(!cursor.snapshot({2,1,1023,true},out)&&!cursor.known());
    cursor.begin();assert(cursor.submit(2,vb,true)&&cursor.end(2)&&!cursor.known());
    // Bounded correlation fails closed on duplicate, unknown/reordered end,
    // overflow and unconfirmed stream resets.
    cursor.begin();assert(cursor.submit(1,va,false));
    assert(!cursor.submit(1,vb,false)&&!cursor.known());
    cursor.begin();assert(cursor.submit(1,va,false));assert(!cursor.end(2)&&!cursor.known());
    cursor.begin();for(unsigned i=1;i<=16;++i)assert(cursor.submit(i,va,false));
    assert(!cursor.submit(17,va,false)&&!cursor.known());
    cursor.begin();va.loopCount=2;va.loopBegin=128;va.loopLength=256;
    assert(cursor.submit(1,va,false)&&cursor.submit(2,vb,false));
    assert(cursor.snapshot({2,1,1536,true},out)&&out.pcm[0]==-.25f);
    cursor.begin();va.loopCount=255;assert(cursor.submit(1,va,false));
    assert(cursor.snapshot({1,1,1000000000ULL,true},out));
    assert(!cursor.submit(2,vb,false)&&!cursor.known());
    cursor.begin();assert(cursor.submit(1,vb,false));cursor.invalidate();
    assert(!cursor.snapshot({1,1,256,true},out)); // Flush/ExitLoop
    std::cout<<"PASS bounded XAudio2 worker queue correlation; no native runtime claim\n";
}
