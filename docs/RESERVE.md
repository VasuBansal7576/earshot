# Is an extra wait worth it for a recording?

The [mixed-use run](evidence/field/soak/endurance.json) included one host return interval of **361.469 ms**. The live monitor's regular reserve starts at 30 ms. A full queue of that size cannot supply the rest of the missing audio. The guest still owns the samples. Our question is what a listener playing a file could do on the Mac.

## Proposal for recorded sources

Offer an optional 80-packet reserve (480 ms of stereo at 16 kHz). A 16,384-frame ring lets the monitor refill after a stall and hold a burst. Play from that reserve until it is exhausted. Keep the [same stereo rate controller and interpolation](PLAYBACK.md), capped at ±0.25%, centered on 480 ms instead of 30–48 ms. Do not change output samples on disk, guest delivery, wall-clock accounting, controller actions or recording history. Count every wait and discarded frame. Do not invent any audio.

Leave the shorter path selected by default. Never use the extra reserve with a microphone. A person hearing their own delayed voice would pay an unacceptable cost. The extra reserve also means a change at the mixer will reach the listener later, and the live meters can lead the sound.

## Plan set before examining the dedicated return trace

1. Use the same 128-frame simulated callback clock, phase and 96-frame test packets as [the original protocol](PLAYBACK.md). Compare the existing adaptive option with the 480 ms option on **every return**. Reproduce the already published regular option exactly. Report startup, post-start stops, waiting time, queue distribution and discarded frames. Also report startup plus waiting time. Include both the development trace and the independent dedicated recording even if the extra reserve loses.
2. For a short comparison, use the first 5,000 returns (30 seconds of audio) without changing their times. Paying half a second to avoid a rare stall can make a short interaction worse. Do not generalize a full-run result to every session.
3. Use one real Chrome audio clock at 16 kHz, with sound off. Feed both actual processors from **one** QNX development guest connection. Use a recorded scene. In one pass, deliver packets on receipt. In another, hold packets for 250 ms at the browser every five seconds after startup and then release the withheld packets in sequence. This second pass is an injected delay. Do not describe it as natural guest latency. Log the original input order, callback counters and the clipping and sequence checks. No physical microphone, speakers or Bluetooth.
4. Use synthetic jitter and rate offsets of ±1,800 ppm. Include a stall longer than the reserve. Verify that it is counted, that a buffer wrap keeps channel order, and that a closed worklet releases its stored samples and refuses late packets. Force the microphone option in the test and verify the short capacity and startup threshold remain in force.

The primary comparison is time waiting **after playback starts** on the dedicated million-block run. The cost includes initial wait and lag on controls. No monitor result changes any of the 18 acceptance outcomes, including the two strict guest timing targets.
