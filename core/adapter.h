#ifndef EARSHOT_CORE_ADAPTER_H
#define EARSHOT_CORE_ADAPTER_H
/* These are the authoritative process ABI declarations, not duplicate structs. */
#include "../qnx/include/pipeline.h"
#include "../qnx/include/safety_engine.h"
/* Call init before processing. One instance per process, single calling thread.
 * Configure only at block boundaries on the output thread. Profile FIRs are
 * cached at init; configure does no FIR design, allocation or OS calls.
 * Fit aliases sloping and sloping_hf both select the source sloping_hf profile.
 * AI audio is already inverse-AGC restored with timestamp-aligned gains. */
#endif
