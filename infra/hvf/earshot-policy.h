/* SPDX-License-Identifier: GPL-2.0-or-later
 * Optional clock experiment for the patched qnx-hvf QEMU 11.1.3 only.
 * Called by the vCPU thread on entry to WFI. No scheduling changes to the
 * main thread, the AI cores, the rest of macOS or any other VM.
 */
#include <mach/mach.h>
#include <mach/thread_policy.h>
#include <pthread.h>

static void earshot_vcpu_policy(CPUState *cpu)
{
    static __thread enum { ES_CHECK, ES_STARTUP, ES_REQUESTED, ES_OFF } state;
    static __thread int64_t due;
    static __thread thread_time_constraint_policy_data_t request;

    if (state == ES_OFF) {
        return;
    }
    if (state == ES_CHECK) {
        const char *e = getenv("QEMU_HVF_EARSHOT_AUDIO");
        if (cpu->cpu_index != 0 || !e || strcmp(e, "1") != 0) {
            state = ES_OFF;
            return;
        }
        /* Boot and package initialization aren't periodic audio work. */
        due = qemu_clock_get_ns(QEMU_CLOCK_REALTIME) + 12LL * NANOSECONDS_PER_SECOND;
        state = ES_STARTUP;
        return;
    }
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_REALTIME);
    if (now < due) {
        return;
    }
    thread_port_t self = pthread_mach_thread_np(pthread_self());
    if (state == ES_STARTUP) {
        mach_timebase_info_data_t tb;
        if (mach_timebase_info(&tb) != KERN_SUCCESS || !tb.numer || !tb.denom) {
            fprintf(stderr, "Earshot vCPU0 timebase unavailable\n");
            state = ES_OFF;
            return;
        }
        /* The system tick is 1 ms. The graph runs every sixth tick. */
        request.period = 1000000ull * tb.denom / tb.numer;
        request.computation = 350000ull * tb.denom / tb.numer;
        request.constraint = 700000ull * tb.denom / tb.numer;
        request.preemptible = TRUE;
        kern_return_t err = thread_policy_set(
            self, THREAD_TIME_CONSTRAINT_POLICY, (thread_policy_t)&request,
            THREAD_TIME_CONSTRAINT_POLICY_COUNT);
        fprintf(stderr, "Earshot vCPU0 request=%d period=1000 compute=350 constraint=700 us\n",
                err);
        if (err != KERN_SUCCESS) {
            state = ES_OFF;
            return;
        }
        state = ES_REQUESTED;
    }
    /* Periodic readback only. Do not reassert a policy that the host revokes. */
    thread_time_constraint_policy_data_t got = {0};
    mach_msg_type_number_t count = THREAD_TIME_CONSTRAINT_POLICY_COUNT;
    boolean_t fallback = FALSE;
    kern_return_t err = thread_policy_get(
        self, THREAD_TIME_CONSTRAINT_POLICY, (thread_policy_t)&got, &count, &fallback);
    bool matched = err == KERN_SUCCESS && !fallback &&
                   got.period == request.period &&
                   got.computation == request.computation &&
                   got.constraint == request.constraint;
    fprintf(stderr, "Earshot vCPU0 observed=%d fallback=%d rc=%d ticks=%u/%u/%u\n",
            matched, fallback, err, got.period, got.computation, got.constraint);
    due = now + 30LL * NANOSECONDS_PER_SECOND;
}
