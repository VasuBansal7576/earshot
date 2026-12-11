# Earshot World Scene Generator Report

## What Was Built

Inside `/Users/vasu/Desktop/Earshot/world/` using a `uv`-managed Python 3.11 virtual environment ([`world/.venv`](/Users/vasu/Desktop/Earshot/world/.venv)):

1. **[`world/synth.py`](/Users/vasu/Desktop/Earshot/world/synth.py)** — Deterministic synthesizers at 16 kHz:
   - Original background music (`synthesize_music`): deterministic chord progressions, electric-piano pad, bass, and soft brushed drums (`lofi` and `acoustic` styles).
   - Emergency sirens (`wail`, `yelp`, `hilo`) + `apply_doppler` (physical time-varying propagation delay `r(t)/343.0`, inverse-distance gain, air absorption).
   - UL 217 Temporal-Three (T3) smoke alarm (~3.1 kHz, 0.5 s on/off × 3 + 1.5 s off).
   - UL 2034 Temporal-Four (T4) CO alarm (~3.1 kHz, 4 × 0.1 s on/off + 5.0 s off).
   - Indoor HVAC/appliance hum + wall clock tick (`synthesize_home_hum`).
2. **[`world/spatial.py`](/Users/vasu/Desktop/Earshot/world/spatial.py)** — 3D binaural rendering with CIPIC HRTFs:
   - Loads CIPIC `.mat` HRIRs (`hrir_021.mat`, `hrir_003.mat`, `hrir_165.mat`), resamples 44.1 kHz → 16 kHz (`resample_poly`), converts listener-centered `(azimuth, elevation)` into CIPIC interaural-polar coordinates with bilinear grid interpolation.
   - `spatialize_static`, `spatialize_diffuse` (4-azimuth decorrelated surround bed), and `spatialize_moving` (20 ms hop Hann OLA for moving Doppler trajectories).
   - `make_room_rir` + `apply_room_reverb`: applies the identical linear stereo room impulse response to every stem and the mix so stems sum to `mix_binaural.wav`.
3. **[`world/sources.py`](/Users/vasu/Desktop/Earshot/world/sources.py)** — Deterministic accessor for LibriSpeech `test-clean` (2,620 FLAC files across 40 speakers, CC BY 4.0), multi-talker babble builder (`build_babble_voices`, 8–12 non-overlapping speakers), and the 12 verified CC0 Freesound WAVs.
4. **[`world/scenes.py`](/Users/vasu/Desktop/Earshot/world/scenes.py)** — Seeded scene generator with single-function level calibration (`configure_levels(target_speech_dbfs)` / `--target-speech-dbfs`) supporting 6 recipes. Each scene writes `mix_binaural.wav`, per-source wet binaural stems (`stems/<source>.wav`), the anechoic HRTF-only CEC2 reference (`stems/target_speech_dry.wav`, sample-aligned at lag 0), and `scene.json` (recording `"target_dry_stem"`):
   - `cafe`: target talker at 0°/1.0 m, 2 other-table talkers, 8–12 voice LibriSpeech diffuse café babble, CC0 dishes, synthesized lo-fi café music, and a Doppler siren passing behind (`t=12.0..21.0 s` in 30 s demo).
   - `talk_with_friend`: target talker in front at 1.0 m, 2 other-table talkers, 8–12 voice LibriSpeech diffuse café babble, CC0 dishes, and a Doppler siren passing behind at a scripted time.
   - `street`: target talker, CC0 street ambience, Doppler passing car, CC0 car horn, Doppler passing siren.
   - `kitchen`: target talker, second talker, CC0 kitchen sink/cooking ambience, CC0 dishes, synthesized acoustic counter music.
   - `park`: target talker, distant passerby speech, CC0 park ambience, elevated CC0 birdsong (+25°..+40°), distant Doppler car.
   - `home_alone`: synthesized home hum/clock, synthesized lo-fi room music, optional speech, UL 217 T3 smoke alarm, UL 2034 T4 CO alarm.
5. **[`world/ASSETS.md`](/Users/vasu/Desktop/Earshot/world/ASSETS.md)** — Verified source URLs, licences, verbatim CIPIC copyright notice, YouTube-ready LibriSpeech CC BY 4.0 attribution line, and removed-asset log.

---

## How to Run

```bash
cd /Users/vasu/Desktop/Earshot/world

# Generate the 6 x 30 s demos (5 envs + talk_with_friend) and 200 x 6 s eval scenes
.venv/bin/python scenes.py --demo --eval-count 200 --seed 42 --target-speech-dbfs -21.0

# Adjust all scene levels coherently from one target speech dBFS setting
.venv/bin/python scenes.py --recipe talk_with_friend --seed 777 --duration 30.0 --target-speech-dbfs -18.0 --out-dir out/custom

# Convert the 6 demo mixes to 44.1 kHz stereo MP3 previews
mkdir -p out/preview
for s in cafe street kitchen park home_alone talk_with_friend; do
  ffmpeg -y -loglevel error -i "out/${s}/mix_binaural.wav" -ar 44100 -ac 2 -b:a 192k "out/preview/${s}.mp3"
done
```

