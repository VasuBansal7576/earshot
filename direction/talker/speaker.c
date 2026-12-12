/* Offline verification of a short cue. Single worker, single ONNX session. */
#include "features.h"
#include "speaker.h"
#include <math.h>
#include <onnxruntime_c_api.h>
#include <stdio.h>

static const OrtApi *api;
static OrtEnv *env;
static OrtSession *session;
static OrtMemoryInfo *memory;
static OrtSessionOptions *options;
static float features[NFEATURES * MEL];

static int failed(OrtStatus *status) {
    if (!status)
        return 0;
    fprintf(stderr, "ORT initialization or inference failed (%d)\n",
            (int)api->GetErrorCode(status));
    api->ReleaseStatus(status);
    return 1;
}
void speaker_close(void) {
    if (session)
        api->ReleaseSession(session);
    if (memory)
        api->ReleaseMemoryInfo(memory);
    if (options)
        api->ReleaseSessionOptions(options);
    if (env)
        api->ReleaseEnv(env);
    session = NULL;
    memory = NULL;
    options = NULL;
    env = NULL;
}

int speaker_start(const char *path) {
    api = OrtGetApiBase()->GetApi(ORT_API_VERSION);
    if (!api)
        return 0;
    if (failed(api->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "follow", &env)) ||
        failed(api->CreateSessionOptions(&options)) ||
        failed(api->SetIntraOpNumThreads(options, 1)) ||
        failed(api->SetInterOpNumThreads(options, 1)) ||
        failed(api->SetSessionExecutionMode(options, ORT_SEQUENTIAL)) ||
        failed(api->SetSessionGraphOptimizationLevel(options, ORT_ENABLE_ALL)) ||
        failed(api->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &memory)) ||
        failed(api->CreateSession(env, path, options, &session))) {
        speaker_close();
        return 0;
    }
    return 1;
}

int representation(const float *signal, int n, float out[VOICE_SIZE]) {
    int rows = speech_features(signal, n, features);
    if (!rows)
        return 0;
    const int64_t dims[] = {1, rows, MEL};
    const int64_t shape[] = {1, VOICE_SIZE};
    const char *input = "input_features", *output = "last_hidden_state";
    OrtValue *data = NULL, *result = NULL;
    int error =
        failed(api->CreateTensorWithDataAsOrtValue(memory, features,
                                                   (size_t)rows * MEL * sizeof(float), dims, 3,
                                                   ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &data)) ||
        failed(api->CreateTensorWithDataAsOrtValue(memory, out, VOICE_SIZE * sizeof(float), shape,
                                                   2, ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,
                                                   &result)) ||
        failed(api->Run(session, NULL, &input, (const OrtValue *const *)&data, 1, &output, 1,
                        &result));
    if (result)
        api->ReleaseValue(result);
    if (data)
        api->ReleaseValue(data);
    if (error)
        return -1;
    double energy = 0;
    for (int i = 0; i < VOICE_SIZE; i++)
        energy += (double)out[i] * out[i];
    if (!isfinite(energy) || energy < 1.e-16)
        return 0;
    float norm = (float)(1. / sqrt(energy));
    for (int i = 0; i < VOICE_SIZE; i++)
        out[i] *= norm;
    return 1;
}

float similarity(const float a[VOICE_SIZE], const float b[VOICE_SIZE]) {
    double s = 0;
    for (int i = 0; i < VOICE_SIZE; i++)
        s += (double)a[i] * b[i];
    return (float)s;
}
