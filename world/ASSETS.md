# Earshot World Assets & Verified Licences

All external assets in `world/assets/` were inspected and verified before use. Every generated `scene.json` also embeds the per-source licence, source URL, and attribution metadata for every file used in that scene.

Total downloaded asset storage: `398 MB` (`world/assets/`).

---

## 1. Speech Corpus & Video CREDITS Attribution

| Asset | Subset | Source URL | Licence | Licence URL |
|---|---|---|---|---|
| LibriSpeech ASR corpus | `test-clean` (`assets/librispeech/LibriSpeech/test-clean/`, 2,620 `.flac` utterances, 16 kHz) | https://www.openslr.org/12 (mirror download: https://openslr.trmal.net/resources/12/test-clean.tar.gz) | Creative Commons Attribution 4.0 International (CC BY 4.0) | https://creativecommons.org/licenses/by/4.0/ |

Used for both foreground/interference talkers and 8–12 voice diffuse café crowd babble. Individual reader IDs and names from `SPEAKERS.TXT` are recorded per stem in each `scene.json`.

**Video Description / CREDITS Attribution Line (CC BY 4.0):**
> Speech audio from the LibriSpeech ASR corpus (`test-clean`) by Vassil Panayotov et al. (openslr.org/12), derived from LibriVox public-domain recordings and licensed under CC BY 4.0 (creativecommons.org/licenses/by/4.0/).

---

## 2. Head-Related Transfer Functions (HRTFs)

| Asset | Files | Source URL | Licence URL |
|---|---|---|---|
| CIPIC HRTF Database (Release 1.1, Oct 21, 2001) | `assets/cipic/hrir_021.mat` (KEMAR large pinnae), `assets/cipic/hrir_165.mat` (KEMAR small pinnae), `assets/cipic/hrir_003.mat` (human subject 003), `assets/cipic/read_me.txt` | https://github.com/amini-allight/cipic-hrtf-database | https://raw.githubusercontent.com/amini-allight/cipic-hrtf-database/master/read_me.txt |

**Verbatim CIPIC Copyright & Use of Materials Notice (`assets/cipic/read_me.txt`):**

```text
Copyright
---------

Copyright (c) 2001 The Regents of the University of California. All Rights Reserved


Disclaimer
---------

THE REGENTS OF THE UNIVERSITY OF CALIFORNIA MAKE NO REPRESENTATION OR 
WARRANTIES WITH RESPECT TO THE CONTENTS HEREOF AND SPECIFICALLY DISCLAIM ANY 
IMPLIED WARRANTIES OR MERCHANTABILITY OR FITNESS FOR ANY PARTICULAR PURPOSE.

Further, the Regents of the University of California reserve the right to 
revise this software and/or documentation and to make changes from time to 
time in the content hereof without obligation of the Regents of the University 
of California to notify any person of such revision or change.


Use of Materials
----------------
                        
The Regents of the University of California hereby grant users permission to 
reproduce and/or use materials available therein for any purpose- educational, 
research or commercial. However, each reproduction of any part of the 
materials must include the copyright notice, if it is present.

In addition, as a courtesy, if these materials are used in published research, 
this use should be acknowledged in the publication. If these materials are 
used in the development of commercial products, the Regents of the University 
of California request that written acknowledgment of such use be sent to:

     CIPIC- Center for Image Processing and Integrated Computing
     University of California
     1 Shields Avenue
     Davis, CA 95616-8553
```

---

## 3. Environmental, Foley & Vehicle Clips (CC0 1.0 Universal Only)

Each Freesound page below was fetched and verified to link explicitly to `https://creativecommons.org/publicdomain/zero/1.0/`, and its sound description was verified to be an original field/foley recording free of background music or third-party loops. Downloaded `-hq.mp3` previews were converted to 16 kHz mono WAV under `assets/freesound/` and indexed in `assets/freesound_manifest.json`.

