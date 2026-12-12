/* Bounded, one-request-at-a-time inference. On QNX the model has the
 * existing AI policy, an unprivileged uid and only inherited stdio. */
#include "front.h"
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#ifdef __QNXNTO__
#include <secpol/secpol.h>
#include <sys/procmgr.h>
#endif

static int enter(void) {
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
    fprintf(stderr, "Host reference\n");
#endif
    return 0;
}

static uint64_t now(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts))
        exit(6);
    return (uint64_t)ts.tv_sec * 1000000000ull + ts.tv_nsec;
}

static int copy(int fd, void *data, size_t size, int output) {
    unsigned char *bytes = data;
    size_t pos = 0;
    while (pos < size) {
        ssize_t n = output ? write(fd, bytes + pos, size - pos) : read(fd, bytes + pos, size - pos);
        if (n < 0 && errno == EINTR)
            continue;
        if (!n && !pos && !output)
            return 0;
        if (n <= 0)
            return -1;
        pos += (size_t)n;
    }
    return 1;
}

int main(int argc, char **argv) {
    if (argc != 2 || (strcmp(argv[1], "stream") && strcmp(argv[1], "measure")))
        return 2;
    int measure = !strcmp(argv[1], "measure");
    if (enter()) {
        fputs("Cannot enter restricted AI type. No samples accepted.\n", stderr);
        return 3;
    }
    Front state;
    front_reset(&state);
    float input[192], output[96];
    uint64_t count = 0;
    for (;;) {
        int got = copy(STDIN_FILENO, input, sizeof(input), 0);
        if (!got)
            break;
        if (got < 0)
            return 4;
        uint64_t start = measure ? now() : 0;
        if (front_block(&state, input, output))
            return 5;
        uint64_t elapsed = measure ? now() - start : 0;
        if (copy(STDOUT_FILENO, output, sizeof(output), 1) < 0 ||
            (measure && copy(STDOUT_FILENO, &elapsed, sizeof(elapsed), 1) < 0))
            return 7;
        count++;
    }
    fprintf(stderr, "completed=%" PRIu64 "\n", count);
    return 0;
}
