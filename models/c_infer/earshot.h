#ifndef EARSHOT_C11_H
#define EARSHOT_C11_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Exact big/last or small/last, speech one-hot index17. Model holds borrowed
 * pointers into an immutable, 4-byte aligned blob; keep blob alive. LE f32 hosts.
 * One state and one workspace per stream. No allocation, locks, global mutable
 * state, threads, FFT library, BLAS or runtime dependency in this API. */
typedef struct EarModel EarModel;
size_t ear_model_bytes(void);
int ear_init(void *model_memory, size_t memory_bytes, const void *blob, size_t blob_bytes);
size_t ear_state_floats(const EarModel *m);
size_t ear_workspace_bytes(const EarModel *m);
void ear_reset(const EarModel *m, float *state);
/* Planar input [left96,right96], mono output96. State order is the manifest's
 * common.StreamingStep order. Input/output state may alias; workspace must be
 * disjoint. For a finite input and valid state, returns zero. No AGC inside:
 * caller supplies gain-normalized input and performs aligned gain restoration.
 * Startup output has the same explicit 64-sample delay as StreamingStep. */
int ear_step(const EarModel *m, const float input[192], const float *state_in,
             float output[96], float *state_out, void *workspace);
#ifdef __cplusplus
}
#endif
#endif
