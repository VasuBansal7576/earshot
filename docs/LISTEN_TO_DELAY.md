# What did the listener have to wait for?

[Quiet Mac](../site/faults.html?run=quiet#stall) · [Mixed use](../site/faults.html?run=field#stall) · [Recordings and boundaries](../site/listen/stalls/index.json) · [Playback code](../site/listen/pcm-worklet.js)

The Mac can save a file with every word in order while a monitor runs out of samples. A listener can hear what that difference means by comparing three versions of one moment. This is a simulation driven by actual packet times. It contains no acoustic measurements.

## Select the moment

From each complete million-block recording take the largest interval between consecutive packet returns to the Mac. Break ties at the first interval. Mark the first source block received after that wait. The clips begin 420 packets earlier, or 2.52 seconds of source audio. The selection uses the host clock. A different moment may have had the longest guest delay, the longest rebuffering time or the most audible interruption.

* **Saved audio** takes six consecutive seconds of returned stereo samples from the QNX output file. The file has no placeholders for time spent waiting.
* **Live monitor** starts its clock on the very first returned block of the run. Every 8 ms it passes all packets that have arrived to the same adaptive worklet as the local listener. Each callback asks for 128 stereo frames at 16 kHz. After startup, any unavailable frames stay silent and count as waiting.
* **Extra buffer** uses that clock with an initial target of 80 packets, or 480 ms. Its real start time depends on actual arrivals and callback phase. Extra delay also applies when the listener changes a gain. This mode only accepts recordings.

The two monitor cuts start within half a sample of the first source position in the saved cut. Each plays for six seconds at its own recovered rate. A wait leaves room for less of the conversation in those six seconds. Orange bands indicate actual waiting callbacks, including partial callbacks. No crossfade is applied over a gap by the player. Clicking a different mode resets playback so you can start at the same word.

## Verify the cut

The [generator and verifier](../tests/stall.cjs) validate the input WAV digest before taking 1,800 consecutive stereo packets. The public source excerpt keeps the returned float32 values and guard audio on both sides. The return archives reproduce both full million-packet clocks. Outside the supplied excerpt, the verifier sends zero-valued packets of the same size. The queue calculation uses packet arrival time and read position only. The verifier checks that the resampler never reads outside the supplied excerpt while producing a clip.

Run `node tests/stall.cjs --check`. It checks the complete queue histories against [the reserve study](evidence/field/reserve.json), reconstructs the cuts, verifies alignment and compares the files. The original PCM must agree exactly. The sample-rate conversion permits a maximum absolute error of 0.000001 across math libraries. A clip with missing frames or an incorrect digest fails.

Regeneration with `--publish` additionally requires both unedited local output WAVs. The excerpt and hashes let another person inspect the replay. A hash alone cannot independently recover or prove the origin of the unshared portions of the long recordings.

[Original playback study](PLAYBACK.md) · [Reserve protocol](RESERVE.md) · [Audio sources](../ASSETS.md) · [What the measurements mean](../LIMITS.md)
