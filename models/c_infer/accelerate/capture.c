/* Measure uninterrupted C speech steps. Emit all timings, audio and final
 * state after the last step, so the consumer can compare without live I/O. */
#define _POSIX_C_SOURCE 200809L
#include "../earshot.h"
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static void *read_file(const char *path, size_t *bytes) {
    FILE *f = fopen(path, "rb");
    if (!f || fseek(f, 0, SEEK_END))
        return NULL;
    long size = ftell(f);
    if (size <= 0 || size > 32 * 1024 * 1024)
        return NULL;
    rewind(f);
    *bytes = (size_t)size;
    void *data = malloc(*bytes);
    if (!data || fread(data, 1, *bytes, f) != *bytes)
        return NULL;
    fclose(f);
    return data;
}

static uint64_t now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t))
        exit(3);
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

int main(int argc, char **argv) {
    if (argc != 4)
        return 2;
    char *end = NULL;
    long n = strtol(argv[3], &end, 10);
    if (*end || n < 1 || n > 100000)
        return 2;
    size_t nb = 0, nx = 0;
    void *blob = read_file(argv[1], &nb);
    float *x = read_file(argv[2], &nx);
    EarModel *m = malloc(ear_model_bytes());
    if (!blob || !x || !m || nx != 2000 * 192 * sizeof(float) ||
        ear_init(m, ear_model_bytes(), blob, nb))
        return 2;
    const size_t states = ear_state_floats(m);
    float *s = calloc(states, sizeof(float));
    void *work = malloc(ear_workspace_bytes(m));
    float *out = calloc((size_t)n * 96, sizeof(float));
    uint64_t *time_ns = calloc(n, sizeof(uint64_t));
    if (!s || !work || !out || !time_ns)
        return 2;
    for (int i = 0; i < n; i++) {
        const float *hop = x + (i % 2000) * 192;
        float *y = out + i * 96;
        const uint64_t start = now();
        if (ear_step(m, hop, s, y, s, work))
            return 3;
        time_ns[i] = now() - start;
        for (int k = 0; k < 96; k++)
            if (!isfinite(y[k]))
                return 4;
    }
    for (size_t k = 0; k < states; k++)
        if (!isfinite(s[k]))
            return 4;
    float *reset = malloc(states * sizeof(float));
    if (!reset)
        return 2;
    memcpy(reset, s, states * sizeof(float));
    ear_reset(m, reset);
    for (int i = 0; i < n && i < 100; i++) {
        float y[96];
        if (ear_step(m, x + i * 192, reset, y, reset, work) || memcmp(y, out + i * 96, sizeof(y)))
            return 5;
    }
    uint32_t header[] = {0x41524d31, (uint32_t)n, (uint32_t)states, (uint32_t)ear_model_bytes(),
                         (uint32_t)ear_workspace_bytes(m)};
    if (fwrite(header, 1, sizeof(header), stdout) != sizeof(header) ||
        fwrite(time_ns, sizeof(uint64_t), n, stdout) != (size_t)n ||
        fwrite(out, 96 * sizeof(float), n, stdout) != (size_t)n ||
        fwrite(s, sizeof(float), states, stdout) != states || fflush(stdout))
        return 6;
    free(reset);
    free(time_ns);
    free(out);
    free(s);
    free(work);
    free(blob);
    free(x);
    free(m);
    return 0;
}
