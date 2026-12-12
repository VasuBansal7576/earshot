# Hearing-science tools: report

> **Earlier experiment.** This report describes the build and measurements at capture time. Use the [current results](../docs/evidence/field/RESULTS.md) and [current commands](../BUILD.md) for this version. Some local working files and superseded scripts are omitted from the release.

Scope: pyclarity-based hearing tools for Earshot. They cover MSBG hearing-loss simulation (audible clips only), HASPI v2 scoring under the CEC2 convention, NAL-R with the CEC2 compressor, and a scene evaluator for the world/ scenes. Nothing was committed to git. Every number below was copied from a run in this session.

## 0. Status and decisions

| Item | Status |
|---|---|
| Reviewer decision: CEC2 convention for every published number | Done. `score.py` defaults to `--convention cec2`. MSBG output is never scored. §7 |
| (1) `score.py` default convention plus `--convention` flag | Done. Only `cec2` exists, because the MSBG conventions were removed, §7.4 |
| (2) `eval_scene.py`: scene folder + processed WAV, three conditions, three profiles | Done. §5.8 |
| (3) Smoke test on `world/out/cafe/` with processed = the mix | Done. §5.8 (output copied). Rows 1 and 2 are identical, as expected |
| (4) Replace placeholder compressor values with published Clarity defaults | Done for the default chain. The CEC2 compressor is fully published (threshold, attenuation, attack, release, rms buffer). The CAD2 multi-band compressor keeps placeholder ratio and make-up gain, labelled, and is optional |
| Earlier items: pyclarity install, profiles, simulate/score/NAL-R reference, demo | Done (§3, §4, §5.2, §5.3) |

Limits that matter for judging the results (details in §9):
- The world/ target stem is **wet** (room reverb, rt60 0.35 s). CEC2 uses the anechoic target. The ceiling is therefore pessimistic against CEC2.
- With the calibration in §6, **the CEC2 compressor never engages** at 65 dB SPL speech. In the default chain, the scores are NAL-R only. §5.9 shows this.
- Only one scene (cafe, seed 42), and one utterance in the demo. No statistics.
- No published Clarity numbers to compare against, so no benchmark claim.

## 1. Environment and versions

