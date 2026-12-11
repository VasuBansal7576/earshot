# Aurchestra training and evaluation distribution

Inspected source at commit `135eaeb99834f92ff3afb6e58843f0f564ef2105`, downloaded HF checkpoint configs at revision `5197565959392e3a56376908cfb4a984c0f7c768`, supplied mini dataset at `5e2e67ca0d22193d5a80c0ff10acd7411933eb2d`. These sources describe related but not perfectly identical pipelines. This document distinguishes them instead of silently treating the current YAML trainer as the checkpoint's original training program.

## Sources and splits

The paper §3.3.1 and the source collectors curate four event datasets: FSD50K, ESC-50, MUSDB18 and DISCO noises; TAU Urban Acoustic Scenes 2019 provides continuous background ambience. CIPIC supplies spatial filters, not event audio.

- FSD50K: per-file AudioSet labels; original/Zenodo collector requires every label to have at least two positive ratings and no negative/uncertain ratings, then keeps single-label sources. Classes map through the AudioSet ontology to target-class descendants. Original dev split is partitioned 90:10 per label for train/val; eval is test. Reference CSVs are preferred when available. The newer HF collector can bypass parts of original quality curation when only mirrored metadata exists; this is not evidence that a fresh HF rebuild is byte-identical to the original corpus.
- ESC-50: folds 1–3 train, 4 validation, 5 test. Map category names to AudioSet nodes; unmapped categories are skipped. The package licence is CC BY-NC 3.0; the ESC-10 subset dataset is CC BY 3.0. Some individual clips are CC0, but that does not make the whole dataset CC0. Per-clip credits are in the downloaded official `ESC50-LICENSE.txt`.
- MUSDB18: original train/dev split 90:10 train/val, original test tracks remain test. Vocals become singing and mixture-minus-vocals becomes music/melody; extracted in 15-second segments, discarding silent stems. Academic/non-commercial licence.
- DISCO: gather train/test recordings by event label, 67:33 train:test followed by 90:10 train:val, giving roughly 60/7/33 overall. CC BY 4.0.
- TAU-2019: development files split 90:10 by scene label; evaluation audio is test. Source filename convention retains numbered evaluation scenes, not labelled test scene types. The upstream card describes a research/non-commercial custom licence. This is not equivalent to unrestricted reuse of the generated mixtures.

The Scaper-format prepare stage writes per-class symlinks and `start_times.csv` using power/silence trimming. Foreground is the 20 target class subtrees. Background excludes foreground ancestors/descendants and the music/human-voice subtrees, resulting in a reported 141 non-target classes. The checkpoint-era on-the-fly sampler does **not** read `start_times.csv` itself: it reads audio snippets and rejects quiet snippets by a power threshold. Thus the presence of trim metadata does not mean that this runtime generator applies all trimming described in the paper.

Read source: `upstream/src/datasets/gen/compile/*`, `upstream/data/pipeline/sources/{fsd50k,esc50,musdb18,disco,tau}.py`, `upstream/data/pipeline/{prepare,silence}.py`, `upstream/src/datasets/gen/README.md`.

## Spatialization, reverb and motion

The actual downloaded model JSON configs select `hrtf_type: CIPIC`, not MultiCh and not motion. One subject is sampled per mixture, and each foreground/interferer/noise source independently gets a uniformly selected measurement direction from that same subject. Each HRIR is resampled from its native rate to 16 kHz using torchaudio's sinc resampler, then each source is convolved for left/right and truncated to the original source length. The target includes this same filtering; it is not the dry mono source.

The supplied mini has 45 subject SOFA files, with existing split lists of **31 train, 5 val, 9 test**, no overlapping subject filenames. The paper text says 43 subjects; the packaged split files are the identities used for this experiment. The prepare implementation in the current repository proposes an 80:10:10 split and writes lists at a different directory level, so rebuilding that stage would not reproduce these existing 31/5/9 lists. This probe uses the supplied lists unchanged.