Programmatic level configuration uses `configure_levels(target_speech_dbfs)` in [`world/scenes.py`](/Users/vasu/Desktop/Earshot/world/scenes.py) (and the `target_speech_dbfs` parameter of `generate_scene(...)`).

---

## Demo Scene WAV Paths (16 kHz, 2ch, 30 s) & MP3 Previews (44.1 kHz, 2ch)

| Scene | Seed | 16 kHz Binaural Mix WAV | Stems & Ground Truth | 44.1 kHz Stereo MP3 Preview |
|---|---|---|---|---|
| `cafe` | `42` | `/Users/vasu/Desktop/Earshot/world/out/cafe/mix_binaural.wav` | `/Users/vasu/Desktop/Earshot/world/out/cafe/stems/` & `scene.json` | `/Users/vasu/Desktop/Earshot/world/out/preview/cafe.mp3` |
| `street` | `143` | `/Users/vasu/Desktop/Earshot/world/out/street/mix_binaural.wav` | `/Users/vasu/Desktop/Earshot/world/out/street/stems/` & `scene.json` | `/Users/vasu/Desktop/Earshot/world/out/preview/street.mp3` |
| `kitchen` | `244` | `/Users/vasu/Desktop/Earshot/world/out/kitchen/mix_binaural.wav` | `/Users/vasu/Desktop/Earshot/world/out/kitchen/stems/` & `scene.json` | `/Users/vasu/Desktop/Earshot/world/out/preview/kitchen.mp3` |
| `park` | `345` | `/Users/vasu/Desktop/Earshot/world/out/park/mix_binaural.wav` | `/Users/vasu/Desktop/Earshot/world/out/park/stems/` & `scene.json` | `/Users/vasu/Desktop/Earshot/world/out/preview/park.mp3` |
| `home_alone` | `446` | `/Users/vasu/Desktop/Earshot/world/out/home_alone/mix_binaural.wav` | `/Users/vasu/Desktop/Earshot/world/out/home_alone/stems/` & `scene.json` | `/Users/vasu/Desktop/Earshot/world/out/preview/home_alone.mp3` |
| `talk_with_friend` | `547` | `/Users/vasu/Desktop/Earshot/world/out/talk_with_friend/mix_binaural.wav` | `/Users/vasu/Desktop/Earshot/world/out/talk_with_friend/stems/` & `scene.json` | `/Users/vasu/Desktop/Earshot/world/out/preview/talk_with_friend.mp3` |

Evaluation dataset: 200 seeded 6 s scenes in `/Users/vasu/Desktop/Earshot/world/out/eval/` (`index.json`, `34` cafe, `34` street, `33` kitchen, `33` park, `33` home_alone, `33` talk_with_friend; across CIPIC subjects `subject_003` (67), `subject_021` (67), `subject_165` (66)).

---

## Observed Generation & Verification Output

```text
[demo] cafe: seed=42, sources=7, mix_dbfs=-22.21
[demo] street: seed=143, sources=5, mix_dbfs=-23.16
[demo] kitchen: seed=244, sources=5, mix_dbfs=-27.27
[demo] park: seed=345, sources=5, mix_dbfs=-29.97
[demo] home_alone: seed=446, sources=5, mix_dbfs=-24.3
[demo] talk_with_friend: seed=547, sources=6, mix_dbfs=-21.17
[eval] generated 25/200 scenes
[eval] generated 50/200 scenes
[eval] generated 75/200 scenes
[eval] generated 100/200 scenes
[eval] generated 125/200 scenes
[eval] generated 150/200 scenes
[eval] generated 175/200 scenes
[eval] generated 200/200 scenes
[xcorr] cafe             | lag_L=+0, r_L=0.9449 | lag_R=+0, r_R=0.9525
[xcorr] street           | lag_L=+0, r_L=0.9890 | lag_R=+0, r_R=0.9827
[xcorr] kitchen          | lag_L=+0, r_L=0.9089 | lag_R=+0, r_R=0.9290
[xcorr] park             | lag_L=+0, r_L=0.9906 | lag_R=+0, r_R=0.9899
[xcorr] home_alone       | lag_L=+0, r_L=0.9416 | lag_R=+0, r_R=0.9365
[xcorr] talk_with_friend | lag_L=+0, r_L=0.9539 | lag_R=+0, r_R=0.9372
Verified 6 demos + 200 eval scenes (total 206):
  peak_lag_L set={0}, peak_lag_R set={0}
  r_L range=[0.9064, 0.9948], r_R range=[0.9065, 0.9954]
  max_stem_sum_err=0.000183
```