| Local File | Freesound ID | Title | Author | Source URL | Licence | Licence URL | Attribution Text |
|---|---|---|---|---|---|---|---|
| `assets/freesound/dishes_316643.wav` | `316643` | `dishes clearing.aiff` | `bevibeldesign` | https://freesound.org/people/bevibeldesign/sounds/316643/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'dishes clearing.aiff'` by `bevibeldesign` (Freesound), CC0 1.0 |
| `assets/freesound/dishes_426875.wav` | `426875` | `Dishes` | `katfolker` | https://freesound.org/people/katfolker/sounds/426875/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'Dishes'` by `katfolker` (Freesound), CC0 1.0 |
| `assets/freesound/street_723607.wav` | `723607` | `Ciudad de Mexico DF Colonia Roma Busy Street traffic urban city ambience Ed Larez VSNR` | `visionear` | https://freesound.org/people/visionear/sounds/723607/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'Ciudad de Mexico DF Colonia Roma Busy Street traffic urban city ambience Ed Larez VSNR'` by `visionear` (Freesound), CC0 1.0 |
| `assets/freesound/street_608158.wav` | `608158` | `Street People Cars City Fantasy Traffic Noise Ambience Atmosphere - Mastered ST.wav` | `szegvari` | https://freesound.org/people/szegvari/sounds/608158/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'Street People Cars City Fantasy Traffic Noise Ambience Atmosphere - Mastered ST.wav'` by `szegvari` (Freesound), CC0 1.0 |
| `assets/freesound/car_441881.wav` | `441881` | `car passing by.wav` | `brunobegot` | https://freesound.org/people/brunobegot/sounds/441881/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'car passing by.wav'` by `brunobegot` (Freesound), CC0 1.0 |
| `assets/freesound/car_268865.wav` | `268865` | `car passing by in distance` | `PhilllChabbb` | https://freesound.org/people/PhilllChabbb/sounds/268865/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'car passing by in distance'` by `PhilllChabbb` (Freesound), CC0 1.0 |
| `assets/freesound/horn_83465.wav` | `83465` | `Car Horn.wav` | `bsumusictech` | https://freesound.org/people/bsumusictech/sounds/83465/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'Car Horn.wav'` by `bsumusictech` (Freesound), CC0 1.0 |
| `assets/freesound/horn_371833.wav` | `371833` | `J1_Car_Horn.mp3` | `Iamgiorgio` | https://freesound.org/people/Iamgiorgio/sounds/371833/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'J1_Car_Horn.mp3'` by `Iamgiorgio` (Freesound), CC0 1.0 |
| `assets/freesound/kitchen_862603.wav` | `862603` | `Kitchen Ambience` | `BeaconStudio` | https://freesound.org/people/BeaconStudio/sounds/862603/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'Kitchen Ambience'` by `BeaconStudio` (Freesound), CC0 1.0 |
| `assets/freesound/kitchen_693965.wav` | `693965` | `dish select.wav` | `BeroundSound` | https://freesound.org/people/BeroundSound/sounds/693965/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'dish select.wav'` by `BeroundSound` (Freesound), CC0 1.0 |
| `assets/freesound/park_861427.wav` | `861427` | `City Park Birds Busy Road Background` | `qubodup` | https://freesound.org/people/qubodup/sounds/861427/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'City Park Birds Busy Road Background'` by `qubodup` (Freesound), CC0 1.0 |
| `assets/freesound/birds_852999.wav` | `852999` | `Birdsong and Chirping in a Quiet Natural Setting` | `hoshisato` | https://freesound.org/people/hoshisato/sounds/852999/ | CC0 1.0 Universal | https://creativecommons.org/publicdomain/zero/1.0/ | `'Birdsong and Chirping in a Quiet Natural Setting'` by `hoshisato` (Freesound), CC0 1.0 |

---

## 4. Synthesized Sources (`world/synth.py`)

Generated purely in Python/NumPy/SciPy (zero external audio files):

- **Original Background Music (`synthesize_music`)**: Deterministic chord progressions (`ii7–V7–Imaj7–vi7`, `Imaj7–iii7–IVmaj7–V6`, `i7–iv7–bVIImaj7–bIIImaj7`) with warm electric-piano pad, plucked bass, and soft brushed drums (`lofi` and `acoustic` styles). Replaces all external music clips.
- **Emergency Sirens (`synthesize_siren`, `apply_doppler`)**: `wail`, `yelp`, and `hilo` patterns with physical propagation-delay Doppler shift (`tau(t) = r(t) / 343.0`), inverse-distance gain, and air-absorption lowpass.
- **Smoke Alarm (`synthesize_smoke_alarm_t3`)**: UL 217 Temporal-Three (T3) pattern (0.5 s on / 0.5 s off × 3, 1.5 s pause; 4.0 s cycle) at ~3.1 kHz.
- **Carbon Monoxide Alarm (`synthesize_co_alarm_t4`)**: UL 2034 Temporal-Four (T4) pattern (4 × 0.1 s on / 0.1 s off, 5.0 s pause; 5.8 s cycle) at ~3.1 kHz.
- **Home Room Tone (`synthesize_home_hum`)**: Low-passed HVAC noise floor, 60/120 Hz appliance hum, and 1 Hz wall clock tick.

---

## 5. Removed / Excluded Assets (Copyright Hygiene Audit)

The following files were removed from `world/assets/freesound/` and `freesound_manifest.json` and are excluded from all generated audio:

- `music_576109` (`Back Home NoFX.wav`, `https://freesound.org/people/BaDoink/sounds/576109/`) — titled after a band ("NoFX"); potential copyrighted song cover/sample risk.
- `music_449812` (`Acoustic Guitar and Keys - Plains Soundtrack`, `https://freesound.org/people/TheWandermiles/sounds/449812/`) — description states `"I played some keys over an acoustic guitar loop by abett (from freesound!)"`; relies on a third-party loop whose licence was not verified.
- `cafe_616358` (`Ambience in the city at Dubai cafe.WAV`, `https://freesound.org/people/rozhkovkirill/sounds/616358/`) — real café recording with unverified ambient background music risk.
- `cafe_382314` (`Ambience-cafe001.wav`, `https://freesound.org/people/samyi/sounds/382314/`) — description explicitly notes `"Cafe ambience, crowded, music in the background. Location: Starbucks, Beijing, China"`.
