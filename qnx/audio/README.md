# Audio through VirtIO on QNX 8

[Listen to the input, output and faults](../../site/device.html) through the local listening room or inspect [all seven trials](../../docs/evidence/field/sound.json). The normal live demo uses a separate TCP transport. This experiment replaces just its input and output owner in a private VM. It uses a file source and sink so there is no live microphone, physical output or Bluetooth delay in these numbers.

## Reproduce

Use the AArch64 QNX build, verified appliance, generated `world/out` scenes and host tools from [BUILD](../../BUILD.md). This test needs GLib with GIO Unix support, Apple clang and the bundled build of QEMU 11.1.3 with HVF, D-Bus and VirtIO sound enabled. Set `GLIB_PREFIX` if GLib is outside the default Homebrew prefix and pkg-config cannot find it. Leave the appliance stopped and port 2244 free. The development guest can remain running.

```sh
bash infra/start_colima.sh
make sound
```

The command builds the two helpers, tests a stopped machine with no input, then uses a separate temporary raw disk for every recording. It writes logs and unmodified samples to a new directory under `bridge/out/sound`. The controller rejects the wrong IFS, a running source disk, the wrong virtual card, an unverified deployment or a nonempty input stream. Only the cloned guest's SSH port is forwarded to host loopback. SSH transfers the driver, control requests and completed files. No PCM streams over SSH or the TCP audio bridge. The listener runs on a private pair of inherited Unix sockets. No system D-Bus service is needed.

## A six millisecond period

1. [The host listener](host_audio.c) checks the signed 16-bit stereo format and returns at most the number of frames due on a monotonic 16 kHz clock. [An early run](../../docs/evidence/field/sound_unpaced.json) filled the free queue as fast as QEMU requested. It was sample exact but accumulated eight seconds of delay.
2. [The guest driver](virtio_snd.c) checks QEMU's vendor and sound device identity at the one agreed MMIO address, negotiates the interface and opens four split queues in locked, physically contiguous memory. It controls two streams and checks descriptor identity and completion status. The queue has eight 96-frame buffers per direction. Completion polling, memory barriers and reset belong to one owner. The wire layout follows the [VirtIO 1.2 specification](https://docs.oasis-open.org/virtio/virtio/v1.2/virtio-v1.2.html) and the host implements QEMU's [D-Bus audio listener interfaces](https://www.qemu.org/docs/master/interop/dbus-display.html).
3. [The trial](audio_trial.c) copies each completed input to the shared ring and pulses the same monitor, main model and backup model as the TCP application. It releases output at the next deadline. The output process owns the decision and the digital ceiling. The sound owner checks that ceiling before conversion to signed PCM. Loopback alone copies capture straight to playback with no processing.
4. [The frame clock](frame_clock.h) retains the original schedule through a late wake-up. During recovery the next decision is scheduled at least 4.5 ms after publication, so several queued periods cannot force immediate back-to-back decisions. The deliberate 30 ms interruption pauses only the driver. Compare this run with the [initial clock](../../docs/evidence/field/sound_before.json), which permanently moved future deadlines when an input arrived late. Both series ran during other work on the Mac.
5. [The analyzer](analyze.py) checks a single stereo lag at each boundary. Two separate pseudo-random signals mark the beginning and end of the input. It tests both channels, every overlapping sample, all discarded and extra nonzero frames, the source clock, all QNX decisions, the three fault acknowledgments and the digital peaks. It does not time-stretch, splice or repair audio. [The exporter](../../web/sound_card.py) puts the original signed samples into WAV with a 44-byte header. [The browser test](../../tests/device.cjs) checks the WAV payload hashes, peaks and integrity failures.

## Scope

This is a bounded, single-device user-space test driver for the little-endian QEMU virt machine with three other MMIO devices present. It is neither an io-audio plugin nor a generic desktop or hardware audio driver. The seven modern-interface tests are a direct loopback, normal processing at three start depths, a combined worker crash/pause/gain attack, a moving siren with the mixer muted and the controlled stall. They are separate from the million-block network stress test. The duration includes markers and zero padding. The public player skips both.

A transition to an empty TX queue can occur between successful writes. It cannot establish whether a speaker would have glitched. Host callback times compare **stream positions**, not a waveform's acoustic transit. Virtual host scheduling stalls are possible and remain in the data. The WAV keeps packet order and will not recreate gaps in callback timing.
