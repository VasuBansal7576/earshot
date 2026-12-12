# Does the slider move the sound it names?

A correctly wired control can still change the wrong part of a conversation. [The phone study](evidence/field/SHORTCUT_PROTOCOL.md) asks which labels the app should offer. This separate measurement asks what those controls do to the actual audio coming back from QNX. The plan below precedes the measurements.

## A repeatable test of all 20 faders

1. Apply the [meter scene generator](../models/meter_set.py) to 100 new mixtures starting at seed **610420**. Use the first label in each unsorted foreground recipe as the target. Each class is first once at each foreground count from one through five. The reference channel index is the rank of that label after sorting. Preserve the existing per-scene gain and 833-block duration. Reuse of source recordings restricts conclusions to these mixtures.
2. Use the development VM, its real model workers, independent warning path, stereo output and final limiter. Set normal hearing, horn detection off, individual tracks on. Keep all background and voice gains at zero except the chosen control. Capture one complete run each at −6, 0 and +6 dB. Use all six orders cyclically, in seed order. Start a fresh TCP session per recording. Keep the first complete recording, including model misses, holds and alarm overrides. Record any failed acquisition separately. No microphone or speaker.
3. Check the actual gain vector, session, output sequence, worker identity, traces, block peaks, missing records and final ceiling. Record the ladder and warning activity. Fallback and the limiter are part of the product, so do not remove those blocks. When a host input is held, use only distinct source packets to align the PCM and count the held ticks separately.
4. Compare the mean of the two output channels to the mono reference. Trim the first 0.5 seconds for startup and slew. Account for the 64-sample algorithmic delay without fitting an alignment to each recording. Use all remaining overlapping samples. In the input, form a second reference by subtracting the known target from the channel mean. This contains the other foreground sounds and the background.
5. Fit one output coefficient for the target and one for the rest jointly, after subtracting the mean of each vector. Report the absolute coefficient in dB relative to that control’s measured zero setting, with a floor of 0.000001 for logarithms. Count negative coefficients separately. A recorded mix can contain leakage and nonlinear artifacts unaccounted for by either coefficient. Publish the residual energy, the three pairwise inner products of the references, and each output’s energy and two reference inner products so the coefficients can be recomputed without distributing the original corpus.

Report the median dB change, the count that moved in the requested direction and the count within 2 dB of the request. Also report how far the rest of the scene moved. Show all classes, even those with little response. Five trials per class are useful for finding failures. They cannot characterize a population or predict an individual listener’s experience.

## Phone presets

Use six seconds from the start of each of two original scenes, the kitchen and the park. In each room request all six controller presets, with individual tracks initially off. Nature enables them. Check the reported gains on QNX and the actual stream as above. Compare the resulting recordings with the original, using a common time origin and reducing playback level. Publish the original and returned hashes. Distinguish requested gain from sound actually recovered. Raw is the name of a neutral preset. It does not disable the limiter or warning path.

## What would count as a useful improvement?

Treat this as a diagnostic. If raising and lowering a class barely changes its estimated energy, labeling that control as effective would be misleading. If a fader moves the target and the background by about the same amount, it is a poor way to separate them. Any ranking or tuning based on these results needs a fresh comparison before claiming it works better.
