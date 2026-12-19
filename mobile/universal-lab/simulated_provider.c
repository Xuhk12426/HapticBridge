// Test only. Verify the documented callback sequence against HAR, without device access.
#include "har_game.h"

static int live, renders, cleanups;
extern int CreateBodyPart(int,int,int,int,int,double,bool,bool,bool,int);
static bool init(void) {
    return CreateBodyPart(2,216,1,1,1,4000,true,true,false,1) >= 0 &&
           CreateBodyPart(2,116,1,1,1,4000,true,true,false,1) >= 0;
}
static bool present(void) { return live != 0; }
static bool clean(void) { cleanups++; return true; }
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
