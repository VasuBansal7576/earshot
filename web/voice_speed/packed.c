/* Adapt the measured four-lane Arm data layout to ordinary Wasm SIMD.
 * Keep this translation local to the browser. The Arm source is also the
 * reference for a sealed study. We include the unchanged model here.
 *
 * In this translation all multiply-adds are TWO separate operations, so
 * rounding order matches the previous browser code exactly. No ARM library,
 * relaxed SIMD, untrusted instructions or feature emulation at load time. */
#if !defined(EAR_TILED_BROWSER) || !defined(__wasm_simd128__) || defined(__wasm_relaxed_simd__)
#error Build with web/voice_speed/build.sh
#endif
#include <wasm_simd128.h>

typedef v128_t float32x4_t;
typedef v128_t int32x4_t;
#define vld1q_f32 wasm_v128_load
#define vst1q_f32 wasm_v128_store
#define vdupq_n_f32 wasm_f32x4_splat
#define vdupq_n_s32 wasm_i32x4_splat
#define vdupq_n_u32 wasm_u32x4_splat
#define vaddq_f32 wasm_f32x4_add
#define vsubq_f32 wasm_f32x4_sub
#define vmulq_f32 wasm_f32x4_mul
#define vdivq_f32 wasm_f32x4_div
#define vnegq_f32 wasm_f32x4_neg
#define vabsq_f32 wasm_f32x4_abs
#define vmaxq_f32 wasm_f32x4_pmax
#define vminq_f32 wasm_f32x4_pmin
#define vrndnq_f32 wasm_f32x4_nearest
#define vcvtq_s32_f32 wasm_i32x4_trunc_sat_f32x4
#define vaddq_s32 wasm_i32x4_add
#define vshlq_n_s32 wasm_i32x4_shl
#define vreinterpretq_f32_s32(x) (x)
#define vbslq_f32(mask, a, b) wasm_v128_bitselect(a, b, mask)

static inline v128_t vmulq_n_f32(v128_t v, float x) {
    return wasm_f32x4_mul(v, wasm_f32x4_splat(x));
}
static inline v128_t vfmaq_f32(v128_t acc, v128_t a, v128_t b) {
    return wasm_f32x4_add(acc, wasm_f32x4_mul(a, b));
}
static inline v128_t vfmaq_n_f32(v128_t acc, v128_t a, float b) {
    return wasm_f32x4_add(acc, vmulq_n_f32(a, b));
}
static inline v128_t vfmsq_n_f32(v128_t acc, v128_t a, float b) {
    return wasm_f32x4_sub(acc, vmulq_n_f32(a, b));
}
#define vmlaq_n_f32 vfmaq_n_f32

/* Select native_cells.h rather than defining a second packed recurrence.
 * EAR_SCALAR_ACTIVATIONS suppresses the separate wasm_cells.h inclusion.
 * EAR_FAST_NEON still selects the vector activations in native_cells.h. */
#define EAR_SCALAR_ACTIVATIONS 1
#define EAR_NEON 1
#define EAR_FAST_NEON 1
#include "../../models/c_infer/earshot.c"
