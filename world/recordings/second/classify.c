/* One local YAMNet worker for a fixed file replay. Trust the checked model
 * only. Enter the restricted role before reading any audio. This program
 * never attaches to the running mix and never writes to a sound device. */
#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <math.h>
#include <onnxruntime_c_api.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifdef __QNXNTO__
#include <secpol/secpol.h>
#include <sys/procmgr.h>
#include <unistd.h>
#endif

enum { WINDOW = 15600, STEP = 3840, CLASSES = 521, SELECTED = 7, MAX_COUNT = 16000 * 3600 };
static const unsigned int selected[SELECTED] = {317, 318, 319, 390, 391, 302, 312};
static const OrtApi *api;
static OrtEnv *env;
static OrtSessionOptions *options;
static OrtSession *session;
static OrtMemoryInfo *memory;
static OrtValue *input, *output;
static float wave[WINDOW], scores[CLASSES];

static uint64_t now(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts))
        exit(10);
    return (uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec;
}

static int failed(OrtStatus *err) {
    if (!err)
        return 0;
    fprintf(stderr, "YAMNet ORT error %d: %s\n", api->GetErrorCode(err), api->GetErrorMessage(err));
    api->ReleaseStatus(err);
    return 1;
}

static int start(const char *path) {
    const int64_t shape[] = {1, 1, WINDOW}, size[] = {1, CLASSES};
    api = OrtGetApiBase()->GetApi(ORT_API_VERSION);
    return !api || failed(api->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "second", &env)) ||
           failed(api->CreateSessionOptions(&options)) ||
           failed(api->SetIntraOpNumThreads(options, 1)) ||
           failed(api->SetInterOpNumThreads(options, 1)) ||
           failed(api->SetSessionExecutionMode(options, ORT_SEQUENTIAL)) ||
           failed(api->SetSessionGraphOptimizationLevel(options, ORT_ENABLE_ALL)) ||
           failed(api->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &memory)) ||
           failed(api->CreateSession(env, path, options, &session)) ||
           failed(api->CreateTensorWithDataAsOrtValue(memory, wave, sizeof(wave), shape, 3,
                                                      ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,
                                                      &input)) ||
           failed(api->CreateTensorWithDataAsOrtValue(memory, scores, sizeof(scores), size, 2,
                                                      ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,
                                                      &output));
}

static void close_model(void) {
    if (input)
        api->ReleaseValue(input);
    if (output)
        api->ReleaseValue(output);
    if (session)
        api->ReleaseSession(session);
    if (options)
        api->ReleaseSessionOptions(options);
    if (memory)
        api->ReleaseMemoryInfo(memory);
    if (env)
        api->ReleaseEnv(env);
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
        secpol_transition_type(NULL, "earshot_ai_t", SECPOL_TYPE_NAME) || getuid() != 65534 ||
        getgid() != 65534)
        return -1;
    fputs("QNX earshot_ai_t uid=65534 gid=65534\n", stderr);
#else
    fputs("Host test\n", stderr);
#endif
    return 0;
}

static int run(int verbose) {
    const char *feature = "wave", *result = "scores";
    uint32_t previous = 0;
    uint64_t total = 0, windows = 0;
    uint32_t width = verbose ? CLASSES : SELECTED;
    if (fwrite("EAR2", 1, 4, stdout) != 4 || fwrite(&width, sizeof(width), 1, stdout) != 1)
        return 11;
    for (;;) {
        uint32_t header[2];
        size_t got = fread(header, 1, sizeof(header), stdin);
        if (!got && feof(stdin))
            break;
        if (got != sizeof(header))
            return 12;
        uint32_t id = header[0], n = header[1];
        if (id <= previous || n == 0 || n > MAX_COUNT)
            return 13;
        total += n;
        if (total > UINT64_C(16000) * 3600 * 10 || (verbose && total > 16000 * 60))
            return 14;
        previous = id;
        memset(wave, 0, sizeof(wave));
        if (fwrite(header, sizeof(header), 1, stdout) != 1)
            return 15;
        while (n) {
            float next[STEP];
            unsigned count = n < STEP ? n : STEP;
            if (fread(next, sizeof(float), count, stdin) != count)
                return 16;
            n -= count;
            for (unsigned j = 0; j < count; j++)
                if (!isfinite(next[j]) || fabsf(next[j]) > 16.0f)
                    return 17;
            /* Read the tail for integrity. Never synthesize future samples. */
            if (count < STEP)
                break;
            uint64_t t = now();
            memmove(wave, wave + STEP, sizeof(float) * (WINDOW - STEP));
            memcpy(wave + WINDOW - STEP, next, sizeof(next));
            if (failed(api->Run(session, NULL, &feature, (const OrtValue *const *)&input, 1,
                                &result, 1, &output)))
                return 18;
            float chosen[SELECTED];
            for (unsigned j = 0; j < CLASSES; j++)
                if (!isfinite(scores[j]) || scores[j] < 0 || scores[j] > 1)
                    return 19;
            for (unsigned j = 0; j < SELECTED; j++)
                chosen[j] = scores[selected[j]];
            uint64_t elapsed = now() - t;
            if (fwrite(&elapsed, sizeof(elapsed), 1, stdout) != 1 ||
                fwrite(verbose ? scores : chosen, sizeof(float), width, stdout) != width)
                return 20;
            windows++;
        }
    }
    if (!previous || ferror(stdin) || fflush(stdout))
        return 21;
    fprintf(stderr, "frames=%" PRIu64 " windows=%" PRIu64 "\n", total, windows);
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 3 || (strcmp(argv[1], "reference") && strcmp(argv[1], "events")))
        return 1;
    uint64_t t = now();
    int status = start(argv[2]) ? 2 : 0;
    if (!status && restrict_worker())
        status = 3;
    if (!status) {
        fprintf(stderr, "load_ns=%" PRIu64 "\n", now() - t);
        status = run(!strcmp(argv[1], "reference"));
    }
    close_model();
    return status;
}
