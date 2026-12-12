/* Private Arm experiment. Only the main worker accesses this tail. The ordinary
 * result ring retains the same offsets. The two workers never share a journal. */
#ifndef EARSHOT_JOURNAL_H
#define EARSHOT_JOURNAL_H

#include "runtime.h"
#include "agc.h"
#include <math.h>
#include <stddef.h>
#include <string.h>

enum { CONTEXT_FLOATS = 109000, PERIOD = 8, MAX_AGE = 48, MAX_STEPS = 72 };
#define CATCH_NS UINT64_C(230000000)
#define FRESH_NS UINT64_C(500000000)
#define JOURNAL_FORMAT UINT64_C(0x45524a3030303031)

typedef struct {
    uint64_t id, seq, stamp, arrival;
    unsigned session, pid;
    EarshotAGC level;
    double previous_gain; /* the same multiplier covers all 64 delayed frames */
    float state[CONTEXT_FLOATS];
} Context;

typedef struct {
    Context data;
    uint64_t check;
} Page;

typedef struct {
    audio_ring results;
    uint64_t format;
    _Atomic unsigned selected; /* 0 = empty, 1 or 2 = last complete page */
    Page pages[2];
} Journal;

_Static_assert(offsetof(Journal, results) == 0, "ring prefix");
_Static_assert(sizeof(Context) % 8 == 0 && sizeof(float) == 4, "state layout");
_Static_assert(MAX_AGE < ES_RING && ATOMIC_INT_LOCK_FREE == 2, "ring protocol");

#endif
