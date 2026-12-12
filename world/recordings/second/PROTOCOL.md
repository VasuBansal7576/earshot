# A second opinion before the sound ends

The [independent mute test](../PROTOCOL.md) revealed a gap. In its first browser replay, the current detector named only 20 of 34 siren clips, and the optional horn rule named none of 31 horn clips. Test a different idea separately. Can a small audio classifier flag more of these sounds **while there is still something left to hear**? The current detector, phone app, mixer, 18 checks and digital limit stay unchanged. This is an offline experiment. A flag has no authority over live audio.

## Material

Freeze the [development list](development.json) and this protocol before computing scores. Take CC0 files from the same [pinned FSD50K release](../PROTOCOL.md), development partition. Remove all uploaders from the earlier evaluation list. Keep every remaining file carrying one of the seven labels, in the original priority order. Add up to 24 clips each of 13 other sound types including music, speech, alarms, bells, birds and brass, with at most two clips per uploader per extra type. Use the first matching group in [collection.py](collection.py). Use a SHA-256 ordering of IDs to sample extras. Assign **whole uploaders** by hash to tune or check, ignoring the corpus’s internal train/validation boundary.

| Set | Uploaders | Siren | Vehicle horn | Other | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tune thresholds | 219 | 19 | 44 | 323 | 386 |
| New check | 146 | 16 | 20 | 295 | 331 |
| Earlier evaluation | 176 | 34 | 31 | 223 | 288 |

The check is reserved until the threshold file and selection code have been frozen. No score, filename or listening judgement from that set informs the choice. The first evaluation set motivated the experiment. It is a repeat comparison, a separate result. These labels describe whole recordings and may omit audible events. No verified onset, sensitivity in traffic or clinical outcome can be inferred. Different uploaders do not guarantee different content or independence from model pretraining.

## Signal and clock

Use the [original preprocessing](../measure.py) and three original QNX tests for each clip, including the optional horn rule. Also run a second program on AArch64 QNX 8 under the restricted AI role, with the [YAMNet weights](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) from Google. Keep the learned weights unchanged. Validate our ONNX export and log-mel calculation with a reference on fixed waveforms. Check the converted model on both a host and the guest. Preserve the class map, weight and export digests.

* For the learned scores test both −12.04 and −30.10 dBFS peak. Every 240 ms use the previous 975 ms at 16 kHz. Pad with zeros **on the left** when history is short. Each window becomes 96 log-mel frames. YAMNet usually uses a 480 ms hop. The shorter hop lets us sample brief events more often.
* The first window ends at 240 ms. Count a flag only 60 ms after the window closes and only if the clip still has samples at that time. Inference time includes feature extraction and excludes model loading, networking, device and scheduler integration. Ignore a window that took longer than 60 ms. Skip no clip, even if it ends before the first eligible decision. Report deadline misses. This is an offline replay with a specified allowance, not a measured live response time.
* For a siren use the maximum of class indices 317, 318, 319, 390 and 391. For a horn use 302 and 312. Do not include the animal honk or the French horn. Use the [official class map](https://github.com/tensorflow/models/blob/master/research/audioset/yamnet/yamnet_class_map.csv). A single high score or two consecutive lower scores can flag a class. An expired or missing window breaks the pair.
* Select thresholds independently per class using the tune set only. Search high scores 0.01 through 1.00 in steps of 0.01 and low scores 0.01 through high in the same steps. Compare inclusively. A threshold of 1.01 disables a branch. Allow **zero** files with a flag outside the named label at either level. Maximize the sum across levels of the average fraction of named files flagged per uploader, with equal weight for each uploader within the class. Break ties by more named files, then the higher single threshold and finally the higher pair threshold. An always-quiet option is valid.
* Compare the current rules with horn on against the current **default** rules plus the two learned flags. Only the learned horn flag can provide a horn label to the latter. Keep both labels if both are present. Report learned-only results and numbers with any response, including unnamed and unrelated openings. At the lower level compare the original default with the combined system. Report file counts, uploader counts, late and missed decisions, first timing and the fraction of signal energy remaining at the first response. No flags backfill earlier audio.

## Secondary controls

Run the learned detector over the [generated hour](../../../docs/evidence/field/negative-982451.json) without clearing history between its 600 segments. Use the average of the original channels. Count episodes as the union of two-second holds after each eligible flag. Preserve the original one-hour false alarm count separately. Also use the average channels of the [500 generated alarms](../../../docs/evidence/field/982451/alarm_route.json) at the original scale, resetting each time. Report the number of named sirens while the signal is still present, flags before onset, horn flags and any responses to the 200 three- and four-beep alarms. The second program has no three- or four-beep class. Check the exact stereo input hashes before interpreting either control.

Call the idea promising only if both siren and horn labels improve on the **new check** at the higher level, there is at most one newly responding file among its 295 other clips, the additional model opens at most once in the generated hour and measured guest processing p99 stays at or below 60 ms. Report each condition even when another fails. A positive result would justify a live scheduling experiment, without establishing that a person would notice a sound.

The [dataset](https://zenodo.org/records/4060432) is by Eduardo Fonseca and colleagues under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The list selects and groups titles, credit, IDs and labels. Each selected source declares [CC0](https://creativecommons.org/publicdomain/zero/1.0/). No additional recordings or model weights are included with this list.
