#include <stdbool.h>
extern bool Init(void);
extern void Quit(void);
int simulate_engine_restarts(void) {
 for (int i=0; i<3; i++) { if (!Init()) return -1-i; Quit(); }
 return 1;
}
