# Your voice in the kitchen

Can someone alone in a quiet room put a sentence of their own into a difficult listening scene, restart the speech worker at a moment they choose and check what survived? This is a demonstration and a separate, prospective engineering test. No change to the 18 original targets.

## Construct one known mixture

Use [Kitchen 14](../../site/index.html?scene=14) for the background. Verify the PCM16 mixture, target and other stems against the [room ledger](../../docs/evidence/field/scenes.jsonl.gz). Subtract the stereo target from the mixture as float32. Require exact reconstruction on adding it back. Check the sum of other stems within one PCM16 step per source. Dishes, music and another reader remain.

Average the first two input channels when there is more than one, just as for a file selected in the browser. In the example data, “dry” means without room reverberation. These files still include the two ear responses, so averaging can color the voice. Place the **resulting mono signal equally in the two channels**, without applying a new ear response or reverberation. Center shorter recordings in the six seconds, padding with silence. Measure the voice and background separately. Scale the voice to −6, 0 or +6 dB RMS relative to the stereo background across all six seconds. Apply one common multiplier, no larger than unity, to keep the absolute mixed peak at or below 0.5. Reject invalid, silent, near-constant or very quiet input. Send only the stereo mixture for processing. Do not label this as the original binaural hearing comparison.

## Compare 36 six-second runs

Use the standard development build, café levels (+6 dB speech, −20 dB rest), no fitting, no individual tracks, experimental horn off. Leave the warning path, fallback, monitor and limiter on. Use the same local browser transport as for a personal run. No physical playback, personal files or microphone for the measurements.

1. Use the dry reader of Kitchen 14 (LibriSpeech speaker 2094) as the example. For each of the three voice levels, measure one uninterrupted control and three separate restarts aimed at 1.2, 2.4 and 3.6 seconds, in that order. Publish all twelve.
2. Use the first twelve distinct other readers in [the 30 listening questions](../../docs/evidence/field/phrases.json) in order, skipping 1320 who is already in the background. At equal RMS measure a control and one restart aimed at 2.4 seconds. Alternate the order of the two conditions, starting with the control. These are reused voices and one fixed kitchen.
3. Keep the first complete trace for each slot regardless of timing or outcome. Keep and count incomplete attempts separately. Each slot requires 1,000 source packets of 96 stereo frames at 16 kHz. Check every echoed input, returned output peak and QNX decision. Reject a mismatched session, missing log or changed controls. Preserve holds, overrides, fallback, any flat-zero output and every output gap over 12 ms. Include all of them in the report.
4. For each requested restart, estimate its position by interpolation between the two adjacent guest completion times around the signal. Held ticks keep the same source position. Count a verified replacement within 60 ms of the requested point as on target. Count any unconfirmed action as a miss. If a new non-main packet finishes within 42 ms after the signal, count the consecutive fallback packets until the next main choice, separating backup and room. This proximity rule does not prove why a packet used the backup. If there is no fallback or no return, say so. This is a timing check, without speech recognition or an assumed word boundary.

## What the comparison can say

Calculate zero-mean scale-invariant signal-to-noise ratio (SI-SNR) against the known centered mono signal. Average the stereo channels. Remove the fixed 64-sample delay of the normal QNX path by comparing the last 95,936 output frames to the first 95,936 input frames. Use the same window for the reference and room. Keep one alignment even during an override or a hold. Do not maximize correlation over shifts. For a browser-only separation the local worker already trims this delay.

For the twelve readers compare the change from room to QNX in each condition, then the paired difference (restart minus control). Show worse cases and the median. Report the example separately. A higher score indicates closer agreement with the supplied waveform, including any noise or distortion in it. It does not measure comprehension, the audibility of a short gap, microphone quality or listening delay. No population inference or default change follows.
