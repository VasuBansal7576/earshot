# Spending time before playback

[Hear one interruption](../site/faults.html?run=field#stall) · [Compare queues](../site/results.html#reserve) · [Paired protocol](RESERVE.md) · [Frozen pair](evidence/field/reserve-pair.json) · [Extended replay](evidence/field/reserve.json)

A recording gives you a choice. Start promptly and risk a break, or wait a little before the first word. A long delay is a poor fit for a microphone, so the control appears only for recordings. Start with the short default for live changes to the mix.

## What happened in two long recordings

Each row replays every arrival from a 100-minute QNX run on a simulated 16 kHz browser clock. No mode discarded a frame in these replays. Waiting time starts after playback begins. The last column adds initial delay. All durations are milliseconds.

| Return clock | Target | Startup | Interruptions | Waiting | Combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mixed use | Default | 32 | 23 | 1,509.750 | 1,541.750 |
| Mixed use | 120 | 120 | 7 | 1,144.750 | 1,264.750 |
| Mixed use | 480 | 480 | 1 | 582.125 | 1,062.125 |
| Mixed use | 720 | 720 | 0 | 0 | 720 |
| Dedicated | Default | 24 | 19 | 929.625 | 953.625 |
| Dedicated | 120 | 120 | 4 | 526.625 | 646.625 |
| Dedicated | 480 | 480 | 1 | 522.875 | 1,002.875 |
| Dedicated | 720 | 720 | 0 | 0 | 720 |

We chose 480 ms before examining the dedicated return clock. On this run it cut post-start waiting by **406.75 ms**. Including startup, listening cost **49.25 ms more**. Even a buffer longer than the single worst gap can empty if a stream falls behind for several seconds.

The earlier [adaptive playback study](PLAYBACK.md) also had a limit. In the dedicated run, the new short controller reduced 31 interruptions to 19 and 1,302.3125 ms of waiting to 929.625 ms. Its median queue grew from 23.8125 to 35.3125 ms and its p95 from 31.75 to 44 ms. Both increases exceeded the planned six-millisecond allowance. [Dedicated timing record](evidence/field/quiet/playout.json).

The 120 and 720 ms settings are follow-ups chosen after studying **both** clocks. The extended replay recomputes the original pair and requires every field of the initial pair to match. A fixed queue that covered these two recordings can still run dry. Try the synthetic 960 ms hold in [the test](../tests/reserve.cjs).

A short clip changes the decision. In the first 30 seconds, startup plus waiting for the default was 32 ms on the mixed-use run and 58.625 ms on the dedicated run. All three larger buffers cost more in both short excerpts. The controls also take longer to reach the listener.

## Independent check specified before the fresh build

Use the first completed million-block recording from [fresh qualification](../BUILD.md#fresh-qualification) and preserve any incomplete attempts. Run the same four worklets, the same callback phase and the first 5,000-packet comparison. No tuning against this trace. The first question is whether the 720 ms recording option has zero post-start interruptions **and** zero discarded frames. The cost is its actual startup plus time waiting. Report the other three choices even if the longest one wins. Report the two strict QNX timing outcomes separately.

Also feed all four processors from a single Chrome audio clock. The initial comparison remains the default versus 480 ms, with the shorter and longer options on the same input. Use the original two conditions, one ordinary and one with a deliberate 250 ms delivery hold every five seconds. This measures actual muted browser processing. A calibrated microphone, earbud and listener remain outside these tests.

## Reproduce

```sh
node tests/reserve.cjs --controls
node tests/reserve.cjs --check
node tests/stall.cjs --check
```

Use `make qualify` with the licensed build environment for the independent run. It writes a fresh `buffers.json` next to the separate trial outputs. No local reproduction replaces an existing recording or a failed result.