| Component | Version / value | How verified |
|---|---|---|
| Host | macOS Darwin 25.2.0, arm64 | `uname` (session environment) |
| uv | 0.13.8 | `~/.local/bin/uv --version` |
| Python (venv `hearing/.venv`) | 3.11.14 | `.venv/bin/python --version` |
| pyclarity | **0.9.0** (PyPI, MIT) | `uv pip install pyclarity==0.9.0`; `importlib.metadata.version` |
| Clarity Challenge repo | commit **`9df6486fb0bddc7619b3b99f1b3a5c72c109a3ec`** (2026-07-13, merge of PR #442; latest release v0.9.0) | `git clone --depth 1` into `hearing/vendor/clarity-src`, `.git` then removed |
| numpy / scipy / soundfile / librosa / torch | 2.4.6 / 1.17.1 / 0.14.0 / 0.11.0 / 2.15.0 | `hearing/requirements.lock.txt` (full freeze) |

Licences:
- **Clarity Challenge toolkit: MIT.** Checked three ways: the `LICENSE` file at the cloned commit (copied to `hearing/LICENSE-clarity.txt`), the GitHub API `license` field (`spdx_id: MIT`), and pyclarity 0.9.0's wheel metadata (`License: MIT`, "Copyright (c) 2022 The PyClarity Team").
- **LibriSpeech: CC BY 4.0** (`https://www.openslr.org/12`, "License: CC BY 4.0"). Attribution: Panayotov et al., *LibriSpeech: an ASR corpus based on public domain audio books*, ICASSP 2015.
- **world/ scenes:** the CIPIC HRTF and Freesound CC0 sources are documented in `world/ASSETS.md` and `scene.json`. I did not re-check them here.

## 2. Speech data (demo)

- Archive: `https://www.openslr.org/resources/12/test-clean.tar.gz` (346,663,984 bytes). MD5 `32fa31d27d2e1cad72775fee3f4849a9`, matching `https://www.openslr.org/resources/12/md5sum.txt`.
- Demo speech: `LibriSpeech/test-clean/1089/134686/1089-134686-0000.flac` (16 kHz mono, 10.435 s). Transcript: "HE HOPED THERE WOULD BE STEW FOR DINNER TURNIPS AND CARROTS AND BRUISED POTATOES AND FAT MUTTON PIECES TO BE LADLED OUT IN THICK PEPPERED FLOUR FATTENED SAUCE".
- Demo babble: six other test-clean speakers, concatenated per speaker, panned to −75, −40, −10, 15, 45 and 70 degrees. Utterance IDs are printed by `make_demo.py` (§5.6).
- The archive and extracted tree are in `hearing/data/` (gitignored, 687 MB).

## 3. Profiles (`profiles.json`)

Source: Clarity's listener metadata test fixture `tests/test_data/metadata/listeners.json` (83 listeners, IDs L0001–L0083, on the 250, 500, 1k, 2k, 3k, 4k, 6k, 8k Hz grid). I chose three listeners by shape and checked them with pyclarity's `Audiogram.severity`. The full CEC listener set is not in the repo.

| Profile (my label) | Listener ID | Left, dB HL (250 → 8k Hz) | Right, dB HL | Clarity severity L / R |
|---|---|---|---|---|
| `mild` | L0091 | 25 35 25 25 30 40 35 40 | 20 20 20 15 30 35 35 40 | MILD / MILD |
| `moderate` | L0004 | 30 35 30 45 55 50 60 50 | 25 35 35 40 50 55 55 55 | MODERATE / MODERATE |
| `sloping_hf` | L0022 | 15 15 25 35 55 55 65 65 | 20 20 30 45 55 60 60 80 | MODERATE / SEVERE |
| `normal_hearing` (extra, reference only) | — | all 0 | all 0 | NOTHING / NOTHING |

`normal_hearing` is not one of the three requested profiles. It is the normal-hearing baseline that HASPI and MSBG need.

## 4. Components

### 4.1 NAL-R (`clarity.enhancer.nalr.NALR`)
`NALR(nfir=220, sample_rate=44100)`, built per ear from the profile audiogram. Published CEC2 defaults (`recipes/cec2/baseline/config.yaml`). The reference gains and FIR taps are in §5.2.

### 4.2 Compressor (`hearing_aid_chain.py`)
- **Default, `--compressor cec2`:** `clarity.enhancer.compressor.Compressor(fs=44100, threshold=0.35, attenuation=0.1, attack=50, release=1000, rms_buffer_size=0.064)`, then tanh soft clip and clip to [−1, 1]. Every value is from `recipes/cec2/baseline/config.yaml` and `recipes/cec2/baseline/enhance.py` in the Clarity repo at the commit above. No placeholders. The CEC3 baseline uses the same compressor values.
- **Optional, `--compressor mbc-cad2`:** `MultibandCompressor` with the crossover (353.55 … 5656.85 Hz), attack, release and threshold from `recipes/cad2/task1/baseline/config.yaml`. These are published. **Ratio (2:1) and make-up gain (0 dB) are placeholders.** The CAD2 baseline takes them per listener from `compressor_params.*.json`, which the repo does not contain.

### 4.3 HASPI (`clarity.evaluator.haspi.haspi_v2`, `haspi_v2_be`)
Used through `score.py` (`haspi_cec2`). §7 describes the convention.

### 4.4 MSBG (`clarity.evaluator.msbg.msbg.Ear`)
Used only in `simulate.py` for audible clips. **It is never scored** (reviewer decision). §5.3 and §5.6 show its runs.

## 5. Commands and key output

Commands are run from `hearing/` with the venv Python.

### 5.1 Environment check
```
$ .venv/bin/python -c "import clarity; print(clarity.__file__)"
hearing/.venv/lib/python3.11/site-packages/clarity/__init__.py
```

### 5.2 NAL-R reference (`nalr_reference.py`)
Unchanged from the previous run; the CEC2 chain uses the same NAL-R settings (nfir 220, 44.1 kHz).
```
$ .venv/bin/python nalr_reference.py
pyclarity 0.9.0  NAL-R nfir=220 fs=44100
profile        ear      band Hz      250      500     1000     2000     4000     6000
mild           left          HL    25.00    35.00    25.00    25.00    40.00    35.00
                           gain     0.00     7.10    13.00    11.00    14.65    13.10
                            FIR     2.78     7.44    12.46    11.22    14.52    13.13
mild           right         HL    20.00    20.00    20.00    15.00    35.00    35.00
                           gain     0.00     0.95     9.95     6.40    11.60    11.60
                            FIR     0.39     2.54     9.11     6.75    11.50    11.60
moderate       left          HL    30.00    35.00    30.00    45.00    50.00    60.00
                           gain     0.00     8.35    15.80    18.45    19.00    22.10
                            FIR     3.37     8.93    15.58    18.38    19.11    22.04
moderate       right         HL    25.00    35.00    35.00    40.00    55.00    55.00
                           gain     0.00     8.35    17.35    16.90    20.55    20.55
                            FIR     3.39     9.28    16.77    17.07    20.48    20.55
sloping_hf     left          HL    15.00    15.00    25.00    35.00    55.00    65.00
                           gain     0.00     0.40    12.50    13.60    18.80    21.90
                            FIR     0.23     2.73    11.90    13.78    18.83    21.84
sloping_hf     right         HL    20.00    20.00    30.00    45.00    60.00    60.00
                           gain     0.00     2.95    15.05    17.70    21.35    21.35
                            FIR     1.15     5.03    14.59    17.76    21.28    21.35
normal_hearing left          HL     0.00     0.00     0.00     0.00     0.00     0.00
                           gain     0.00     0.00     0.00     0.00     0.00     0.00
                            FIR     0.00     0.00     0.00     0.00     0.00     0.00
normal_hearing right         HL     0.00     0.00     0.00     0.00     0.00     0.00
                           gain     0.00     0.00     0.00     0.00     0.00     0.00
                            FIR     0.00     0.00     0.00     0.00     0.00     0.00

wrote .../hearing/nalr_gains.json
wrote .../hearing/nalr_fir.npz (8 FIR filters, 221 taps each)
```
"HL" is the audiogram at NAL-R's six bands, "gain" is the analytic insertion gain (formula from `clarity/enhancer/nalr.py`), and "FIR" is the measured response of pyclarity's 221-tap filter. The FIR departs from the analytic gain by up to 3.4 dB, at 250 Hz. Elsewhere under about 0.7 dB. A C port should test against `insertion_gain_db` in `nalr_gains.json` and against the taps in `nalr_fir.npz`.

### 5.3 Audible clip, MSBG (`simulate.py`), CLI
Not scored. Shown only to document the level behaviour.
```
$ .venv/bin/python simulate.py out/clean.wav moderate $SCRATCH/clean_mod_cli.wav
profile: moderate
sample_rate: 16000
in_samples: 166960
out_samples: 167045
in_rms: 0.001778279410790688
out_rms: 0.00011702554291357695
out_vs_in_db: -23.63438671136555
```

### 5.4 Score CLI (`score.py`), CEC2 convention
`REF` is the clean reference. `PROC` is the hearing-aid output. Here PROC is the **unaided** noisy mix, because no aid was applied.
```
$ .venv/bin/python score.py out/clean.wav out/noisy.wav moderate --ears both
convention: cec2
profile: moderate
seed: 0
calibration_gain_db: -3.6719478056958975e-09
ref_spl_db: 65.0
proc_spl_db: 68.02107622323834
haspi_left: 0.11472936352024352
haspi_right: 0.03268187767938342
haspi_be: 0.11472936352024352
ref: out/clean.wav
proc: out/noisy.wav

$ .venv/bin/python score.py out/clean.wav out/clean.wav moderate
convention: cec2
profile: moderate
seed: 0
calibration_gain_db: -3.6719478056958975e-09
ref_spl_db: 65.0
proc_spl_db: 65.0
haspi_be: 0.8270679784497618
```
The calibration gain is about 0 dB here because `clean.wav` is already at 65 dB SPL. Mono input is rejected: `ValueError: HASPI needs 2-channel (binaural) reference and processed signals`.

### 5.5 (removed)
Earlier runs of the MBC chain were replaced by the CEC2 chain. The MBC variant still runs (§5.9).

### 5.6 Demo build (`make_demo.py`)
Writes `clean.wav`, `noisy.wav` and the two audible MSBG clips. It does not score.
```
babble talkers (utterances): 1188-133604-0000, 121-121726-0000, 121-121726-0001, 1221-135766-0000, 1284-1180-0000, 1284-1180-0001, 1320-122612-0000, 1580-141083-0000, 1580-141083-0001
achieved SNR: 0.000 dB
clean RMS 0.001778 (65.00 dB SPL implied)
noisy RMS 0.002518 (68.02 dB SPL implied)
MSBG moderate (audible clip, not scored): clean.wav -> clean_with_loss.wav  out_vs_in=-23.63 dB
MSBG moderate (audible clip, not scored): noisy.wav -> noisy_with_loss.wav  out_vs_in=-20.72 dB
```

### 5.7 HASPI seed sensitivity (measured on the earlier code path)
HASPI's dither comes from numpy's global RNG. The rows below are the A-convention calls, which are the same `haspi_v2_be` call that `score.py` now makes, on the same inputs. They were run before the CEC2 refactor. I have not re-measured them after it. Five seeds, 0–4:
```
A clean vs clean | moderate: seeds 0-4 -> 0.8271, 0.8279, 0.8275, 0.8275, 0.8276 | mean 0.8275 sd 0.0003
A noisy vs clean | moderate: seeds 0-4 -> 0.1147, 0.1145, 0.1147, 0.1150, 0.1147 | mean 0.1147 sd 0.0002
```

### 5.8 Scene evaluation (`eval_scene.py`), smoke test on `world/out/cafe/`
Smoke test: "processed" = `mix_binaural.wav` itself. So the first two rows must be identical.
```
$ .venv/bin/python eval_scene.py world/out/cafe world/out/cafe/mix_binaural.wav --json out/eval_cafe_smoke.json
  mild         unprocessed_mix  haspi=0.8801  nalr_gain=+9.27 dB  comp_active=0.0000  peak=0.123
  mild         processed        haspi=0.8801  nalr_gain=+9.27 dB  comp_active=0.0000  peak=0.123
  mild         clean_ceiling    haspi=0.9998  nalr_gain=+8.60 dB  comp_active=0.0000  peak=0.131
  moderate     unprocessed_mix  haspi=0.6811  nalr_gain=+15.81 dB  comp_active=0.0000  peak=0.226
  moderate     processed        haspi=0.6811  nalr_gain=+15.81 dB  comp_active=0.0000  peak=0.226
  moderate     clean_ceiling    haspi=0.9979  nalr_gain=+15.31 dB  comp_active=0.0000  peak=0.234
  sloping_hf   unprocessed_mix  haspi=0.7207  nalr_gain=+14.29 dB  comp_active=0.0000  peak=0.226
  sloping_hf   processed        haspi=0.7207  nalr_gain=+14.29 dB  comp_active=0.0000  peak=0.226
  sloping_hf   clean_ceiling    haspi=0.9986  nalr_gain=+14.41 dB  comp_active=0.0000  peak=0.227
scene: cafe  reference: stems/target_speech.wav  processed: world/out/cafe/mix_binaural.wav
calibration: -28.20 dB gain, reference at 65.00 dB SPL, seed 38291044, ears: be
profile        unprocessed mix   processed   clean ceiling
mild                    0.8801      0.8801          0.9998
moderate                0.6811      0.6811          0.9979
sloping_hf              0.7207      0.7207          0.9986
wrote out/eval_cafe_smoke.json
```
Run time: 4 min 45 s (9 chain + HASPI evaluations of a 30 s binaural scene). Seed is `md5("cafe") % 10**8 = 38291044`, as in CEC2's `evaluate.py`.

Reading the table:
- The smoke test passes: processed = mix gives identical rows, as expected.
- The unprocessed mix through NAL-R scores 0.88 (mild), 0.68 (moderate) and 0.72 (sloping). The ceiling (clean through NAL-R) is near 1.0.
- The **compressor is inert** (`comp_active=0.0000` on every row). See §5.9.

### 5.9 Chain variants: when the compressor engages
Run on the demo speech, moderate profile.
```
== cec2, speech at 65 dB SPL (calibrated) ==
out_rms 0.006724
left: {'nalr_rms_gain_db': 11.411089947957379, 'compressor_active_fraction': 0.0, 'peak': 0.12513277909515141}
right: {'nalr_rms_gain_db': 11.688244791822644, 'compressor_active_fraction': 0.0, 'peak': 0.12701091021699984}

== cec2, speech at LibriSpeech native level (RMS 0.0466) ==
out_rms 0.112325
left: {'nalr_rms_gain_db': 11.411089946772186, 'compressor_active_fraction': 0.06140259424331674, 'peak': 0.9858622823489238}
right: {'nalr_rms_gain_db': 11.68824479154372, 'compressor_active_fraction': 0.06572054108999922, 'peak': 0.9890813962186014}

== mbc-cad2 (placeholder ratio 2:1), speech at 65 dB SPL ==
left: {'nalr_rms_gain_db': 11.411089947957379, 'compressor_active_fraction': nan, 'peak': 0.09837676473831476}
right: {'nalr_rms_gain_db': 11.688244791822644, 'compressor_active_fraction': nan, 'peak': 0.10621218817902883}
```
The CEC2 compressor's threshold is 0.35 on a linear scale. Under the 120 dB SPL = RMS 1.0 calibration, that is 120 + 20·log10(0.35) = **110.9 dB SPL**. At 65 dB SPL speech it never engages. At LibriSpeech's native digital level (RMS 0.0466) it engages on about 6% of samples. The `nan` for the CAD2 MBC is because its band compressors do not report an active fraction.

## 6. Calibration convention

`common.py`: RMS 1.0 = 120 dB SPL (pyclarity MSBG's `equiv_0db_spl + ahr`, also passed to HASPI as `level1`). Speech at 65 dB SPL is RMS 0.00178 (about −55 dBFS).

`eval_scene.py` and `score.py` apply one gain to all signals in a comparison. That gain puts the **reference** at 65 dB SPL. The gain comes from the reference's overall RMS. This keeps the aid's gain and the mix-to-speech ratio, and fixes the absolute level. The reference for the scene is `scene.json`'s `target_speech` stem. In the cafe scene the gain was −28.20 dB.

## 7. Scoring convention: CEC2 only

The reviewer decided that every published number uses the CEC2 convention. It is implemented in `score.py` and `eval_scene.py`.

- **PROC** is the hearing-aid output, meaning the signal delivered to the ear. It is never an MSBG simulation.
- **REF** is the clean, unprocessed reference (`haspi_cec2`).
- The listener audiogram is passed **inside HASPI**. HASPI applies the loss to PROC only, because the reference is normal-hearing in intelligibility mode (`clarity/evaluator/haspi/eb.py`: `hearing_loss_x = zeros` when `itype == 0`). This is the convention in `recipes/cec2/baseline/evaluate.py`: `haspi_v2_be(..., listener=listener)` on the `HA-output` file.
- The score is better-ear (`be`, default), i.e. `max(left, right)`, as in `haspi_v2_be`. `--ears left|right|both` is available.
- Calibration as in §6. HASPI `level1 = 120`.
- Seed: `score.py` defaults to 0. `eval_scene.py` uses `md5(scene_id) % 1e8`, as CEC2 does.

### 7.1 What `eval_scene.py` computes
For each profile (mild, moderate, sloping_hf), three conditions. Each signal goes through the same chain (NAL-R, then the CEC2 compressor), and each result is scored against the clean target with `haspi_cec2`.

| Condition | Signal through the chain | Meaning |
|---|---|---|
| `unprocessed_mix` | the scene mix | the aid alone, with no separation |
| `processed` | the Earshot output WAV | separation or enhancement, then the aid |
| `clean_ceiling` | the clean target | the best this chain can do on this scene |

I read "processed" as the Earshot AI output before NAL-R and the compressor. That matches the README, where `earshot-out` owns NAL-R fitting and the compressor. If the team means the processed WAV already contains the aid, pass that file and use `score.py` directly.

### 7.2 Reference caveat
The `target_speech` stem in `world/out/` is **wet**. `scenes.py` applies the room RIR (rt60 0.35 s, wet −12 dB) to every stem and to the mix. CEC2 uses the **anechoic** target, level-matched to the reverberant one. The stems here are the only target signal available. So the clean ceiling includes the room, and the scores are pessimistic against CEC2. A dry target would fix this. The world/ generator would need to write the dry binaural stem.

### 7.3 Why the compressor does nothing here
§5.9. The published CEC2 threshold (0.35, linear) is about 111 dB SPL under this calibration. The team needs to decide which level the compressor threshold should mean. Options:
- keep the published CEC2 value and accept that the compressor only acts as a limiter at loud input, or
- set the threshold in dB SPL for the Earshot calibration. That is a design decision for the team, and I have not made it.

### 7.4 MSBG conventions removed
Earlier versions scored MSBG output in several ways (conventions A, B, B', C in the previous report). Those scores are gone from `score.py` and `make_demo.py`. The double-count pitfall still applies. Never pass MSBG output to `score.py` as PROC, because the loss would be counted twice.

## 8. Errors found and fixes

1. **MSBG level convention.** For the moderate profile on a 65 dB SPL speech file, MSBG output is −23.6 dB relative to input. The no-loss profile is −3.1 dB. The calibration is kept in the output so the loss shows as a level drop (`common.py`).
2. **HASPI double-counted the loss** (earlier convention C, 0.0294). Found when MSBG outputs were scored with the listener inside HASPI. MSBG output is now never scored (§7.4).
3. **HASPI is not deterministic.** Dither uses numpy's global RNG (`clarity/evaluator/haspi/ebm.py:195`). Fixed by seeding before each call. Seed spread is about 0.0003 (§5.7).
4. **Multi-band compressor returned shape (1, N)** for 1-D input, which broke the WAV writer. Fixed by flattening the output.
5. **`clarity.__version__` does not exist** in pyclarity 0.9.0. Fixed with `importlib.metadata`.
6. **Left-ear-only probe confused the comparison.** The first probe gave 0.7724. The better-ear score for the same signals is 0.8271, because the right ear is better for the moderate profile. Verified with `--ears left` and `--ears right`.
7. **Reversed argument order in one CLI check.** The order is `REF PROC`. Corrected in §5.4.
8. **Compressor threshold mislabelled in my first docstring** as 109 dB SPL. The correct value is 110.9 dB SPL (§5.9). Corrected in `hearing_aid_chain.py`.

## 9. Not verified, or limits

- No comparison with published Clarity scores. The numbers are consistency checks, not a benchmark.
- **Wet reference** (§7.2). The CEC2 ceiling uses an anechoic target. Ours does not.
- **Compressor inert at this calibration** (§5.9, §7.3). The default chain is NAL-R only in practice.
- **One scene** for the eval (cafe, seed 42) and **one utterance** for the demo. The café scene is synthetic: CC0 Freesound café ambience plus LibriSpeech speakers, not a recording of one place.
- **CAD2 MBC ratio and make-up gain** are placeholders (§4.2). This affects only `--compressor mbc-cad2`.
- **Processed-signal meaning** (§7.1): read as the pre-aid AI output. Confirm with the team.
- Listener audiograms come from Clarity's test fixture, not the full CEC set. Profile names are my labels.
- NAL-R is the pyclarity formula. I have not checked it against the original paper (Byrne & Dillon 1986, cited from memory).
- The aided output exceeds full scale at native level (peak 0.99 after tanh is fine, but raw NAL-R output reached about 1.4 with the old MBC). The CEC2 soft clip keeps the output within [−1, 1]. The README limiter is still needed.
- The earlier A-convention seed numbers (§5.7) were measured before the CEC2 refactor, not after.
- I did not check the licences of the original MATLAB MSBG and HASPI code.

## 10. Files

| File | What it does |
|---|---|
| `common.py` | Calibration constants, profile loading, WAV I/O (float32), resampling |
| `profiles.json` | The profiles in §3, with source listener IDs and commit |
| `score.py` | `score.py REF.wav PROC.wav PROFILE [--convention cec2] [--ears be\|left\|right\|both] [--seed N] [--json]`. CEC2 HASPI v2 |
| `eval_scene.py` | `eval_scene.py SCENE_DIR PROCESSED.wav [--ears ...] [--seed N] [--json out.json]`. Three conditions × three profiles |
| `hearing_aid_chain.py` | `hearing_aid_chain.py IN.wav PROFILE OUT.wav [--compressor cec2\|mbc-cad2]`. NAL-R + CEC2 compressor (default) |
| `nalr_reference.py` | Per-band NAL-R gains; writes `nalr_gains.json` and `nalr_fir.npz` |
| `simulate.py` | `simulate.py IN.wav PROFILE OUT.wav`. MSBG, for audible clips only, never scored |
| `make_demo.py` | Builds `out/clean.wav`, `out/noisy.wav` and the two MSBG clips |
| `out/` | `clean.wav`, `noisy.wav`, `clean_with_loss.wav`, `noisy_with_loss.wav` (audible, not scored), `eval_cafe_smoke.json` |
| `requirements.txt` / `requirements.lock.txt` | `pyclarity==0.9.0` / full freeze |
| `LICENSE-clarity.txt` | MIT licence of Clarity |

## 11. Reproduce

```sh
cd hearing

# 1. Environment (uv at ~/.local/bin/uv)
~/.local/bin/uv venv --python 3.11 .venv
~/.local/bin/uv pip install --python .venv/bin/python -r requirements.txt

# 2. LibriSpeech test-clean (CC BY 4.0), checked against the OpenSLR md5 (demo only)
mkdir -p data/librispeech && cd data/librispeech
curl -L -o test-clean.tar.gz https://www.openslr.org/resources/12/test-clean.tar.gz
md5 -q test-clean.tar.gz            # expect 32fa31d27d2e1cad72775fee3f4849a9 (Linux: md5sum)
mkdir -p extracted && tar -xzf test-clean.tar.gz -C extracted
cd ../..

# 3. Clarity source, for the baseline configs (optional)
git clone https://github.com/claritychallenge/clarity vendor/clarity-src
git -C vendor/clarity-src checkout 9df6486fb0bddc7619b3b99f1b3a5c72c109a3ec

# 4. Demo audio and NAL-R reference
.venv/bin/python nalr_reference.py
.venv/bin/python make_demo.py

# 5. Scene evaluation (needs world/out/<scene>/ from world/scenes.py)
.venv/bin/python eval_scene.py ../world/out/cafe ../world/out/cafe/mix_binaural.wav --json out/eval_cafe_smoke.json

# 6. Individual tools
.venv/bin/python score.py out/clean.wav out/noisy.wav moderate --ears both
.venv/bin/python hearing_aid_chain.py out/clean.wav moderate $SCRATCH/chain.wav
```
Use a scratch directory for temporary output. The scripts take paths as arguments.

## QNX outputs

Scope: the 78 canonical captures in `bridge/out/haspi/score_index.json`, taken from `bridge/out/haspi/`. Captures are listed only by the index. Superseded attempts and calibration probes are not scored. Results are scored by `score_qnx.py` and `empathy_qnx.py`. Outputs are in `out/qnx/`.

Scoring convention: CEC2, same as §7. HASPI v2 better-ear against the anechoic dry target stem (`target_dry_stem`). The listener audiogram goes inside HASPI. Speech at 65 dB SPL. Seed `md5(scene_id) % 1e8`, shared by all conditions of a scene. The unaided condition is the scene mix with no processing, scored with the moderate audiogram. MSBG is not scored.

Alignment: the measured delay in `meta.json`, `latency_samples`, is 174 for every capture (64 alignment + 110 FIR group delay). It is shifted before scoring. HASPI's own alignment (no shift) is also reported. They differ by more than 0.001 on 1 of 78 captures (`scene_0008_kitchen`, fitted RAW: 0.3451 meta vs 0.3433 own). Mean difference +0.00002. A waveform cross-correlation lag gives 174 samples on 75 captures and 173 on 3. The `in.wav` of every capture matches its scene mix exactly (max abs diff 0.0).

### Scores (HASPI v2, better ear, CEC2)

| Set | Condition | Profile | n | Mean | 95% CI (mean) | Median | 95% CI (median) | Ladder BIG share | Ladder RAW share |
|---|---|---|---:|---:|---|---:|---|---:|---:|
| demo (30 s) | Earshot | mild | 6 | 0.904 | 0.826 to 0.971 | 0.923 | 0.793 to 0.995 | 0.998 | 0.001 |
| demo (30 s) | Earshot | moderate | 6 | 0.834 | 0.714 to 0.940 | 0.865 | 0.661 to 0.977 | 0.996 | 0.001 |
| demo (30 s) | Earshot | sloping_hf | 6 | 0.877 | 0.792 to 0.956 | 0.888 | 0.752 to 0.990 | 0.998 | 0.000 |
| eval (6 s) | Earshot (AI on) | moderate | 30 | 0.627 | 0.511 to 0.739 | 0.707 | 0.587 to 0.804 | 0.996 | 0.001 |
| eval (6 s) | fitted RAW (no AI) | moderate | 30 | 0.517 | 0.406 to 0.628 | 0.536 | 0.345 to 0.689 | 0.000 | 1.000 |
| eval (6 s) | unaided mix | moderate | 30 | 0.537 | 0.442 to 0.634 | 0.532 | 0.384 to 0.617 | — | — |

The demo rows have no unaided or RAW baseline, so they can't be compared with the eval rows. The eval Earshot and demo moderate rows are different scenes.

### Paired differences (eval, moderate, n = 30)

| Comparison | Mean diff | 95% CI (mean) | Median diff | Earshot worse / better |
|---|---:|---|---:|---|
| Earshot − fitted RAW | +0.111 | +0.058 to +0.166 | +0.076 | 2 / 28 |
| Earshot − unaided | +0.090 | +0.036 to +0.149 | +0.066 | 6 / 24 |
| fitted RAW − unaided | −0.020 | −0.056 to +0.016 | −0.017 | 18 / 12 |

Earshot is worse than unaided on 6 of 30 scenes: `scene_0005_talk_with_friend`, `scene_0006_cafe`, `scene_0013_street`, `scene_0018_cafe`, `scene_0024_cafe`, `scene_0026_kitchen`. Earshot is worse than fitted RAW on `scene_0006_cafe` and `scene_0026_kitchen`.

Reading: in this set, fitting alone (RAW) does not beat unaided. Its CI includes zero. The AI path adds about +0.11 over RAW and about +0.09 over unaided, and both CIs exclude zero. These are simulated scenes scored by an intelligibility index, not measured listener outcomes.

### Skipped and flagged captures

- Skipped by `exclude_from_haspi` or midstream host repeats: **0** (`skipped` in `summary.json` is empty). Every index entry had `host_repeat_before_end_count = 0`.
- `host_contention_suspected = true`: ai_mild 3/6, ai_moderate 6/36, ai_sloping_hf 3/6, raw_moderate 0/30. The flag is a diagnostic from the capture report. These captures are scored and not excluded. No sensitivity analysis without them was run.

### Empathy clips

`out/qnx/empathy/manifest.json`. Six demo scenes at fit moderate, listener L0004. Each scene has four 30.0 s stereo 44.1 kHz 16-bit WAVs: `a_unaided_msbg`, `b_earshot_msbg`, `c_mix_normal`, `d_earshot_normal`. MSBG is a simulation (pyclarity 0.9.0), not a clinical model, and is not scored. MSBG is run at 65 dB SPL speech, with one gain taken from the unaided mix and shared with the Earshot output. Each scene has one shared output gain, so the loudest clip peaks at −3.0 dBFS and the relative levels are kept. The Earshot clips are shifted by the 174-sample latency; their last 174 samples are zero-filled because the 30 s capture ends there (recorded in the manifest).

### Caveats

- Eval scenes are 6 s (n = 30). Demo scenes are 30 s (n = 6 per fit). These are single utterances per scene, not a held-out set.
- The reference is the dry stem, so this follows CEC2. The §7.2 wet-reference caveat does not apply here.
- Earlier smoke runs on `bridge/out/real-normal` and `real-moderate` were **talk_with_friend**, not the café scene. They are not in the batch results.
- The fixed latency (174) is the one `meta.json` reports for every condition. It is not measured per scene. The cross-correlation check agrees to within 1 sample.
- HASPI is one seed per scene, not a sweep. Results are not compared with published CEC scores.
