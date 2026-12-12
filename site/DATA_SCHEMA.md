# Earshot audio archive schema (`site/data.json`)

The [audio archive](lab.html) reads the 10 earlier scenes, 3 fault demonstrations, source links and original measurements from `site/data.json`. For current experiments open the [results](results.html).

---

## Top-Level Structure

```json
{
  "meta": { ... },
  "haspiSummary": { ... },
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
| `repoBaseUrl` | `string \| null` | Optional GitHub blob URL prefix. When `null`, source links resolve as relative `../<source>`. |
| `generatedAt` | `string` | ISO date string (`YYYY-MM-DD`). |

### 2. Provenance Enum (`"qnx" | "mac-reference"`)

Every scene, track, law clip, and metric carries a `"provenance"` field:

| Value | UI Badge | Meaning |
|---|---|---|
| `"qnx"` | `QNX 8.0` (teal) | Measured or rendered directly on the QNX 8.0 aarch64 guest (`earshot-*` processes). |
| `"mac-reference"` | `Mac ref` (blue) | Measured or rendered on the Apple M4 host (`models/`, `core/`, `hearing/`, `world/`), including offline HASPI v2 scoring and MSBG simulations over QNX captures. |

### 3. `haspiSummary`

Structured summary of HASPI v2 (0–1, CEC2 better-ear convention) scores from [the original measurements](../docs/evidence/summary.json) and [hearing report](../hearing/REPORT.md):
- `explanation`: one-sentence definition of HASPI v2.
- `evalSet`: 30-scene moderate-profile means, medians, 95% CIs, and paired differences (`earshot - fitted_raw`, `earshot - unaided`, `fitted_raw - unaided`, including `nWorse` and `worseScenes`).
- `demoSet`: 6-scene 30 s Earshot means, medians, 95% CIs, and BIG share per profile (`mild`, `moderate`, `sloping_hf`).

### 4. `scenes[]`

Each entry in `scenes` represents one selectable scene in the **Listen** section:

| Field | Type | Description |
|---|---|---|
| `id` | `string` | Unique identifier (`"cafe"`, `"talk_with_friend"`, `"street"`, `"kitchen"`, `"park"`, `"home_alone"`, `"01_office"`, etc.). |
| `group` | `"qnx-target" \| "mac-reference"` | Controls which picker row the scene appears in (`qnx-target` = the 6 QNX scenes; `mac-reference` = Mac Aurchestra/MSBG reference clips). |
| `title` | `string` | Display label on the scene chip. |
| `subtitle` | `string` | Short description of the scene's audio sources and excerpt window. |
| `provenance` | `"qnx" \| "mac-reference"` | Overall scene provenance. |
| `durationS` | `number` | Clip duration in seconds. |
| `defaultMix` | `{ "voiceDb": number, "restDb": number }` | Initial slider values in dB (`-60` = mute, range `-60`..`+12`). |
| `metrics` | `object` | Optional metrics (`speechSiSnriDb`, `speechSnriDb`, `haspiProcessed`, `haspiUnprocessed`, `haspiCeiling`, `ladderBigShare`, `profile`, `source`). |
| `tracks` | `object` | Map of `"original"`, `"earshot"`, `"speech"` (optional), `"empathy"` (optional), `"empathyNatural"` (optional), `"empathyUnaided"` (optional), `"empathyUnaidedNatural"` (optional). |

Each track object inside `tracks` contains `{ "url", "provenance", "label", "source" }` (with `source` recording the source path and optional key in the original working directory. Generated paths under `out` are historical identifiers. Use `url` for the released audio).

### 5. `laws[]`

Each of the 3 entries in `laws` contains:
`id`, `lawNumber`, `kicker`, `title`, `action`, `description`, `audioUrl`, `audioProvenance`, `audioLabel`, `audioSource`, and `metrics[]` (`{ "label", "value", "unit", "provenance", "source" }`).

### 6. `numbers[]`

Array of rows rendered in the **Numbers** table:
`{ "category", "metric", "value", "context", "provenance", "source" }`. Timing and fault rows measure Earshot's own application code only, never QNX OS benchmarks or cross-OS comparisons.
