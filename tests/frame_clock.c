/* Deterministic stress of the exact release policy compiled for QNX.
 * Simulate a range of stall durations at sub-period resolution. */
#include "../qnx/audio/frame_clock.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    const uint64_t start = 9317594939000ull, period = 6000000;
    unsigned cases = 0;
    for (uint64_t slip = 0; slip <= period * 100; slip += 125000) {
        uint64_t late = start + slip;
        for (unsigned j = 1; j <= 402; j++) {
            uint64_t ideal = start + j * period;
            uint64_t result = release_at(start, j, late);
            assert(result >= ideal && result - late >= 4500000 && result - late <= period);
            if (j * 1500000ull >= slip)
                assert(result == ideal);
            late = result;
        }
        ++cases;
    }
    printf("%u simulated delays from 0 to 600 ms recovered without shortening a slot below 4.5 ms.\n", cases);
    return 0;
}
