# Audio bridge protocol, version 1

One TCP connection to port 7000 carries fixed **784-byte** packets in each
direction. Little-endian `uint64_t seq`, `uint64_t host_monotonic_ns`, then
192 interleaved IEEE-754 float32 samples (96 L/R frames). Rate: 16000 Hz,
6 ms/block. Response echoes both header values. No C padding. A sequence starts
at any uint64 value and increases by one per packet; discontinuities disconnect.
Only one connection is active. Payloads have no gain normalization.

The standard bridge and live microphone prime four packets, then send one
new packet per response. The listening room can read ahead on prerecorded
audio. It primes ten for files and virtual rooms. The FIFO 30 transport thread owns socket calls, retains
partial packets and exchanges whole records with the FIFO 61 timer through two
64-entry single-producer queues. The normal start needs two complete packets.
If the second packet has not arrived after one period, the first one is
released anyway, so even a one-block client receives a response.
Session IDs prevent queued responses crossing connections. Overflow increments
`tx_drops` and discards that response. The next sequence mismatch stops the
host capture. Kernel socket buffers are separate.

IO owns the CLOCK_MONOTONIC 6 ms pulse timer. On tick N it releases a new input
block and wakes safety and AI. On tick N+1 it pulses output for that input;
output uses the exact same sequence's AI only if `ready_ns <= arrival_ns+6 ms`,
otherwise it tries SMALL and then raw. Guided estimates require an on-time
SMALL speech candidate and a matching on-time ambient bank for the same block. Output never waits on AI. During a connected host stall, output
continues on every pulse using the held last raw block; trace marks `host_repeat`.
IO sends one response per distinct source packet, so host-stall hold blocks stay
in the guest trace and do not create duplicate-sequence TCP responses. IO sends completed outputs at its next
tick. `arrival_ns` means publication into the input ring. Host send/receive
monotonic timestamps in timing.csv measure the full application round trip,
including jitter buffering, QEMU networking and host scheduling.

## First packet on QEMU

In this QEMU user network the first segment carried 1,460 bytes. Two
packets need 1,568 bytes, or 2,336 for voice focus. The stock 40 ms
acknowledgment timer left the second packet incomplete when the guest
started processing the first. The first output acknowledged those bytes.
The next tick had already repeated the first input. Combining the four
writes did not fix this in [24 starts](../docs/evidence/field/prime.json).
The per-socket `TCP_DELACK` option returned error 242 on this image.

`Live.command`, `Room.command` and the paired capture tests shorten
`net.inet.tcp.delacktime` from 40 ms to 1 ms on the dedicated QNX VM.
This affects all of that VM's TCP connections for the duration of the
session. [The guard](low_delay.py) checks the pinned SSH endpoint, machine
and application, excludes a second owner, and restores the original value
on pipe closure. It leaves a modified value alone if someone else changed it.
The Mac's network settings are untouched. Use `./Live.command --no-low-delay`
to leave the VM settings alone. A plain `Listen.command` also leaves them
alone. With an idle development guest, `make network` exercises both ports
under both timer settings and checks restoration after a simulated failure.
Host stalls later in a recording can still cause repeated inputs.

## File playback

In the [file window test](../docs/evidence/field/file_buffer.json), each
run introduced 12, 24, 30 and 42 ms pauses in the sending application.
Four rotated runs per window produced 56, 28, 10 and 2 held inputs at
depths of 4, 6, 8 and 10. The median packet round trips were about 24,
36, 48 and 60 ms respectively. Median time to the first return remained
between 12 and 15 ms. Only prerecorded sources can send future samples.
The CLI keeps its four-packet default for comparisons. Use
`--in-flight 10` for the listening room's file behavior.

## Rings and sessions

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

## Optional voice candidate and guided tracks

The 7000 protocol remains available. A separate loopback forward on **7002** accepts the same 784-byte input followed by 96 little-endian float32 mono samples. A request is 1168 bytes. Replies retain the original 784-byte layout. The two sockets share one input stream. Use only one at a time. The candidate must include the 64-sample alignment delay. The host adds it for undelayed estimates. The native directional helper already supplies it. The independent detector sees only the original stereo input. QNX accepts the candidate when the main worker is eligible and every supplied sample is finite and within ±1. Late main results fall back to the ordinary smaller speech model or raw input. Who produces the extra channel depends on the mode.

* **Pick a voice** uses the host for offline two-speaker separation and matching.
* **Face forward** runs the [directional estimator](../direction/PROTOCOL.md) in a separate QNX process. Before playback the host sends two passes over the same finite stereo source. Repeats use the second pass to retain state across the loop boundary. This mode rejects live microphones and duplicated mono.
* **Follow A** starts a separate QNX helper for a finite clip. The host sends a stereo opening (3–5 seconds) and a second view (1.5–12 seconds). The guest [compares candidates](../direction/TURNS.md) and can decline. A decline never substitutes an identity guess for the missing candidate. This path includes a second pass through the mixer. It cannot track a live conversation.

In each case the host packages any candidate for port 7002. A candidate never writes to the output device or replaces the stereo feed to the detector.

`/dev/earshot/tracks` accepts `on`, `off` or an index and dB value such as `2 4`. Indices follow [the 20-class order](../models/common.py). Index 17 controls speech. The range is −60 to +12, with −60 interpreted as mute. A background change resets the other gains. Recordings are estimates. A neutral channel can have an inactive meter. `/dev/earshot/horn` accepts `on` or `off`. The experimental detector defaults to off.

`/dev/earshot/fit` accepts `normal`, `mild`, `moderate`, `sloping`, `ref_mild`, `ref_moderate` and `ref_sloping`. The reference variants use the additional 16 kHz Clarity path. A personal setting is the word `personal` followed by twelve integers from 0 through 45, first the left ear and then the right ear at 250, 500, 1000, 2000, 4000 and 6000 Hz. Values are uncalibrated preferences. Coefficients are prepared outside the output deadline path.

The controller reports requested and active track modes separately. A request alone does not establish that the bank met the last deadline. The optional [LAN proxy](../bridge/phone.py) forwards the controller and its WebSocket to a tokenized private link. It never forwards the PCM or SSH ports.

The independent [studio renderer](src/studio.c) reads full 96-frame float32 stereo blocks over an SSH pipe, including a trailing zero block, and writes 20 mono blocks per step. The host compensates for the 64-sample delay. The browser computes a stereo remainder from the original and all estimates. The studio has no connection to live speaker output.
