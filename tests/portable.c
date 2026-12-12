/* Native oracle for the portable browser render. The mute cases also run
 * through the independent alarm harness used by the evaluation. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern void route(const float *, float *, int *, int);
extern void reset_engine(int profile, float speech_db, float rest_db, int horn);
extern int process_block(int source, int corrections);
extern float *input_ptr(void), *output_ptr(void), *speech_ptr(void), *extra_ptr(void);
extern float reduction(void);

int main(void) {
    int32_t settings[5];
    while (fread(settings, sizeof(settings), 1, stdin) == 1) {
        int n = settings[0], profile = settings[1], speech = settings[2], rest = settings[3];
        int horn = settings[4];
        if (n < 1 || n > 5000)
            return 1;
        const size_t len = n * 192 * sizeof(float);
        float *x = malloc(len), *y = malloc(len);
        int *classes = malloc(n * sizeof(int));
        if (!x || !y || !classes || fread(x, len, 1, stdin) != 1)
            return 2;
        if (!profile && !horn && speech == -60 && rest == -60)
            route(x, y, classes, n);
        reset_engine(profile, speech, rest, horn);
        for (int i = 0; i < n; i++) {
            memcpy(input_ptr(), x + i * 192, 192 * sizeof(float));
            if (speech != rest && (fread(speech_ptr(), sizeof(float), 96, stdin) != 96 ||
                                   fread(extra_ptr(), sizeof(float), 96, stdin) != 96))
                return 3;
            int label = process_block(2, speech != rest);
            float db = reduction();
            if (!profile && !horn && speech == -60 && rest == -60 &&
                (classes[i] != label || memcmp(output_ptr(), y + i * 192, 192 * sizeof(float)) != 0))
                return 4;
            if (fwrite(&label, sizeof(label), 1, stdout) != 1 ||
                fwrite(&db, sizeof(db), 1, stdout) != 1 ||
                fwrite(output_ptr(), sizeof(float), 192, stdout) != 192)
                return 5;
        }
        free(x);
        free(y);
        free(classes);
    }
    return ferror(stdin) || ferror(stdout);
}
