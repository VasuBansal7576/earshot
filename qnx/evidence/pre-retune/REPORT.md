# Earshot QNX runtime report

> **Earlier experiment.** This report describes the build and measurements at capture time. Use the [current results](../../../docs/evidence/field/RESULTS.md) and [current commands](../../../BUILD.md) for this version. Some local working files and superseded scripts are omitted from the release.

Runtime implementation and bounded validation, 2026-12-11/12. All timing/fault results below measure Earshot's
application code and transport on this setup, not QNX itself or another OS.
Research prototype on simulated scenes; no medical/safety validation.
No Mac speaker/earbud output was played during automated tests (`--no-play`).

## Completed stub transport acceptance (standard guest)

QNX 8.0.0 aarch64le under qnx-hvf, Mac M4, 4 guest vCPUs/2 GiB. The 30-second
`talk_with_friend` scene was looped twice for each real-time 60-second run.
Pipeline: raw stereo passthrough stub. AI: delayed mono stub, configurable
1000 us additional occupation. Safety: explicitly inactive stub. These runs
establish transport and crash fallback, not AI quality or three-law acceptance.
Captures are IEEE float32 WAVs of exact sent/received samples.

Command: `world/.venv/bin/python qnx/acceptance.py --name stub-baseline --seconds 60` (exit 0). Output excerpt:

```json
{
  "name": "stub-baseline",
  "input_frames": 960000,
  "output_frames": 960000,
  "sample_rate": 16000,
  "sample_exact": true,
  "waveform_shift_samples": 0,
  "unexpected_silent_blocks": 0,
  "kill_count": 0,
  "host_round_trip_ms": {
    "median": 23.976437500000003,
    "p99": 24.98091866,
    "max": 75.225917,
    "min": 17.549667
  }
}
```

Command: `world/.venv/bin/python qnx/acceptance.py --name stub-kills --seconds 60 --kills 20` (exit 0). Output excerpt:

```json
{
  "name": "stub-kills",
  "input_frames": 960000,
  "output_frames": 960000,
  "sample_rate": 16000,
  "sample_exact": true,
  "waveform_shift_samples": 0,
  "unexpected_silent_blocks": 0,
  "kill_count": 20,
  "host_round_trip_ms": {
    "median": 23.9713335,
    "p99": 25.024396669999998,
    "max": 78.273,
    "min": 15.595541
  },
  "restart_ms": {
    "median": 59.7865835,
    "min": 51.835208,
    "max": 65.528667,
    "definition": "host SSH kill request start to HTTP observation of replacement AI initialized"
  }
}
```

The WAV sample axes are sequence-aligned: waveform lag is **0 samples** for
this passthrough stub. Actual measured application round trip is approximately
24 ms median, including priming/jitter, guest stages, QEMU networking and host
scheduling. No silent padding was added to manufacture a waveform lag. First
packet has additional connection/priming delay, included in the maximum. This
is not an acoustic or Bluetooth latency measurement.

The 20-kill run used actual SSH `kill -9 <AI pid>` calls during streaming.
Every replacement initialized. Restart timing above spans host SSH request start
to HTTP observation of a new initialized AI PID, including SSH/polling overhead;
it is not an exact kernel crash-to-restart metric. Per-kill records:
`bridge/out/stub-kills/kills.json`. Both captures returned 10,000/10,000 blocks,
all bit-exact to input and 0 fully silent blocks. Source itself had no silent
blocks. `miss_host` at the finite stream's tail includes intentional drain
without a separate end-of-stream control packet.

### Guest commands (actual output)

