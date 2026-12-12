/* SPDX-License-Identifier: GPL-2.0-or-later
 * Inject counter samples into the same recorder that is compiled in QEMU.
 * This control needs no VM or access to the macOS scheduling APIs. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef struct { int cpu_index; } CPUState;
static struct { uint64_t vtimer_offset; } test_state, *hvf_state = &test_state;
static uint64_t ticks;
static uint64_t hvf_vtimer_val_raw(void)
{
    return ticks;
}
#include "observer.h"

int main(int argc, char **argv)
{
    assert(argc == 2);
    assert(setenv("EARSHOT_VIRTUAL_CLOCK", argv[1], 1) == 0);
    assert(sizeof(EsLog) == (20 + 4 * ES_CAPACITY) * 8);
    CPUState other = {1}, cpu = {0};
    test_state.vtimer_offset = 123;
    mach_timebase_info_data_t base;
    assert(mach_timebase_info(&base) == KERN_SUCCESS);
    uint64_t floor = (2000000ULL * base.denom + base.numer - 1) / base.numer;
    ticks = 12 * floor;
    es_region(&other, ES_HVF, 0);
    assert(access(argv[1], F_OK) != 0);
    es_region(&cpu, ES_HVF, 0);
    ticks += floor - 1;
    es_region(&cpu, ES_EXIT_LOCK, 0);
    ticks += floor;
    es_region(&cpu, ES_OTHER, 0);
    ticks += 1;
    es_region(&cpu, ES_TIMER, 1000000);
    ticks += 4 * floor;
    es_region(&cpu, ES_WAKE_LOCK, 0);
    ticks += floor + 1;
    es_region(&cpu, ES_OTHER, 0);
    ticks += 2 * floor;
    es_region(&cpu, ES_HVF, 0);
    ticks += 3 * floor;
    es_region(&cpu, ES_EXIT_LOCK, 0);
    return 0;
}
