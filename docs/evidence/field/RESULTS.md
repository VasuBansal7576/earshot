# Earshot acceptance results

**15 passed, 3 missed, 0 open.**

The [machine-readable audit](gate.jsonl) records the file hashes used for each result.
The [timing evidence](quiet/endurance.json) includes every late interval.

| # | Target | Result | Measurement |
|---:|---|---|---|
| 1 | Model audio parity | **PASS** | QNX vs PyTorch, 10,000 speech steps and 500 steps per 20-channel bank. Worst audio error 1.58e-06. Lowest output SNR 115.3 dB. The audio test excludes internal state drift. |
| 2 | Separation and class coverage | **PASS** | Speech SNR gain in dB for speech, studio and live over 200 scenes each was +7.32, +6.72, +7.09. Each must reach +6 dB. The 20-class development set includes negative SI-SNR gains. |
| 3 | Paired HASPI | **PASS** | Six 30-second scenes per profile. Mean HASPI changes were +0.021 mild, +0.040 moderate and +0.054 sloping. 12/18 pairs improved. This is a model score, without human listeners. |
| 4 | 100k model steps | **PASS** | BIG p99 2.658 ms, SMALL 1.275 ms. BIG exceeded 6 ms on 60 steps. Isolated QNX model run, target p99 ≤3 ms. |
| 5 | 1,000 kills | **FAIL** | 1,000 verified replacements. 0 silent blocks. 45 half-second windows exceeded 12 ms between outputs. Worst window 17.326 ms. |
| 6 | 1,000 pauses | **PASS** | 1,000 verified stops and resumes of the same PID. 0 interrupted. Every counted pause lasted at least its requested duration. The original worker returned. |
| 7 | QPLMS restart | **PASS** | 20/20 returns after warm-up. Request to ready median 153.3 ms, worst 158.0 ms. 0 edges exceeded twice the adjacent peak difference. Waveform proxy only. |
| 8 | Alarm detection and level | **PASS** | All sliders muted. 499/500 named correctly, p99 3.767 s. 496/500 also reached input RMS over the active event, 495 in both ears. With no extra warning gain, 0/500 met both conditions. A late opening can miss the onset. |
| 9 | False alerts | **PASS** | 1 false opening(s) in one generated hour. 66 backgrounds reused. Original detector opened 10 times on its separate frozen hour. |
| 10 | Peak and gain rise | **PASS** | 10,000 attacks per profile, plus the warning path. Digital sample peaks ≤−6 dBFS. Limiter rise at most 0.1 dB per block. This does not measure acoustic exposure. |
| 11 | Priority under load | **PASS** | With priority-22 CPU load, FIFO 62 had 0 input-to-output delays above 12 ms. FIFO 10 blocked 834 ticks and its worst interval was 5007.1 ms. The network stack ran at 24 for both. |
| 12 | Fallback under load | **PASS** | Target SI-SNR in the quiet, contended and high-load captures was 7.87, 5.55, 1.67 dB. One fixed scene, 1,400 blocks per run. |
| 13 | AI confinement | **FAIL** | Every operation was denied for both workers. Four control operations returned EPERM. 3/3 memory operations returned EACCES. The original target requires EPERM throughout. |
| 14 | Fitting and compression | **PASS** | QNX reference mode vs PyClarity over 324 level measurements. Worst difference 3.5e-07 dB. The default filter met the six NAL-R gain targets within 3.2e-14 dB. Its compressor differs by up to 7.60 dB from PyClarity. |
| 15 | Detector compute on host | **PASS** | Maximum observed 86.0 µs over 1,000,000 inputs on the Mac. A finite measurement, without a worst-case guarantee. |
| 16 | Delay inside QNX | **PASS** | Input to output p99 in ms, BIG 6.056, SMALL 6.058, RAW 9.499. Counts exclude 190 held ticks. Transport and playback add delay. |
| 17 | Million-block soak | **FAIL** | 1,000,000 returned, 0 sequence errors, 0 silent blocks. 239 intervals exceeded 12 ms. Worst 54.828 ms. All long intervals count, including VM stalls. |
| 18 | Cold boot to first PCM | **PASS** | 7.39 s from host VM launch to first nonzero return. This includes the TCP connection. No physical speaker in the loop. |