```text
chaos
fit
laws
mix
preset
stats
{"t":"stats","src":"RAW","engine":"stub","pipeline":"passthrough_stub","safety_engine":"stub","in_dbfs":-24.475,"out_dbfs":-24.475,"gr_db":0.000,"peak_dbfs":-17.959,"ceiling_dbfs":-6.0,"silent_blocks":0,"alarms":0,"last_alarm":null,"safety":false,"slack_ms":[5.9996],"miss_ai":0,"miss_host":0,"clamped":0,"preset":"raw","g_voice_db":0.0,"g_rest_db":0.0,"profile":"normal","empathy":"normal","blocks":1246,"restarts":0,"ai_pid":7237660,"ai_ready_pid":7237660,"tx_drops":0,"trace_lost":0,"late_ticks":0}
spawn pid=7237660 attempt=0 at_ns=1261403330167
runmask 0x6 unavailable without startup cluster; temporary core-1 mask 0x2
secpol transition=unavailable; DAC and ability fallback
denial output shm O_RDWR fd=-1 errno=13 (Permission denied)
denial raise20to63 rc=0 errno=0 (No error)
denial raise20to100 rc=-1 errno=1 (Operation not permitted)
socket probe fd=3 errno=0 (requires secpol for denial)
AI ready pid=7237660 compute_us=1000
     pid tid name                         prio STATE          Blocked                     
 7237660   1 data/earshot/earshot-ai       20f RUNNING                                    
     pid tid name                         prio STATE          Blocked                     
 7168021   1 ./earshot-out                 62f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 7168022   1 ./earshot-safety              63f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 7176217   1 ./earshot-ctl                 10f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 7172119   1 ./earshot-trace               10f NANOSLEEP                                  
     pid tid name                         prio STATE          Blocked                     
 7168024   1 ./earshot-chaos               10f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 7245851   1 ./earshot-io                  61f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 7217178   1 ./earshot-supervisor          15f NANOSLEEP                                  
```

In the original standard image, requested AI mask 0x6 was rejected (`EINVAL`)
because QNX8 requires a predefined startup cluster. The temporary fallback was
explicitly logged as core1, mask0x2. Priority20->63 was **allowed** by that image's
default unprivileged ceiling, while 20->100 was denied EPERM. Output shm
write-open was denied EACCES by root-owned 0600 DAC. Socket creation succeeded.
No socket or priority63 confinement is claimed for these standard-image runs.

Browser at `http://127.0.0.1:7001` was observed LIVE, with changing real guest
meters. 390x844 CSS viewport screenshot: `qnx/screens/stub-live.png` (the source
Retina capture is retained as `stub-live-2x.png`). This shows the stub runtime,
not AI separation. Raw per-block trace pulled to `qnx/logs/trace-stub.jsonl`.

## Real QNX runtime and final integrated runs

The final running build uses **real ONNX Runtime big/last and small/last**, the
real portable C11 core mixer/ladder/NAL-R fitting/limiter, and the real non-AI
safety engine. Big runs FIFO20 on cores1–2 (including its ORT helper); small
FIFO21 on core3. Output FIFO62, safety FIFO63 and IO FIFO61 use core0. The
engine gets AGC-normalized stereo, returns mono64 samples late, and the wrapper
restores the source sample's gain through its64-sample gain FIFO. New source
sequences reset neural/AGC and detector stream state. Output flushes bounded
sample history into scratch; no profile redesign, heap or AI wait occurs in
its output handler. The real core source archive is pinned to the pre-retuning
build associated with **a11bda2**; archive SHA256:
`b8191d8e7c2dff2edf6be9ce537ea6026c47f7783f91f8ec19d049aa7e7bf659`.
No held-out scoring or `core test`/`heldout` target was run by this task.

Guest model/library installation is under `/data/earshot/models` and
`/data/earshot/lib`, not dependent on `/tmp`. The default real preset is café
(+6dB speech, −20dB rest), fit normal. `/dev/earshot` is a real QNX resource
manager. A single controller thread combines QNX dispatch/select readiness,
HTTP, WebSocket framing and periodic10Hz stats. All six files work. Phone
commands/range rejection and the RFC6455 handshake were exercised against the
real guest. Empathy commands currently store state; no MSBG audio is applied
by this bridge. See `BUILD.md` and `PROTOCOL.md` for commands and timing definitions.

Every row below is an actual silent (`--no-play`) run. Per-run exact captures,
JSON summary, timing CSV and trace are in `bridge/out/<run>/`.

| Run | Captured frames | Exact-zero output blocks | Post-startup near-silent blocks | Output RMS dBFS | Minimum output-processing slack ms |
|---|---:|---:|---:|---:|---:|
| real-normal | 960000 | 0 | 0 | -19.900 | 5.877 |
| real-moderate | 960000 | 0 | 0 | -17.811 | 5.806 |
| real-kills | 960000 | 0 | 0 | -20.029 | 5.768 |
| real-storm | 240000 | 0 | 0 | -21.871 | 5.873 |
| real-loud | 240000 | 0 | 0 | -19.958 | 5.877 |
| real-siren | 240000 | 0 | 0 | -18.025 | 5.864 |

