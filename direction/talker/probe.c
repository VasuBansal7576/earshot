/* Host-only numerical test. The guest executable has no vector export mode. */
#include "features.h"
#include "speaker.h"
#include <stdint.h>
#include <stdio.h>
static float signal[LIMIT], mel[NFEATURES * MEL], embedding[VOICE_SIZE];
int main(int argc, char **argv) {
    if (argc != 2 || !speaker_start(argv[1]))
        return 2;
    uint32_t n;
    while (fread(&n, sizeof(n), 1, stdin) == 1) {
        if (n > LIMIT || fread(signal, sizeof(float), n, stdin) != n)
            return 3;
        uint32_t frames = speech_features(signal, n, mel);
        int ok = representation(signal, n, embedding);
        if (ok < 0 || !!frames != ok)
            return 4;
        if (fwrite(&frames, sizeof(frames), 1, stdout) != 1)
            return 5;
        if (frames && (fwrite(mel, sizeof(float) * MEL, frames, stdout) != frames ||
                       fwrite(embedding, sizeof(float), VOICE_SIZE, stdout) != VOICE_SIZE))
            return 6;
    }
    speaker_close();
    return fflush(stdout) != 0;
}
