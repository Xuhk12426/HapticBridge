// Test only. Verify the documented callback sequence against HAR, without device access.
#include "har_game.h"

static int live, renders, cleanups;
static int avatars[2] = {-1, -1};
extern int CreateBodyPart(int,int,int,int,int,double,bool,bool,bool,int);
extern void DeleteBodyPart(int,int,int);
static void delete_bodies(void) {
    for (int i=0; i<2; i++) if (avatars[i] >= 0) {
        DeleteBodyPart(avatars[i],2,i ? 116 : 216);
        avatars[i] = -1;
    }
}
static bool init(void) {
    for (int i=0; i<2; i++) {
        avatars[i] = CreateBodyPart(2,i ? 116 : 216,1,1,1,4000,true,true,false,1);
        if (avatars[i] < 0) { delete_bodies(); return false; }
    }
    return true;
}
static bool present(void) { return live != 0; }
static bool clean(void) { delete_bodies(); cleanups++; return true; }
static void render(void) { renders++; }
static const Provider fake = {init, present, render, clean};

int simulate_provider(double *data) {
    live = 1;
    if (!game_start_provider(&fake) || !game_frame(data,0) || renders != 1) return -1;
    live = 0;
    if (game_frame(data,1) || renders != 1) return -2;
    live = 1;
    if (!game_frame(data,2) || renders != 2) return -3;
    if (!game_close() || cleanups != 1 || renders != 3) return -4;
    return 1;
}
