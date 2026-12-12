/* Offline single-owner test of the real mute path. No IPC, device or clock.
 * Binary streams use little-endian AArch64, with one clip per request. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#ifdef __QNXNTO__
#include <secpol/secpol.h>
#include <sys/procmgr.h>
#include <unistd.h>
#endif

enum { STEP = 96, DELAY = 64, MAX = 16000 * 31, MAX_STEPS = (MAX + STEP - 1) / STEP };
static int16_t audio[MAX];
static uint8_t codes[MAX_STEPS];
float *input_ptr(void);
float *output_ptr(void);
void reset_engine(int, float, float, int);
int process_block(int, int);

static int apply(uint32_t id, uint32_t n, unsigned mode) {
    uint32_t count = (n + STEP - 1) / STEP;
    float scale = mode == 1 ? 1.0f / 262144 : 1.0f / 32768;
    double input = 0, output = 0, opened = 0, peak = 0;
    float *room = input_ptr(), *result = output_ptr();
    reset_engine(0, -60, -60, mode == 2);
    for (uint32_t k = 0; k <= count; k++) {
        for (uint32_t j = 0; j < STEP; j++) {
            uint32_t t = k * STEP + j;
            room[2 * j] = room[2 * j + 1] = t < n ? audio[t] * scale : 0;
        }
        int code = process_block(2, 0);
        if (code < 0 || code > 5)
            return 10;
        if (k < count)
            codes[k] = (uint8_t)code;
        for (int j = 0; j < STEP; j++) {
            int t = (int)k * STEP + j - DELAY;
            double left = result[2 * j], right = result[2 * j + 1];
            if (!isfinite(left) || !isfinite(right))
                return 11;
            peak = fmax(peak, fmax(fabs(left), fabs(right)));
            if (t < 0 || (uint32_t)t >= n)
                continue;
            double x = audio[t] * scale;
            input += x * x;
            if (code)
                opened += x * x;
            output += (left * left + right * right) / 2;
        }
    }
    uint32_t header[] = {id, n, count, mode};
    double energy[] = {input, opened, output, peak};
    if (fwrite(header, sizeof(header), 1, stdout) != 1 ||
        fwrite(energy, sizeof(energy), 1, stdout) != 1 || fwrite(codes, 1, count, stdout) != count)
        return 12;
    return 0;
}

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

int main(void) {
    if (confine())
        return 7;
    uint32_t item[2], previous = 0;
    if (fwrite("EAR1", 1, 4, stdout) != 4)
        return 1;
    for (;;) {
        size_t got = fread(item, 1, sizeof(item), stdin);
        if (!got && feof(stdin))
            break;
        if (got != sizeof(item))
            return 2;
        uint32_t id = item[0], n = item[1];
        if (!n || n > MAX || id <= previous)
            return 3;
        previous = id;
        if (fread(audio, sizeof(int16_t), n, stdin) != n)
            return 4;
        for (uint32_t j = 0; j < n; j++)
            if (audio[j] > 8192 || audio[j] < -8192)
                return 5;
        for (unsigned m = 0; m < 3; m++) {
            int err = apply(id, n, m);
            if (err)
                return err;
        }
    }
    return previous && !fflush(stdout) ? 0 : 6;
}
