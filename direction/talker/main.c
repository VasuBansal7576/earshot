/* Two views, one local request. This program never maps Earshot's output or control state.
 * It reads a pair of stereo segments from stdin after the policy transition, then returns
 * either one mono estimate or a refusal. The regular mixer decides what can play.
 */
#define _POSIX_C_SOURCE 200809L
#include "../front.h"
#include "features.h"
#include "speaker.h"
#include "thresholds.h"
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#ifdef __QNXNTO__
#include <secpol/secpol.h>
#include <sys/procmgr.h>
#endif

enum { CUE = 5 * SAMPLE_RATE, PERIOD = 96, DELAY = 64 };
static float stereo[2 * (LIMIT + 2 * PERIOD)], front[LIMIT + 2 * PERIOD], residual[LIMIT], cue[CUE];
static float identity[4][VOICE_SIZE];

static uint64_t now(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts))
        exit(9);
    return (uint64_t)ts.tv_sec * 1000000000ull + ts.tv_nsec;
}
static int restrict_worker(void) {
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
        secpol_transition_type(NULL, "earshot_ai_t", SECPOL_TYPE_NAME))
        return -1;
    if (getuid() != 65534 || getgid() != 65534)
        return -1;
    fprintf(stderr, "QNX earshot_ai_t uid=65534 gid=65534\n");
#else
    fprintf(stderr, "Host test\n");
#endif
    return 0;
}
static int view(int n, int group, uint64_t *filter_ns, uint64_t *voice_ns) {
    int padded = (n + DELAY + PERIOD - 1) / PERIOD * PERIOD;
    if (fread(stereo, 2 * sizeof(float), n, stdin) != (size_t)n)
        return -1;
    memset(stereo + n * 2, 0, 2 * (padded - n) * sizeof(float));
    uint64_t start = now();
    Front state;
    front_reset(&state);
    for (int i = 0; i < padded; i += PERIOD)
        if (front_block(&state, stereo + 2 * i, front + i))
            return -1;
    for (int i = 0; i < n; i++) {
        float m = (stereo[2 * i] + stereo[2 * i + 1]) * .5f;
        residual[i] = m - front[i + DELAY];
    }
    if (!group)
        memcpy(cue, front + DELAY, n * sizeof(float));
    uint64_t middle = now();
    int a = representation(front + DELAY, n, identity[group]);
    int b = representation(residual, n, identity[group + 1]);
    *filter_ns += middle - start;
    *voice_ns += now() - middle;
    if (a < 0 || b < 0)
        return -1;
    return a && b;
}

static int decide(float score[4]) {
    /* [after: residual vs sample, residual vs other, direct vs sample, direct vs other] */
    int k = score[0] >= score[2] ? 0 : 2;
    if (score[k] < MATCH_MIN || score[k] - score[k + 1] < REJECT_OTHER ||
        score[k] - score[2 - k] < REJECT_TIE)
        return 0;
    return k == 0 ? 2 : 3;
}

static int request(int diagnostics) {
    uint32_t size[2];
    if (fread(size, sizeof(uint32_t), 2, stdin) != 2)
        return 4;
    if (size[0] < 3 * SAMPLE_RATE || size[0] > CUE || size[0] % 2 || size[1] < 24000 ||
        size[1] > LIMIT || size[1] % PERIOD)
        return 4;
    uint64_t filter_ns = 0, voice_ns = 0;
    int a = view((int)size[0], 0, &filter_ns, &voice_ns);
    if (a < 0)
        return 5;
    int b = view((int)size[1], 2, &filter_ns, &voice_ns);
    if (b < 0 || fgetc(stdin) != EOF || ferror(stdin))
        return 5;
    float scores[4] = {0};
    int picked = 0;
    if (a && b) {
        scores[0] = similarity(identity[3], identity[0]);
        scores[1] = similarity(identity[3], identity[1]);
        scores[2] = similarity(identity[2], identity[0]);
        scores[3] = similarity(identity[2], identity[1]);
        picked = decide(scores);
    }
    if (diagnostics)
        fprintf(stderr,
                "{\"scores\":[%.9g,%.9g,%.9g,%.9g],\"valid\":%d,\"pick\":%d,\"filter_ns\":%" PRIu64
                ",\"voice_ns\":%" PRIu64 "}\n",
                scores[0], scores[1], scores[2], scores[3], a && b, picked, filter_ns, voice_ns);
    if (!picked)
        return 3;
    float *voice = picked == 2 ? residual : front + DELAY;
    if (!normalize_level(voice, (int)size[1]))
        return 3;
    if (fwrite(cue, sizeof(float), size[0], stdout) != size[0] ||
        fwrite(voice, sizeof(float), size[1], stdout) != size[1] || fflush(stdout))
        return 6;
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 3 || (strcmp(argv[1], "measure") && strcmp(argv[1], "match")))
        return 2;
    int diagnostics = !strcmp(argv[1], "measure");
    uint64_t start = now();
    if (!speaker_start(argv[2]))
        return 7;
    if (restrict_worker()) {
        speaker_close();
        return 8;
    }
    if (diagnostics)
        fprintf(stderr, "load_ns=%" PRIu64 "\n", now() - start);
    int status = request(diagnostics);
    speaker_close();
    return status;
}