CIPIC HRIRs are anechoic; there is no added room reverb, diffuse field, head movement or BRIR simulation in these checkpoint configs. Optional code supports RRBRIR, ASH and CATT room responses through `MultiChSimulator` with weights 35/5/45/15 (CIPIC/RRBRIR/ASH/CATT), as well as a SemanticHearing SBSBRIR branch and optional motion. Merely having those classes in the repository does not mean the checkpoints used them.

Read source: `upstream/src/datasets/multi_ch_simulator.py`, `upstream/src/datasets/hrtf.py`, checkpoint `downloads/{big,big5}/config.json`. Full original CIPIC notice is retained in `downloads/quality/CIPIC-read_me.txt`: UC Regents copyright with permission for educational, research **or commercial** use subject to retaining copyright notices; the upstream card's “Public Domain” shorthand is imprecise.

## Exact mixture sampling and level

The original `MisophoniaDataset.py` was read in full, as was `soundscape_dataset.py` and the training/evaluation builder code.

Checkpoint-era generator:

1. Draw foreground count uniformly from the configured inclusive range; big single-output **training/validation is 1 foreground**, big5 is **1–5**. Test configs for both use **1–5**. Foreground classes are unique and sampled uniformly from the 20 names.
2. Draw **1–3 non-target interfering sources** and **1 urban noise source**. Background class draws may repeat.
3. Read a random **5-second** snippet. For shorter files, zero-pad at a random offset. Decode FLAC to normalized float and use only the first channel of multichannel source recordings. Resample source audio with librosa `kaiser_best` (SciPy Fourier-resampling fallback). Foreground/background snippets must exceed an initial −40 dB mean-square power threshold, which is relaxed if sampling repeatedly fails. Noise is not subject to that rejection.
4. Draw a single uniform foreground offset **5–15 dB** and a single background offset **0–10 dB** for the mixture. Every foreground source is independently normalized to **−50 + foreground offset LUFS** (−45…−35 LUFS); every interferer to **−50 + background offset LUFS** (−50…−40 LUFS); continuous noise to **−50 LUFS**. This uses `pyloudnorm` integrated BS.1770 loudness with iterative tolerance 0.1 LU. These are per-source **loudness differences before HRTF convolution**, not a guarantee of final waveform SNR after summing several spatially filtered sources.
5. Convolve all sources with the sampled CIPIC filters, add them, and divide mixture and targets by the common peak **only if the mixture peak exceeds 1**. There is no unconditional finished-mixture peak normalization, no whitening and no RMS normalization to full scale.
6. Checkpoint configs have an empty augmentation list, hence no configured speed, pitch, gain or frequency augmentation. Data-loader mode `train` changes random seeds per call; val/test use the index, but `create_scene` draws loudness offsets from global `np.random` rather than the passed RNG. Therefore **index alone does not fix the original mixture levels**. This probe also seeds global NumPy explicitly and records both sampled offsets.

The paper describes 3–5-second events at random onsets within five-second scenes and 1–2 interferers; the checked-in original sampler instead crops/pads to five seconds and configures 1–3 interferers. It does not independently sample event duration to 3–5 seconds. We follow the supplied checkpoint code/config for the main experiment and record that difference.

The absolute level is critical. A conventional playback waveform near 0.1 RMS can be tens of decibels louder than the training mixtures. A constant 0.01 input gain is a rough level match, not a model-specific magic enhancement. The quality experiment measures native levels, a known playback-level increase, an offline RMS reference (explicitly non-causal), and a causal slow block AGC. It does not assert that RMS equals LUFS.

## Target, conditioning and sample rate

- Sample rate **16,000 Hz**, chunk 96 samples/6 ms, lookahead 64 samples/4 ms, lookback 96 samples/6 ms, FFT 256. Training/evaluation windows five seconds.
- The target for each class is `np.mean(binaural_source, axis=0)`: the mean of both HRTF-filtered ears. The model receives both ears but emits mono class tracks. Training targets do not preserve the separate ears' phase/level cues.
- Class order is alphabetical: `alarm_clock, baby_cry, birds_chirping, car_horn, cat, cock_a_doodle_doo, computer_typing, cricket, dog, door_knock, glass_breaking, gunshot, hammer, music, ocean, singing, siren, speech, thunderstorm, toilet_flush`.
- For 5-output checkpoints, targets are packed by sorted active class index; unused target channels are zeros. For 20-output checkpoints, channels correspond to global indices. For single-output evaluation, run once with a one-hot label for every desired source. It is not one network pass for all classes.

