/* One private recording per process. The existing QNX audio path decides
 * whether to use a prepared candidate. This helper has no output handle. */
#include "../front.h"
#include "../../models/agc.h"
#include "../../qnx/include/ai_engine.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#ifdef __QNXNTO__
#include <secpol/secpol.h>
#include <sys/procmgr.h>
#define MODEL "/data/earshot/models/big"
#else
#define MODEL "models/qnx_ort/production/big"
#endif

enum { FRAMES = 96, MAX_BLOCKS = 10000, DELAY = 64 };
/* Up to 30 seconds including one extra repeat for seamless replay. Static
 * storage also supplies one silent block to drain the first stage. */
static float stereo[MAX_BLOCKS + 1][2 * FRAMES];
static float front[(MAX_BLOCKS + 1) * FRAMES], speech[MAX_BLOCKS * FRAMES];

static int confine(void) {
#ifdef __QNXNTO__
    uint32_t type = secpol_get_type_id(NULL, "earshot_ai_t");
    if (!type || type == SECPOL_INVALID_TYPE)
        return -1;
    if (procmgr_ability(0,
                        PROCMGR_ADN_NONROOT | PROCMGR_AOP_ALLOW | PROCMGR_AOP_SUBRANGE |
                            PROCMGR_AOP_INHERIT_NO | PROCMGR_AID_SETTYPEID,
                        (uint64_t)type, (uint64_t)type, PROCMGR_AID_EOL) < 0)
        return -1;
    if (setgid(65534) || setuid(65534) ||
        secpol_transition_type(NULL, "earshot_ai_t", SECPOL_TYPE_NAME) || getuid() != 65534 ||
        getgid() != 65534)
        return -1;
    fputs("QNX earshot_ai_t uid=65534 gid=65534\n", stderr);
#else
    fputs("Host reference\n", stderr);
#endif
    return 0;
}

static uint64_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000u + t.tv_nsec;
}

static int separate(uint32_t blocks) {
    EarshotAGC agc;
    earshot_agc_init(&agc, .00517173);
    double previous = 1;
    ai_reset();
    for (uint32_t b = 0; b < blocks; b++) {
        float input[2 * FRAMES], scaled[2 * FRAMES];
        float *out = speech + b * FRAMES;
        for (int i = 0; i < 2 * FRAMES; i++)
            input[i] = .875f * front[b * FRAMES + DELAY + i / 2] + .125f * stereo[b][i];
        double gain = earshot_agc_process(&agc, input, scaled);
        if (ai_step(scaled, out))
            return -1;
        for (int i = 0; i < FRAMES; i++) {
            out[i] /= (float)(i < DELAY ? previous : gain);
            if (!isfinite(out[i]) || fabsf(out[i]) > 1)
                return -1;
        }
        previous = gain;
    }
    memset(speech, 0, DELAY * sizeof(float));
    return 0;
}

/* Little-endian uint32 block count followed by exactly that many float32
 * stereo blocks. Return two mono estimates each delayed by 64 frames. */
int main(void) {
    if (ai_init(MODEL) || confine())
        return 2;
    uint32_t n;
    if (fread(&n, sizeof n, 1, stdin) != 1 || n < 1 || n > MAX_BLOCKS ||
        fread(stereo, sizeof(stereo[0]), n, stdin) != n || fgetc(stdin) != EOF || ferror(stdin))
        return 3;
    uint64_t start = now();
    Front state;
    front_reset(&state);
    for (uint32_t b = 0; b <= n; b++)
        if (front_block(&state, stereo[b], front + b * FRAMES))
            return 4;
    uint64_t split = now();
    if (separate(n))
        return 5;
    uint64_t end = now();
    if (fwrite(front, sizeof(float), n * FRAMES, stdout) != n * FRAMES ||
        fwrite(speech, sizeof(float), n * FRAMES, stdout) != n * FRAMES || fflush(stdout))
        return 6;
    fprintf(stderr, "blocks=%" PRIu32 " front_ns=%" PRIu64 " speech_ns=%" PRIu64 "\n", n,
            split - start, end - split);
    return 0;
}
