/* Keep the published Arm model implementation and its state layout. Only this
 * experiment exposes the big model's state, to its own process. */
#include "../models/c_infer/ai_engine.c"

float *continuation_state(void) {
    return g_model && ear_state_floats(g_model) == 109000 ? g_state : NULL;
}
