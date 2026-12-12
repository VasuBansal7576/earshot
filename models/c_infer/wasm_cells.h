/* WebAssembly-only LSTM activations. The guest uses ONNX Runtime.
 * All four lanes represent independent hidden units within one frame.
 * Evaluate exp on [-ln(2)/2, ln(2)/2] then scale using an exact power of 2.
 * Outside +/-86 the smaller sigmoid tail is already below 5e-38. */
#ifndef EARSHOT_WASM_CELLS_H
#define EARSHOT_WASM_CELLS_H
#include <wasm_simd128.h>

typedef float V4 __attribute__((vector_size(16)));
static inline V4 splat(float x) { return (V4)wasm_f32x4_splat(x); }
static inline V4 load4(const float *p) { return (V4)wasm_v128_load(p); }

static inline V4 exp4(V4 z) {
    v128_t clipped = wasm_f32x4_pmin(wasm_f32x4_splat(86.f),
                         wasm_f32x4_pmax(wasm_f32x4_splat(-86.f), (v128_t)z));
    V4 n = (V4)wasm_f32x4_nearest((v128_t)((V4)clipped * splat(1.44269504089f)));
    // Split log(2). The high component times any integer in [-125,125] is exact.
    V4 x = ((V4)clipped - n*splat(.693359375f)) + n*splat(.00021219444005469f);
    V4 x2 = x*x;
    V4 a = splat(1.f) + x;
    V4 b = splat(.5f) + x*splat(1.f/6.f);
    V4 c = splat(1.f/24.f) + x*splat(1.f/120.f);
    V4 d = splat(1.f/720.f) + x*splat(1.f/5040.f);
    V4 p = (a + x2*b) + (x2*x2)*(c + x2*d);
    v128_t exponent = wasm_i32x4_add(wasm_i32x4_trunc_sat_f32x4((v128_t)n), wasm_i32x4_splat(127));
    return p*(V4)wasm_i32x4_shl(exponent,23);
}

static inline V4 sigmoid4(V4 x) {
    return splat(1.f)/(splat(1.f)+exp4(-x));
}

static inline V4 tanh4(V4 x) {
    V4 e = exp4(splat(-2.f) * (V4)wasm_f32x4_abs((v128_t)x));
    V4 y = (splat(1.f)-e)/(splat(1.f)+e);
    return (V4)wasm_v128_bitselect((v128_t)x,(v128_t)y,wasm_i32x4_splat(INT32_MIN));
}

static inline void update_cell(const float *a, const float *b, float *h, float *c) {
    for (int i=0; i<H; i+=4) {
        V4 input = sigmoid4(load4(a+i)+load4(b+i));
        V4 forget = sigmoid4(load4(a+H+i)+load4(b+H+i));
        V4 candidate = tanh4(load4(a+2*H+i)+load4(b+2*H+i));
        V4 output = sigmoid4(load4(a+3*H+i)+load4(b+3*H+i));
        V4 next = forget*load4(c+i) + input*candidate;
        wasm_v128_store(c+i,(v128_t)next);
        wasm_v128_store(h+i,(v128_t)(output*tanh4(next)));
    }
}
#endif
