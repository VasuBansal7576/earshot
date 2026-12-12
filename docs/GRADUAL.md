# Can a recording start sooner and still build up a long reserve?

[Earlier comparison](BUFFERS.md) · [Clock simulator](../tests/playout.cjs) · [Proposed change](../web/gradual/extension.js)

This follow-up comes after inspecting the two original host clocks and before observing any million-block returns from the fresh qualification, the separate Arm trial or the Chrome trial. The earlier 720 ms setting avoided all recorded interruptions in the two replays. It asked a listener to wait almost three quarters of a second to hear the first word. That makes short comparisons harder.

## One change

Start after 20 blocks (120 ms). On the first callback with audio, change the target to 120 blocks (720 ms). Keep it there, even after a stall. Use the existing ring size, sample interpolation, drift feedback, erasure, two channels and 128-frame callback. The rate stays within 0.25% of normal. At exactly 0.9975× playback and a perfect source clock, it takes **four minutes** to accumulate 600 ms. A long early interruption can exhaust this queue. The added delay also makes the phone feel less responsive as playback continues.

Keep the ordinary 30 ms adaptive mode and the fixed 120, 480 and 720 ms modes intact. Never apply recording reserves to a microphone. A buffer changes the listening path in a browser. Nothing here changes what happened inside QNX or what is saved in a WAV.

## Fixed test

1. Use every packet arrival in each of the original mixed-use and dedicated host clocks, then the new qualification and Arm host clocks. Keep the first complete set of each. Use the first million arrivals in the independent Chrome trial as a separate replay. Do not alter that live trial or count a replay as live playback.
2. Reuse the [same worklet](../site/listen/pcm-worklet.js) and the existing simulated 16 kHz clock. Compare a fixed 120, 480 and 720 ms with the new 120-to-720 ms setting. Measure through the last arrival, including remaining queue depth. Report startup, count and duration of interruptions, drops, queue distribution, final queue, time at the speed bound, and the first 30 seconds separately. Startup plus empty time does not include the time added by playing more slowly.
3. Verify with synthetic clock errors of −1,800, 0 and +1,800 parts per million. Include both an early queue exhaustion and a late stall. Check the microphone exclusion, channel alignment, finite output, digital ceiling and zeroing of the queue. Verify that default and existing recording modes retain their original implementation.
4. For each of the **two new host clocks**, require startup within one 16 ms allowance of the fixed 120 ms start, no overflow or dropped frames, no more interruptions or post-start waiting than the fixed 720 ms replay, and a median queue no more than 16 ms deeper than the 720 ms replay. Report each failed condition. Both clocks and the controls must pass before offering this as an option for recordings. Leave the default unchanged. The two older clocks and the Chrome replay are descriptive checks.

The rate change can slightly shift pitch. This test cannot measure audibility, Bluetooth delay, device scheduling or the sound at a person’s ear. Even a 720 ms buffer can empty.
