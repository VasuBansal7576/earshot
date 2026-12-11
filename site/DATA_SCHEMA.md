# Earshot Static Site Data Schema (`site/data.json`)

`site/index.html` renders all scenes, audio tracks, Three Laws clips, and the Numbers table dynamically from `site/data.json` with zero build step. Another agent can drop in real QNX outputs without editing `site/index.html` by updating `site/data.json` and adding the converted MP3/OGG files under `site/audio/`.

---

## Top-Level Structure

```json
{
  "meta": { ... },
  "scenes": [ ... ],
  "laws": [ ... ],
  "numbers": [ ... ]
}
```

### 1. `meta`

| Field | Type | Description |
|---|---|---|
| `title` | `string` | Brand/page title (`"Earshot"`). |
| `headline` | `string` | Hero H1 text. |
| `subtitle` | `string` | One-sentence honest scope statement. |
| `repoBaseUrl` | `string \| null` | Optional GitHub blob URL prefix (e.g. `"https://github.com/OWNER/Earshot/blob/main/"`). When `null`, source links resolve as relative `../<source>`. |
| `generatedAt` | `string` | ISO date string (`YYYY-MM-DD`). |

### 2. Provenance Enum (`"qnx" | "mac-reference" | "placeholder"`)

Every scene, track, law clip, and metric carries a `"provenance"` field:

| Value | UI Badge | Meaning |
|---|---|---|
| `"qnx"` | `QNX 8.0` (teal) | Measured or rendered on the QNX 8.0 aarch64 guest (`earshot-*` processes). |
| `"mac-reference"` | `Mac ref` (blue) | Measured or rendered on the M4 host reference pipeline (`models/`, `core/`, `hearing/`, `world/`). |
| `"placeholder"` | `pending QNX run` (amber) | Not yet produced by the integrated QNX pipeline. UI visibly marks it with the `"pending QNX run"` tag. |

### 3. `scenes[]`

Each entry in `scenes` represents one selectable scene in the **Listen** section:

| Field | Type | Description |
|---|---|---|
| `id` | `string` | Unique identifier (`"cafe"`, `"talk_with_friend"`, `"street"`, `"kitchen"`, `"park"`, `"home_alone"`, `"01_office"`, etc.). |
| `group` | `"qnx-target" \| "mac-reference"` | Controls which picker row the scene appears in (`qnx-target` = the 6 main target scenes; `mac-reference` = existing Mac Aurchestra/MSBG reference clips). |
| `title` | `string` | Display label on the scene chip. |
| `subtitle` | `string` | Short description of the scene's audio sources. |
| `provenance` | `"qnx" \| "mac-reference" \| "placeholder"` | Overall scene status. Set to `"qnx"` once QNX outputs are populated. |
| `durationS` | `number` | Clip duration in seconds. |
| `defaultMix` | `{ "voiceDb": number, "restDb": number }` | Initial slider values in dB (`-60` = mute, range `-60`..`+12`). |
| `metrics` | `object` | Optional metrics (`speechSiSnriDb`, `speechSnriDb`, `haspiUnprocessed`, `haspiProcessed`, `haspiCeiling`, `source`). Use `null` for unmeasured values. |
| `tracks` | `object` | Map of `"original"`, `"earshot"`, `"speech"`, `"empathy"`. |

Each track object inside `tracks`:

```json
{
  "url": "audio/scenes/cafe_earshot.mp3",
  "provenance": "qnx",
  "label": "Earshot QNX output",
  "source": "qnx/out/cafe_earshot.wav",
  "profile": "moderate"
}
```

How the Web Audio A/B/C player and two-stem mixer use `tracks`:

- **Mode A (Original)**: Plays `tracks.original.url`.
- **Mode B (Earshot)** & **Live Sliders**:
  - When `tracks.speech.url` is present (`!= null`), the player pre-decodes both `original` and `speech` buffers, computes the residual buffer client-side as `residual[i] = original[i] - speech[i]`, and mixes `gain(Voices) * speech + gain(Everything else) * residual` on the same shared timeline.
  - Note: Keep `original` and `speech` encoded with identical `ffmpeg` settings (e.g. `44100 Hz`, stereo, `128k` MP3) from sample-aligned 16 kHz WAVs so encoder padding matches and subtraction stays sample-aligned.
  - When `tracks.speech.url` is `null` but `tracks.earshot.url` is present, Mode B plays `tracks.earshot.url` directly and marks the live stem sliders as unavailable.
  - When both are `null` (`"placeholder"`), Mode B/C keep the timeline active on `original` and display the `"pending QNX run"` notice.
- **Mode C (Earshot + hearing loss)**: Plays `tracks.empathy.url` (pre-rendered Clarity MSBG clip).

### 4. `laws[]`

Each of the 3 entries in `laws`:

| Field | Type | Description |
|---|---|---|
| `id` | `string` | `"law1_kill_ai"`, `"law2_siren_override"`, `"law3_loudness_attack"`. |
| `lawNumber` | `1 \| 2 \| 3` | Law number. |
| `kicker` | `string` | Short kicker label. |
| `title` | `string` | Law title. |
| `action` | `string` | Fault/trigger label. |
| `description` | `string` | Short technical explanation. |
| `audioUrl` | `string \| null` | Relative path to converted clip (e.g. `"audio/laws/law1_kill_ai.mp3"`), or `null` if pending. |
| `audioProvenance` | `"qnx" \| "mac-reference" \| "placeholder"` | Controls the `"pending QNX run"` vs `"QNX 8.0"` tag on the clip player. |
| `audioLabel` | `string` | Caption for the clip player. |
| `metrics` | `array` | Array of `{ "label", "value", "unit", "provenance", "source" }`. |

### 5. `numbers[]`

Array of rows rendered in the **Numbers** table:

| Field | Type | Description |
|---|---|---|
| `category` | `string` | Grouping badge. |
| `metric` | `string` | What was measured (remember `README.md` rule: frame timing/faults as Earshot's own code only, never as a QNX benchmark or OS comparison). |
| `value` | `string` | Formatted measurement value (or `"Pending QNX run"`). |
| `context` | `string` | Short scope/caveat note. |
| `provenance` | `"qnx" \| "mac-reference" \| "placeholder"` | Controls row badge. |
| `source` | `string` | Repo-relative path to the file that produced the number (e.g. `"models/REPORT.md"`). |

---

## How to Drop In Real QNX Outputs Later

1. Convert QNX output WAVs (and Clarity MSBG empathy WAVs) to 44.1 kHz stereo MP3 (`112k`–`128k`) into `site/audio/scenes/` and `site/audio/laws/`, keeping total `site/` size `< 25 MB`:
   ```sh
   ffmpeg -y -i <src.wav> -ar 44100 -ac 2 -b:a 128k site/audio/<dest>.mp3
   ```
   Make sure `original` and `speech` WAVs for a scene have identical sample counts before encoding.
2. In `site/data.json`:
   - For each scene in `scenes` (`cafe`, `talk_with_friend`, `street`, `kitchen`, `park`, `home_alone`), set `tracks.earshot.url`, `tracks.speech.url`, and `tracks.empathy.url`, change their `provenance` and the scene's `provenance` to `"qnx"`, and fill in `metrics`.
   - For each law in `laws`, set `audioUrl`, change `audioProvenance` to `"qnx"`, and replace the `"Pending"` placeholder metric entries with measured values + `source` paths.
   - In `numbers`, replace `"placeholder"` rows (or add new `"qnx"` rows) with exact values and repo `source` links.
3. Re-serve `site/` and verify `< 25 MB` total size and zero console errors.
