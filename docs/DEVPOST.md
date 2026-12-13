# Earshot

**Turn down the dishes. Follow one voice. Hear what happens when the AI stops mid-word.**

## Inspiration

[Listen to this kitchen](../site/index.html?scene=14). How soon can they send for him?

Three words tell you when to expect him. They’re easy to miss, and turning up the volume makes the dishes louder too. I wanted a mixer that could bring forward the person I care about. That raised a second question. If the software helping me hear fails, who delivers the next syllable?

I built Earshot on a Mac with QNX 8.0 in an ARM64 QEMU virtual machine. It’s a hearing research prototype. You can try the recorded experiments without an account, a microphone or a board.

## Design

Press **Play both**. You hear the same kitchen sentence twice at matched loudness, with a simulation of moderate hearing loss. Reveal the words. Switch the simulation off or compare hearing-profile adjustments alone.

Next, [listen for the handoff](../site/index.html#fault). I stopped the main speech process during this recording. Mark the change you hear or choose **No change heard**. Reveal the backup interval, then compare it with your mark at quarter speed. The [kernel trace](../site/trace.html) shows what ran on each CPU.

With a [local QNX guest](../BUILD.md), you can pick the word yourself. Or press **Repeat 2 s** while a recording plays. Listen to the words you missed while QNX keeps processing. The player catches up over the next ten seconds.

## Technological implementation

I exported the University of Washington’s Aurchestra models for ONNX Runtime on QNX. Two workers estimate speech in parallel. Every six milliseconds a higher-priority process selects a timely estimate or uses aligned room audio. It applies gain, compression and a digital limiter. A separate detector can restore the stereo room when every slider is muted.

During “sail,” the backup carried 24 blocks, or 144 milliseconds of sound. QPLMS restarted the worker. Both workers run under a policy that denies them write access to the output. The [codelab](CODELAB.md) follows this restart from a kernel event to the recorded samples.

The [phone controller](../site/taps.html) adjusts the mix through a QNX resource manager. I also tested a [VirtIO sound driver](../site/device.html) with a virtual sound card and file endpoints. An optional [single-core Arm engine](../site/compute.html) cut the main model’s 99th-percentile step time by 28% and 26% in two paired comparisons. Both engines still had late outputs.

## Innovation and AI creativity

A replacement starts halfway through a sentence it never heard. I tried saving the model’s recent state and replaying missed input inside the new worker. [Listen before you reveal the versions](../site/return.html). In two comparisons on twelve readers, the restart cost fell by a median 2.62 and 2.69 dB in a speech separation score. The backup carried three more blocks. I kept this experiment separate because the saved state can contain information about a voice.

Turning up speech can bring out two people at once. I trained a small stereo filter to favor the person in front. [Find a voice at a table](../site/table.html). You can even replace one speaker with your own voice. In 18 arrangements of the same three excerpts, facing the right seat improved the separation score every time. All 36 wrong directions made it worse.

What happens when you look away? In 160 simulated turns where the speaker stayed, the offline QNX matcher made 104 useful selections and declined 56 times. When the speaker left, it picked someone else twice in 160 trials. [Hear a success and a mistake](../site/turn.html).

## Potential impact

A researcher can compare an algorithm with fitting alone on the same sentence and inspect failures. In [Studio](../site/studio.html), try bringing the birds back without raising every other sound. You can process a permitted recording locally in your browser, adjust 20 estimated sound classes and save an editable offline copy.

For one moderate hearing profile, the HASPI speech intelligibility model scored Earshot higher on **20 of 30** simulated scenes. The mean rose from 0.537 to 0.598. Ten scenes got worse. [Café 12](../site/index.html?scene=12) is one of them.

A [listening exercise](../site/session.html) plays 24 different readers once each before revealing the answer choices. Four balanced forms vary which processing each reader receives. Only synthetic answers have been used to check scoring.

## What broke and what comes next

In a 100-minute test with 1,000 kills and 1,000 pauses, all one million source blocks returned in order. None were entirely silent. But 239 output intervals exceeded 12 ms, including gaps in 45 restart windows. The longest gap was 54.83 ms. The [scorecard](evidence/field/RESULTS.md) also records a failed security check. QNX denied all tested operations, but three memory operations returned a different error code than I expected.

I [rebuilt the guest from scratch](evidence/recheck/README.md) on the same Mac. The 20-of-30 hearing result held. The rebuild passed 14 of 18 tests, down from 15. Under CPU load, a single block took longer than 12 ms to reach the output.

With the faders muted, 496 of 500 generated warnings got the right name and reached at least their original RMS level over the event. On separate field recordings, the detector opened for 24 of 34 siren clips. [A passing ambulance](../site/recordings.html?clip=378257) stayed silent from beginning to end.

No person has been tested with Earshot. The next steps are calibrated hardware, microphone-to-ear delay measurements and a study that includes the sentences Earshot made harder to hear. Never rely on it for medical care or warnings.

## Built with

I used AI assistance for research, implementation, testing, design and editing. Kokoro-82M narrates the film. Earshot builds on UW Aurchestra, WeSpeaker, SepFormer, ONNX Runtime, Clarity, qnx-hvf, QEMU and QNX SDP 8.0.

[Source guide](../README.md) · [Build and verification](../BUILD.md) · [QNX tutorial](CODELAB.md) · [Credits and licences](../CREDITS.md) · [Limits](../LIMITS.md)