Normal and moderate runs are60s each, café +6/−20; normal fitting is used for
fault rows. The kill run is60s and contains20 actual SIGKILLs. Storm, loud and
siren runs are15s each. Every requested frame returned, finite, in sequence.
All final six runs have **zero negative output-processing slack records**.
Slack is output's own6ms processing budget, not a kernel/DAC deadline metric.
The moderate capture has one initial6ms block at approximately −100.52dBFS
because of64-sample alignment plus the fitting FIR's64-sample group delay.
It is not exact-zero; the diagnostic explicitly retains that initial block and
uses a documented128-frame startup boundary for the post-startup count. No
samples/warmup were removed from any WAV or RMS plot.

Actual final runner output (no playback):

```text
START real-normal
PASS real-normal frames 960000 near_silent 0 rms_dbfs -19.9 trace_records 10001
START real-moderate
PASS real-moderate frames 960000 near_silent 1 rms_dbfs -17.811 trace_records 10002
START real-storm
PASS real-storm frames 240000 near_silent 0 rms_dbfs -21.871 trace_records 2501
ALL INTEGRATED RUNS COMPLETED
START real-kills
PASS real-kills frames 960000 near_silent 0 rms_dbfs -20.029 trace_records 10001
START real-loud
PASS real-loud frames 240000 near_silent 0 rms_dbfs -19.958 trace_records 2501
START real-siren
PASS real-siren frames 240000 near_silent 0 rms_dbfs -18.025 trace_records 2501
ALL INTEGRATED RUNS COMPLETED
```

### RMS over time

![Actual one-second output levels](../../screens/output-rms-pre-retune.png)

Plot: `qnx/screens/output-rms.png`.
All one-second values: `qnx/evidence/rms-levels.csv`. Levels follow the scene
and repeat on its second30s pass; there is no cumulative fade toward silence.
These are waveform RMS measurements, not subjective intelligibility scores.

### Actual fault outcomes

20/20 BIG replacements initialized, **0 silent blocks**. Host request-to-ready observation: median **122.207ms**, range **117.974–129.037ms**. This includes SSH/polling and is not neural warmup or exact kernel restart latency. Rendered source counts: `{'2': 9752, '1': 247, '0': 1}` (0 RAW,1 SMALL,2 BIG). Per-kill records: `bridge/out/real-kills/kills.json`.

The normal phone CPU storm launches three real FIFO21 hogs for5s, pinned to AI cores1,2,3, leaving core0 for I/O. Both AIs remain alive, the ladder falls back to RAW, then returns to BIG: `{'2': 1667, '0': 833}`. The15s capture completed in **15.057s**, with 1 end/drain held block and0 silent blocks. Real SIGSTOP/SIGCONT for2s was also exercised in `bridge/out/real-hang/`, with0 silent blocks. Every action/result and hog PID/mask/timestamp is in guest chaos logs.

A real +40dB candidate spike (`×100`) was injected into both AI workers. Actual `out.wav` peak **0.5011872053**, or **-6.00000049dBFS**, against the **−6.00000000dBFS** ceiling. Maximum recorded limiter reduction: **44.0004dB**. Output recovers afterward, as the RMS plot shows.

The injected siren is actual swept audio added in IO before the raw/AI/safety
lanes; the flag is produced by the detector, not directly set by chaos.
The final clean run's first nonzero safety trace is **class1, seq409**.

```json
{
  "chaos_request_ns": 1667026685417,
  "estimated_first_injected_seq": 325,
  "estimated_first_injected_arrival_ns": 1667029010042,
  "first_safety_seq": 409,
  "first_safety_class": 1,
  "first_safety_arrival_ns": 1667533230500,
  "first_safety_finish_ns": 1667539771458,
  "input_block_latency_ms": 504.220458,
  "request_to_first_safety_finish_ms": 513.086041,
  "onset_uncertainty_ms": 6,
  "definition": "First input publication at/after guest chaos timestamp estimates physical injection onset, with one 6ms block uncertainty. First flagged output trace gives class and publication/finish timestamps."
}
```

Measured onset-to-first-flag input latency is **504.220ms**, with one6ms block uncertainty in onset. Request-to-first-flagged output finish is **513.086ms**. A separate earlier isolated10s run measured287.869ms with the same pinned detector and a different oscillator phase. **Neither meets the50ms target.** This is an open detector acceptance failure; ongoing threshold tuning was intentionally not incorporated or scored here.

### Confinement and supervision

