# Earshot Phone App Protocol (`PROTOCOL.md`)

This document defines the HTTP and WebSocket contract between the Earshot phone web app (`phone/index.html`) and the server (`earshot-ctl` inside QNX 8.0, or `phone/mock_server.py` during host development).

---

## 1. Transport

- **HTTP**: Serves `phone/index.html` at `GET /` (and optionally `GET /index.html`) with `Content-Type: text/html; charset=utf-8`.
  - All CSS, JS, SVG icons, and audiogram/NAL-R reference tables are inlined inside `index.html`. Zero external network requests are made by the client.
- **WebSocket**: `ws://<page-host>/ws` (RFC 6455, text frames only, UTF-8 JSON payloads, one JSON object per frame).
- **Default port** (mock server / QEMU port forward): `7001`.

---

## 2. Server → Client Messages

### 2.1 `stats` (~10 Hz)

Sent periodically at ~10 Hz (and immediately on initial WebSocket connection or state-changing command) to drive the Mix meters, Laws cards, Timing sparkline, and current control states.

```json
{
  "t": "stats",
  "src": "BIG",
  "in_dbfs": -30.1,
  "out_dbfs": -24.0,
  "gr_db": 0.0,
  "peak_dbfs": -8.2,
  "ceiling_dbfs": -6.0,
  "silent_blocks": 0,
  "alarms": 3,
  "last_alarm": {
    "type": "siren",
    "t": 1734000123.45
  },
  "safety": false,
  "slack_ms": [3.42, 3.38, 3.51],
  "miss_ai": 0,
  "miss_host": 0,
  "clamped": 12,
  "preset": "cafe",
  "g_voice_db": 6,
  "g_rest_db": -20,
  "profile": "moderate",
  "empathy": "loss_earshot"
}
```

#### Field Reference

| Field | Type | Description |
|---|---|---|
| `t` | `"stats"` | Message type discriminator. |
| `src` | `"BIG" \| "SMALL" \| "RAW"` | Active fallback ladder source (`BIG` = 1.9M Aurchestra, `SMALL` = 0.5M Aurchestra, `RAW` = passthrough). |
| `in_dbfs` | number | Input RMS/level in dBFS (typically `-90.0` to `0.0`). |
| `out_dbfs` | number | Output RMS/level in dBFS (typically `-90.0` to `0.0`). |
| `gr_db` | number | Law 3 limiter gain reduction in dB (`>= 0.0`, e.g. `0.0` when inactive, `6.4` when attenuating by 6.4 dB). |
| `peak_dbfs` | number | Recent peak output level in dBFS. |
| `ceiling_dbfs` | number | Law 3 hard output ceiling in dBFS (e.g. `-6.0`). |
| `silent_blocks` | integer | Law 1 counter: cumulative silent output blocks (target: `0`). |
| `alarms` | integer | Law 2 counter: cumulative alarms detected and passed through. |
| `last_alarm` | object \| `null` | Most recent alarm: `{"type": "siren" \| "smoke" \| "co" \| "horn", "t": <unix_seconds>}` or `null` if none yet. |
| `safety` | boolean | `true` while Law 2 safety override is active (holds ~2 s after last detection). Triggers amber flash on Laws cards and safety banner. |
| `slack_ms` | number[] | Last 20 per-block timing slack values in ms (`6.0 - finish_ms`). Negative values indicate a deadline overrun. |
| `miss_ai` | integer | Cumulative deadline misses attributable to guest AI overrun. |
| `miss_host` | integer | Cumulative deadline misses attributable to host audio bridge stalls/jitter. |
| `clamped` | integer | Law 3 counter: cumulative loudness attacks / peaks clamped at ceiling. |
| `preset` | string | Active preset id: `"cafe" \| "street" \| "focus" \| "home" \| "raw"` (or `"custom"` after manual slider edits). |
| `g_voice_db` | number | Current Voices gain in dB (`-60` to `+12`; values `<= -60` represent `-∞` / muted). |
| `g_rest_db` | number | Current Everything-else gain in dB (`-60` to `+12`; values `<= -60` represent `-∞` / muted). |
| `profile` | string *(optional)* | Active fitting profile: `"normal" \| "mild" \| "moderate" \| "sloping"`. |
| `empathy` | string *(optional)* | Active empathy mode: `"normal" \| "loss" \| "loss_earshot"`. |

