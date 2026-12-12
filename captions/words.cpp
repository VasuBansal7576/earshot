/* Private QNX word experiment. No microphone, credentials, path arguments,
 * active audio queues or persistent process. Input and output are inherited. */
#include <whisper.h>
#include <secpol/secpol.h>
#include <sys/procmgr.h>
#include <sys/resource.h>
#include <unistd.h>

#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <memory>
#include <vector>

namespace {
constexpr size_t ModelBytes = 77704715;
constexpr uint32_t MaxBlocks = 1333, MaxClips = 16;
constexpr int Frames = 96;
static_assert(sizeof(float) == 4 && WHISPER_SAMPLE_RATE == 16000);

bool restrict_worker() {
    rlimit core{0, 0};
    uint32_t type = secpol_get_type_id(nullptr, "earshot_ai_t");
    if (setrlimit(RLIMIT_CORE, &core) || !type || type == SECPOL_INVALID_TYPE)
        return false;
    if (procmgr_ability(0,
                        PROCMGR_ADN_NONROOT | PROCMGR_AOP_ALLOW | PROCMGR_AOP_SUBRANGE |
                            PROCMGR_AOP_INHERIT_NO | PROCMGR_AID_SETTYPEID,
                        (uint64_t)type, (uint64_t)type, PROCMGR_AID_EOL) < 0)
        return false;
    if (setgid(65534) || setuid(65534) ||
        secpol_transition_type(nullptr, "earshot_ai_t", SECPOL_TYPE_NAME) || getuid() != 65534 ||
        getgid() != 65534)
        return false;
    fputs("QNX earshot_ai_t uid=65534 gid=65534\n", stderr);
    return true;
}

uint64_t now() {
    timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t))
        std::exit(7);
    return (uint64_t)t.tv_sec * 1000000000u + t.tv_nsec;
}

bool decode(whisper_context *ctx, std::vector<float> &samples) {
    using State = std::unique_ptr<whisper_state, decltype(&whisper_free_state)>;
    State state(whisper_init_state(ctx), whisper_free_state);
    if (!state)
        return false;
    auto p = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    p.language = "en";
    p.n_threads = 2;
    p.no_context = true;
    p.token_timestamps = true;
    p.temperature = p.temperature_inc = 0;
    p.greedy.best_of = 1;
    p.print_progress = p.print_realtime = p.print_special = p.print_timestamps = false;
    if (whisper_full_with_state(ctx, state.get(), p, samples.data(), (int)samples.size()))
        return false;
    int segments = whisper_full_n_segments_from_state(state.get());
    if (segments < 0 || segments > 32)
        return false;
    int budget = 448;
    for (int s = 0; s < segments; ++s) {
        float quiet = whisper_full_get_segment_no_speech_prob_from_state(state.get(), s);
        if (!(quiet >= 0 && quiet <= 1))
            return false;
        printf("s %.9g\n", quiet);
        int n = whisper_full_n_tokens_from_state(state.get(), s);
        if (n < 0 || n > budget)
            return false;
        budget -= n;
        for (int t = 0; t < n; ++t) {
            auto k = whisper_full_get_token_data_from_state(state.get(), s, t);
            if (k.id >= whisper_token_eot(ctx))
                continue;
            if (k.id < 0 || !(k.p >= 0 && k.p <= 1))
                return false;
            const char *word = whisper_full_get_token_text_from_state(ctx, state.get(), s, t);
            if (!word || strlen(word) > 256)
                return false;
            printf("t %lld %lld %.9g ", (long long)k.t0, (long long)k.t1, k.p);
            for (; *word; ++word)
                printf("%02x", (unsigned char)*word);
            putchar('\n');
        }
    }
    return true;
}

bool process(whisper_context *ctx) {
    uint32_t blocks;
    if (fread(&blocks, sizeof blocks, 1, stdin) != 1 || blocks < 1 || blocks > MaxBlocks)
        return false;
    std::vector<float> samples(blocks * Frames);
    double energy = 0;
    for (uint32_t i = 0; i < blocks; ++i) {
        float buf[Frames * 2];
        if (fread(buf, sizeof buf, 1, stdin) != 1)
            return false;
        for (float value : buf)
            if (!std::isfinite(value) || std::fabs(value) > 1)
                return false;
        for (uint32_t j = 0; j < Frames; ++j) {
            float value = .5f * (buf[j * 2] + buf[j * 2 + 1]);
            samples[i * Frames + j] = value;
            energy += (double)value * value;
        }
    }
    bool quiet = samples.size() < WHISPER_SAMPLE_RATE || energy < samples.size() * 1.e-6;
    printf("clip %u %d\n", blocks, quiet ? 1 : 0);
    uint64_t start = now();
    if (!quiet && !decode(ctx, samples))
        return false;
    printf("done %llu\n", (unsigned long long)(now() - start));
    return fflush(stdout) == 0;
}
} // namespace

int main() {
    alarm(180);
    if (!restrict_worker())
        return 2;
    uint32_t count;
    if (fread(&count, sizeof count, 1, stdin) != 1 || !count || count > MaxClips)
        return 3;
    std::vector<unsigned char> weights(ModelBytes);
    if (fread(weights.data(), ModelBytes, 1, stdin) != 1)
        return 3;
    whisper_log_set([](ggml_log_level, const char *, void *) {}, nullptr);
    auto p = whisper_context_default_params();
    p.use_gpu = false;
    uint64_t start = now();
    std::unique_ptr<whisper_context, decltype(&whisper_free)> ctx(
        whisper_init_from_buffer_with_params_no_state(weights.data(), weights.size(), p),
        whisper_free);
    if (!ctx)
        return 4;
    std::vector<unsigned char>().swap(weights);
    printf("model %u %llu\n", count, (unsigned long long)(now() - start));
    for (uint32_t i = 0; i < count; ++i)
        if (!process(ctx.get()))
            return 5;
    if (fgetc(stdin) != EOF || ferror(stdin))
        return 6;
    puts("complete");
    return fflush(stdout) != 0;
}
