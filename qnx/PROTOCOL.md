# Audio bridge protocol, version 1

One TCP connection to port 7000 carries fixed **784-byte** packets in each
direction. Little-endian `uint64_t seq`, `uint64_t host_monotonic_ns`, then
192 interleaved IEEE-754 float32 samples (96 L/R frames). Rate: 16000 Hz,
6 ms/block. Response echoes both header values. No C padding. A sequence starts
at any uint64 value and increases by one per packet; discontinuities disconnect.
Only one connection is active. Payloads have no gain normalization.

The host primes four packets (bounded network pipeline), then sends one new
packet per response. IO has exactly two complete packet slots for its jitter
buffer; a partial receive lives in a separate bounded packet. All sockets use
nonblocking I/O; partial sends/receives are retained. Transmit backlog is bounded
at 64 blocks; overflow disconnects and increments `tx_drops`. The TCP socket and
kernel also have finite buffers; the 2-block application buffer is not a claim
that TCP holds only two packets.

IO owns the CLOCK_MONOTONIC 6 ms pulse timer. On tick N it releases a new input
block and wakes safety and AI. On tick N+1 it pulses output for that input;
output uses the exact same sequence's AI only if `ready_ns <= arrival_ns+6 ms`,
otherwise raw. Output never waits on AI. During a connected host stall, output
continues on every pulse using the held last raw block; trace marks `host_repeat`.
IO sends one response per distinct source packet, so host-stall hold blocks stay
in the guest trace and do not create duplicate-sequence TCP responses. IO sends completed outputs at its next
tick. `arrival_ns` means publication into the input ring. Host send/receive
monotonic timestamps in timing.csv measure the full application round trip,
including jitter buffering, QEMU networking and host scheduling.

Every ring has one writer, versioned slots and release/acquire publication.
Readers take bounded snapshots; an overwritten or currently-written slot is
rejected. Input/AI/output capacities: 64 blocks; trace: 4096. `trace_lost`
counts overwritten/unavailable records. Processes map only required audio rings;
AI never maps the output ring. All mapped regions and current/future memory
are locked and prefaulted on initialization.

Stats and trace `slack_ms` are the remaining part of output's 6 ms processing
budget measured from its pulse-handler entry to pipeline completion. These
are **not** AI slack or a hardware/DAC deadline guarantee. Trace retains input
release and finish timestamps so wake-up delays can be assessed separately.
`late_ticks` counts IO handler gaps greater than 12 ms; it is not a full kernel
trace. `miss_host` counts missing complete packets after the jitter buffer has
started; end-of-stream drain may add a small tail count before TCP closes.
`miss_ai` counts an absent/late result for an output block. Output zero-block
counts include natural source silence; acceptance also separately checks
unexpected silent blocks against the source.

Captured `in.wav` and `out.wav` are source-sequence aligned and contain exactly
sent/received float32 audio, with no artificial silence prepended. For a stub
passthrough their waveform lag is 0 samples; the actual wall-clock delay is in
timing.csv/summary.json. The real core additionally aligns raw to AI's 64-sample
source delay; its limiter/FIR/ladder can alter waveform samples.

Diagnostic runtime version `0x45530302` adds internal AI step begin/end times
and per-worker candidate status at the output decision: 0 absent, 1 present and
on time, 2 present but after the source's fixed 6 ms deadline. These fields do
not change the TCP wire format or source selection. Restart all runtime
processes together when deploying this shared-memory layout.

`trace.jsonl.workers.jsonl` observes each completed BIG/SMALL result, including
late results rejected by output. Its `step_begin_ns`/`step_end_ns` enclose only
`ai_step`; elapsed wall time includes preemption and ORT waits and excludes
AGC, state reset and output gain restoration. The priority-10 trace process
drains result rings every 50 ms without signalling or waiting on workers.
Observer overruns are explicitly recorded. `make trace-pull` copies both files.

Shipping fitted captures have a separately measured 174-sample impulse-peak
delay at 16 kHz: 64 source alignment plus 110 group delay from the 221-tap FIR.
Transport RTT is separate. Any midstream `host_repeat` advances output DSP state
outside source-indexed captured samples; such a capture is excluded from HASPI
after at most two retries, as recorded in `bridge/out/haspi/*/*/meta.json`.