> **Note on `-∞` gain in JSON**: JSON does not have a `-Infinity` literal. A value of `-60` (or `<= -60`) encodes `-∞` (mute) in `g_voice_db` and `g_rest_db`.

### 2.2 `event` (asynchronous)

Emitted whenever a chaos injection, safety override transition, or AI restart occurs.

```json
{
  "t": "event",
  "kind": "chaos",
  "msg": "Kill AI (SIGKILL) injected -> BIG -> RAW (0 silent blocks)",
  "ts": 1734000125.12
}
```

| Field | Type | Description |
|---|---|---|
| `t` | `"event"` | Message type discriminator. |
| `kind` | `"chaos" \| "safety" \| "restart"` | Event category badge. |
| `msg` | string | Human-readable event description and outcome. |
| `ts` | number | Unix timestamp in seconds (clients also accept milliseconds if `>= 1e12`). |

---

## 3. Client → Server Messages

### 3.1 `set` — Adjust mixer gains

Sent when the user moves the **Voices** or **Everything else** slider. May contain one or both keys.

```json
{"t": "set", "g_voice_db": 6}
```
```json
{"t": "set", "g_rest_db": -20}
```

- Valid range: `-60` to `+12` dB (`-60` denotes `-∞` / muted).

### 3.2 `preset` — Select mix preset

```json
{"t": "preset", "name": "cafe"}
```

| `name` | Label | Default `g_voice_db` | Default `g_rest_db` |
|---|---|---|---|
| `"cafe"` | Café | `+6` | `-20` |
| `"street"` | Street | `+3` | `-24` |
| `"focus"` | Focus | `+8` | `-60` (`-∞`) |
| `"home"` | Home | `+4` | `-6` |
| `"raw"` | Raw | `0` | `0` |

### 3.3 `chaos` — Trigger fault injection

```json
{"t": "chaos", "action": "kill_ai"}
```

| `action` | Label | Expected System Behavior |
|---|---|---|
| `"kill_ai"` | Kill AI | Kills `earshot-ai-big` (`SIGKILL`); ladder switches to `SMALL` or `RAW` with `0` silent blocks; the waitpid supervisor restarts AI and emits `restart` event when recovered. |
| `"hang_ai"` | Hang AI (2 s) | Pauses AI (`SIGSTOP` for 2 s); ladder falls back to `SMALL`/`RAW` with `0` silent blocks; resumes cleanly after 2 s. |
| `"cpu_storm"` | CPU storm (5 s) | Launches high-load CPU contention for 5 s; `slack_ms` drops, ladder steps down `BIG -> SMALL -> BIG`, `0` silent blocks. |
| `"loud_attack"` | Loudness attack | Injects `+40 dB` full-scale AI spike; Law 3 limiter clamps output at `ceiling_dbfs`, increments `clamped`, increases `gr_db`. |
| `"inject_siren"` | Inject siren | Injects a siren into the safety lane; Law 2 triggers `safety: true` for ~2 s, increments `alarms`, updates `last_alarm`, emits `safety` event. |

### 3.4 `fit` — Select audiogram / NAL-R fitting profile

```json
{"t": "fit", "profile": "moderate"}
```

- Valid `profile` values: `"normal"`, `"mild"`, `"moderate"`, `"sloping"` (corresponding to `normal_hearing`, `mild`, `moderate`, `sloping_hf` in `hearing/profiles.json` and `hearing/nalr_gains.json`).

### 3.5 `empathy` — Switch listening comparison mode

```json
{"t": "empathy", "mode": "loss_earshot"}
```

| `mode` | UI Label | Description |
|---|---|---|
| `"normal"` | Normal hearing | Unimpaired reference audio. |
| `"loss"` | With hearing loss | Clarity MSBG hearing-loss simulation without Earshot processing. |
| `"loss_earshot"` | With loss + Earshot | Earshot separation + NAL-R fitting + safety, followed by MSBG loss simulation. |
