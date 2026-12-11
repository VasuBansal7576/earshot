#ifndef EARSHOT_CORE_COMMON_H
#define EARSHOT_CORE_COMMON_H
#ifdef __FAST_MATH__
#error "Earshot requires IEEE NaN/Inf semantics; do not use -ffast-math"
#endif
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#define ES_FRAMES 96
#define ES_CHANNELS 2
#define ES_SAMPLES 192
#define ES_RATE 16000
#define ES_PI 3.14159265358979323846
static inline double es_clamp(double x, double lo, double hi) {
    return fmax(lo, fmin(hi, x));
}
static inline double es_db(double x) {
    return 20.0 * log10(fmax(x, 1e-300));
}
static inline double es_gain(double db) {
    return pow(10.0, db / 20.0);
}
static inline double es_finite(double x) {
    return isfinite(x) ? x : 0.0;
}
#endif
