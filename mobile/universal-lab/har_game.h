#pragma once
#include <stdbool.h>
// A licensed Android provider must supply these documented callbacks. No bundled provider.
typedef struct {
    bool (*init)(void);
    bool (*present)(void);
    void (*render)(void);
    bool (*clean)(void);
} Provider;

int game_start_provider(const Provider *provider);
int game_start_offline(void);
int game_frame(double *data, int slot);
int game_read(int side, double *out);
int game_stop(void);
int game_close(void);
