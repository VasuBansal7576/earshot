#include "front.h"
#include <stdint.h>

static Front state;
static float room[192], output[96];
#define EXPORT(name) __attribute__((export_name(#name)))
EXPORT(room_ptr) uintptr_t room_ptr(void) {
    return (uintptr_t)room;
}
EXPORT(estimate_ptr) uintptr_t estimate_ptr(void) {
    return (uintptr_t)output;
}
EXPORT(clear_front) void clear_front(void) {
    front_reset(&state);
}
EXPORT(run_front) int run_front(void) {
    return front_block(&state, room, output);
}
EXPORT(strength) float strength(void) {
    return state.strength;
}