## Training versions and loss

Downloaded JSON configs describe the original `MisophoniaDataset` and old module paths (remapped by the public loader). These configs use six layers for the downloaded small and large, FiLM all-except-first, AdamW with learning rate 0.001, ReduceLROnPlateau, 200 epochs, batch size 8. The saved config uses L1 + multi-resolution spectral loss with `l1_ratio=10`, sample_rate=16000, perceptual_weighting=true, w_sc=0, w_log_mag=0, w_lin_mag=20.

Current `src/tse/train.py` instead constructs the newer `SoundscapeDataset`, and current YAML uses three small-model layers, FiLM all blocks and a simplified loss configuration. Its builder omits `bg_dir`, so it can have **zero interferers despite num_bg_range=1–3 in YAML**. Newer `SoundscapeDataset` also fills multi-output targets in sampled order, whereas the original sorts by class; that matters to a checkpoint trained on sorted output mapping. Use the original checkpoint-era dataset for reproduction, not the newer YAML path as a silent substitute.

## Evaluation and reported numbers

Original entry point: `python -m src.tse.eval --pretrained ... --model orange_pi --data_dir <parent>` or explicit local checkpoint/config. It takes `onflight_test_data_args`, constructs `MisophoniaDataset`, uses batch size 1 without shuffle, processes the full waveform with causal temporal state plus configured lookahead, and uses a separate one-hot inference for each active class if nO=1. Multi-output estimates are matched by active class order, not permutation-invariant oracle matching.

Metrics in **`upstream/src/metrics/tse.py`** use TorchMetrics. Mixture baseline is the **mean of both input ears**, repeated per target. `snr_i` is SNR(output,target) minus SNR(mean-ear-mixture,target). `si_snr_i` uses TorchMetrics scale-invariant SNR (zero mean); `si_sdr_i` uses scale-invariant SDR (default zero_mean=False). The eval entry point actually reports `si_sdr_i` while README/paper call the figure SI-SNRi. This probe reports both explicitly. Scores are averaged per active channel, then per mixture, then across mixtures; padded zero targets must be excluded. No best-output oracle, fitted gain/time shift, PESQ or HASPI is substituted for these metrics.

Paper v3 Table 2 (mixture complexity): 1 target / 1 output **11.99 SNRi, 11.27 SI-SNRi**; 2 targets / 1 output 13.10 / 11.93; 3 targets / 1 output 12.83 / 11.10; 4 targets / 1 output 12.58 / 9.79; 5 targets / 1 output 12.61 / 9.33. For five outputs the corresponding means are **9.56/8.53, 11.81/10.29, 12.38/10.27, 12.64/9.87, 13.04/9.84**. Table 3 FiLM-all 5-output aggregate is **12.26 SNRi / 10.16 SI-SNRi**; README says 12.31 / 10.18 for a rerun. Those are broad class averages over **2,000** on-the-fly test mixtures, not speech-only guarantees. The model card's Table 1 aliases/numbers differ from v3; paper version and conditioning must be stated when comparing.

The paper artifact appendix says ±1 dB is acceptable full-reproduction variation. A 24-mixture, fixed-pool, speech+siren-stratified subset cannot establish that all-class/full-corpus acceptance, even if its mean falls in that band.

Sources: [paper v3 §3.3/§4.1/Appendix D](https://arxiv.org/html/2603.00395v3), [pinned repository README](https://github.com/ooshyun/fine_grained_soundscape_control/blob/135eaeb99834f92ff3afb6e58843f0f564ef2105/README.md), local source files above. Specific reproduction assets and caveats are recorded in the appended REPORT section and quality manifests.