The secure development image booted with all standard services and working SSH;
QEMU remains running, PID recorded in `infra/state/qemu.pid` (62726). It has
procnto `-P31` (unprivileged maximum30), the0x6 startup cluster, `secpolcompile`
and `slm`. `boot_qnx.sh --secure` was rerun and adopted the existing process;
`start.sh` was rerun and reported already running. No second QEMU was launched.

Both AI workers enter **earshot_ai_t**, verified by pidin, after opening only
read-only input/control and their private writable result mappings. Actual
startup probes on each worker:

```text
secpol transition rc=0 errno=0 (No error) target_type=2 enforced
denial output shm O_RDWR fd=-1 errno=13 (Permission denied)
denial raise20to63 rc=-1 errno=1 (Operation not permitted)
denial raise20to100 rc=-1 errno=1 (Operation not permitted)
socket probe fd=-1 errno=1
denial regain uid0 rc=-1 errno=1 (Operation not permitted)
denial control mprotect RW rc=-1 errno=13 (Permission denied)
```

Output denial is root-owned0600 DAC plus absence of any writable output mapping.
Socket denial is the security policy channel boundary; priority63/100 denial
uses the lowered ceiling and denied priority ability. AI can still change
priority within the unprivileged range up to30. The base/SSH roles remain
intentionally permissive development roles; this is AI confinement, not a
production whole-system security claim. See `SECURE_STATUS.md` for exact policy,
boot failures, recovery and one-way type-transition setup.

No QPLMS binary/docs were found. SDK SLM was found and included in the profile,
but **the tested restart mechanism is the small waitpid supervisor**, one per
AI worker. No QPLMS or SLM supervision result is claimed.

### Final guest evidence

Actual commands: `uname -a`, `ls /dev/earshot`, `cat /dev/earshot/stats`,
`pidin -p <each process>`, runmasks/types and repeated start:

```text
QNX noname 8.0.0 2026/10/30-09:09:47EDT QEMU_virt aarch64le
chaos
fit
laws
mix
preset
stats
{"t":"stats","src":"RAW","engine":"onnxruntime","pipeline":"core_real","safety_engine":"core_real","in_dbfs":-17.879,"out_dbfs":-17.707,"gr_db":0.000,"peak_dbfs":-8.205,"ceiling_dbfs":-6.0,"silent_blocks":0,"alarms":10,"last_alarm":{"type":"siren","t":1797014059.721319},"safety":false,"slack_ms":[5.9690,5.9699,5.9657,5.9693,5.9690,5.9698,5.9669,5.9703,5.9668,5.9651,5.9565,5.9648,5.9654,5.9670,5.9635,5.9654,5.9629,5.9425,5.9078,5.9379],"miss_ai":839,"miss_host":13,"clamped":7156,"preset":"cafe","g_voice_db":6.0,"g_rest_db":-20.0,"profile":"normal","empathy":"normal","blocks":37507,"restarts":20,"ai_pid":8740866,"ai_ready_pid":8740866,"small_pid":7589918,"small_ready_pid":7589918,"small_restarts":0,"tx_drops":0,"trace_lost":0,"late_ticks":2}
     pid tid name                         prio STATE          Blocked                     
 7598108   1 ./earshot-io                  61f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 7507989   1 ./earshot-out                 62f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 7507990   1 ./earshot-safety              63f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 8740866   1 data/earshot/earshot-ai-big   20f RECEIVE        1                           
 8740866   2 data/earshot/earshot-ai-big   20f CONDVAR        (0x5331a631cc)              
     pid tid name                         prio STATE          Blocked                     
 7589918   1 ata/earshot/earshot-ai-small  21f RECEIVE        1                           
 7589918   2 ata/earshot/earshot-ai-small  21f CONDVAR        (0x1e24fd7e0c)              
     pid tid name                         prio STATE          Blocked                     
 7516186   1 ./earshot-ctl                 10f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 7512087   1 ./earshot-chaos               10f RECEIVE        1                           
     pid tid name                         prio STATE          Blocked                     
 7512089   1 ./earshot-trace               10f NANOSLEEP                                  
     pid tid name                         prio STATE          Blocked                     
 7557144   1 ./earshot-supervisor          15f NANOSLEEP                                  
 7573531   1 ./earshot-supervisor          15f NANOSLEEP                                  
     pid tid name                         
 8740866   1 data/earshot/earshot-ai-big  
	Runmask     : 0x00000006
	Inherit Mask: 0x00000006
 8740866   2 data/earshot/earshot-ai-big  
	Runmask     : 0x00000006
	Inherit Mask: 0x00000006

     pid tid name                         
 7589918   1 ata/earshot/earshot-ai-small 
	Runmask     : 0x00000008
	Inherit Mask: 0x00000008
 7589918   2 ata/earshot/earshot-ai-small 
	Runmask     : 0x00000008
	Inherit Mask: 0x00000008

     pid tid name                         
 7507989   1 ./earshot-out                
	Runmask     : 0x00000001
	Inherit Mask: 0x00000001

     pid type            
 8740866 earshot_ai_t    
     pid type            
 7589918 earshot_ai_t    

secpol transition rc=0 errno=0 (No error) target_type=2 enforced
denial output shm O_RDWR fd=-1 errno=13 (Permission denied)
denial raise20to63 rc=-1 errno=1 (Operation not permitted)
denial raise20to100 rc=-1 errno=1 (Operation not permitted)
socket probe fd=-1 errno=1 (requires secpol for denial)
denial regain uid0 rc=-1 errno=1 (Operation not permitted)
denial control mprotect RW rc=-1 errno=13 (Permission denied)
AI ready pid=8740866 compute_us=0

secpol transition rc=0 errno=0 (No error) target_type=2 enforced
denial output shm O_RDWR fd=-1 errno=13 (Permission denied)
denial raise20to63 rc=-1 errno=1 (Operation not permitted)
denial raise20to100 rc=-1 errno=1 (Operation not permitted)
socket probe fd=-1 errno=1 (requires secpol for denial)
denial regain uid0 rc=-1 errno=1 (Operation not permitted)
denial control mprotect RW rc=-1 errno=13 (Permission denied)
AI ready pid=7589918 compute_us=0
Earshot already running

```

