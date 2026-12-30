// Independent asynchronous-backend lifecycle regression. No game or audio assets.
#include <AL/al.h>
#include <AL/alc.h>
#include <chrono>
#include <thread>
int main(int argc,char**){
    auto* device=alcOpenDevice(nullptr);
    if(!device)return 1;
    auto* context=alcCreateContext(device,nullptr);
    if(!context||!alcMakeContextCurrent(context))return 2;
    std::this_thread::sleep_for(std::chrono::milliseconds(30));
    if(argc>1)return 0; // host process can terminate without explicit teardown
    alcMakeContextCurrent(nullptr);
    alcDestroyContext(context);
    if(!alcCloseDevice(device))return 3;
    return 0;
}
