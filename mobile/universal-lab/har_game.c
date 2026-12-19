// Minimal C ABI used by the test application. No controller discovery or provider emulation.
#include "har_game.h"
extern bool Init(void), DeleteHM(int);
extern void Quit(void);
extern int AddParametricEffect(double*,int,double*,int,double,double,double*,int,bool);
extern bool UpdateParametricEffect(int,double*,int,double*,int,double,double,double*,int,bool);
extern void ClearOutputBuffers(bool);
extern void PlayEvent(int,double,double,double),StopEvent(int),ComputeAllEvents(double);
extern void AddTargetToEventMarshal(int,int*,int);
extern int CreateBodyPart(int,int,int,int,int,double,bool,bool,bool,int);
extern void DeleteBodyPart(int,int,int);
extern int GetOutputBufferSize(int,int,int,int,int,int,int);
extern void GetOutputBuffer(double*,int,int,int,int,int,int,int,int);

enum { LEFT = 216, RIGHT = 116, VIBRATION = 2, CLIPS = 1, PALM = 400, VALUES = 10, STRIDE = 27 };
static int ids[6], active[6], avatar[2];
static bool initialized, virtual_body;
static int last_slot, submitted;

static const Provider *device;

static int start(const Provider *provider) {
    if (initialized) return -10;
    if (!Init()) return -11;
    initialized = true;
    for (int i=0; i<6; i++) ids[i] = -1, active[i] = 0;
    last_slot = -1;
    avatar[0] = avatar[1] = -1;
    virtual_body = !provider;
    if (provider) {
        if (!provider->init()) { game_close(); return 0; }
        device = provider;
        if (!device->present()) { game_close(); return 0; }
    }
    // Offline reference endpoints only. Real device endpoints belong to a vendor provider.
    for (int i=0; !provider && i<2; i++) {
        avatar[i] = CreateBodyPart(VIBRATION, i ? RIGHT : LEFT, 1,1,1,4000,true,true,false,CLIPS);
        if (avatar[i] < 0) { game_close(); return -20-i; }
    }
    ComputeAllEvents(0);
    return 1;
}

int game_start_provider(const Provider *provider) {
    if (!provider || !provider->init || !provider->present || !provider->render || !provider->clean) return 0;
    return start(provider);
}

int game_start_offline(void) { return start(0); }

static void stop_voice(int i) {
    if (active[i]) StopEvent(ids[i]);
    active[i] = 0;
}

int game_stop(void) {
    if (!initialized) return 0;
    for (int i=0; i<6; i++) stop_voice(i);
    ClearOutputBuffers(true);
    if (device && device->present()) device->render();
    return 1;
}

// One persistent material per partial per hand. Times are seconds relative to slot start.
int game_frame(double *data, int slot) {
    if (!initialized || !data || slot <= last_slot || (device && !device->present())) goto fail;
    last_slot = slot;
    // Stop clears the buffers. Never ask HAR to backfill a long silent interval.
    double now = submitted++ * .01;
    int updated = 0;
    // Clips may select the last active voice. Submit the dominant partial last.
    for (int i=5; i>=0; i--) {
        double *voice = data + i*STRIDE;
        double *pitch = voice + VALUES, *hits = pitch + VALUES;
        if (hits[6] != 0 && hits[6] != 3 && hits[6] != 6) goto fail;
        int n = (int) hits[6];
        bool audible = n != 0;
        for (int j=1; j<VALUES; j+=2) audible |= voice[j] > 0;
        stop_voice(i);
        if (!audible) continue;
        if (ids[i] < 0) {
            ids[i] = AddParametricEffect(voice,VALUES,pitch,VALUES,30,400,hits,n,false);
            if (ids[i] < 0) goto fail;
            int target[3] = {1,PALM,i<3 ? 2 : 1}; // Operator.Plus, GroupID.Palm, Left/Right
            AddTargetToEventMarshal(ids[i],target,1);
        } else {
            if (!UpdateParametricEffect(ids[i],voice,VALUES,pitch,VALUES,30,400,hits,n,false)) goto fail;
            updated++;
        }
        PlayEvent(ids[i],-now,0,0);
        active[i] = 1;
    }
    ComputeAllEvents(now + .005);
    if (device) device->render();
    return 1 + updated;
fail:
    game_stop();
    return 0;
}

// Inspect engine-generated clips, never an actuator measurement.
int game_read(int side, double *out) {
    if (!initialized || device || (side != 0 && side != 1)) return -1;
    int bp = side ? RIGHT : LEFT;
    double buf[1024];
    out[0]=out[1]=0;
    for (int type=0; type<2; type++) {
        int n=GetOutputBufferSize(avatar[side],VIBRATION,bp,0,0,0,type);
        if (n < 0 || n > 1024) return -1;
        if (!n) continue;
        GetOutputBuffer(buf,n,avatar[side],VIBRATION,bp,0,0,0,type);
        for (int j=0; j<n; j++) if (buf[j] > out[type]) out[type]=buf[j];
    }
    return 1;
}

int game_close(void) {
    if (!initialized) return 0;
    game_stop();
    for (int i=0; i<6; i++) if (ids[i] >= 0) DeleteHM(ids[i]);
    if (virtual_body) for (int i=0; i<2; i++) if (avatar[i] >= 0) DeleteBodyPart(avatar[i],VIBRATION,i ? RIGHT : LEFT);
    bool ok = !device || device->clean();
    device = 0;
    virtual_body = false;
    for (int i=0; i<6; i++) ids[i] = active[i] = 0;
    for (int i=0; i<2; i++) avatar[i] = -1;
    Quit();
    initialized = false;

    return ok;
}

int simulate_material_restarts(void) {
    for (int i=0; i<3; i++) {
        int result = game_start_offline();
        if (result != 1) return result ? result : -10-i;
        if (!game_close()) return -20-i;
    }
    return 1;
}