The Mac browser was observed **BIG / LIVE** on the real controller, showing
actual changing meters and an explicit real-runtime/research-prototype banner.
390×844 screenshot: `qnx/screens/real-live.png` (Retina original retained as
`real-live-2x.png`). No phone mock server or precomputed guest output was used.

### Failures retained and limits

- The first real pipeline faded to nearly inaudible values (about−141dBFS),
  despite not being exact-zero. Its captures remain in `bridge/out/real-smoke/`
  and `real-raw-diagnostic/`. Core's gain/limiter feedback was fixed by its owner;
  final runs include an independent near-silence diagnostic and RMS curves.
- The first two-worker supervisor tried writing its read-only AI metadata map
  after child exit. That write was removed. The failed capture/log remain in
  `real-ai-stub-pipeline-kills-failed-supervisor`; successful20-kill runs followed.
- An early stream reset rebuilt cached FIR profiles inside output and caused
  approximately44ms negative first-block slack. It was replaced by bounded
  scratch-only sample-history flushing; final two60s runs and fault reruns have
  no negative processing slack. Historical traces remain in `trace-real-full.jsonl`.
- Four all-core FIFO21 hogs could starve guest networking, even though the guest
  output handler kept emitting held raw blocks. A real-AI/stub-pipeline15s audio
  capture took18.38s and recorded554 held blocks. That complete capture remains
  in `real-ai-stub-pipeline-storm/`; historical real-core trace/derived metrics
  are also retained. Normal phone storm is now scoped to AI cores1–3. No
  all-core/no-transport-dropout or million-block gate is claimed.
- The first siren-latency attempt inherited detector state from the preceding
  stream, which ended during the scene's built-in12–21s siren. That latency is
  invalid; preserved in `real-siren-stale-detector-state/`. The wrapper now resets
  detector stream state at host sequence boundaries. Clean runs remain too slow
  for50ms, as quantified above.
- ORT emitted unknown-CPU and duplicate-schema initialization warnings. They are
  retained in the guest supervisor logs. Initialization and real neural steps
  succeeded; this does not independently reproduce model-quality/held-out claims.
- Automated tests played **no** speaker/earbud sound. CoreAudio/microphone code is
  present, but Bluetooth device selection, microphone permissions, subjective
  listening and acoustic latency need the user's on-camera run. There is no
  MSBG path, clinical validation, complete held-out siren validation, kernel
  tracelogger/Perfetto capture, boot-autostart measurement or million-block test.

Source/build identities: `qnx/evidence/build-manifest.json`; derived results:
`qnx/evidence/acceptance-summary.json`. Generated binaries/models are ignored,
not committed. This task made **no Git commits** and edited only `qnx/`,
`bridge/`, and the explicitly requested `infra/boot_qnx.sh`.
