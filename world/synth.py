"""Deterministic audio synthesis for alarms, sirens (with Doppler), and ambience."""

from __future__ import annotations

import numpy as np
from scipy import signal


DEFAULT_SR = 16000


def _fade_edges(x: np.ndarray, sr: int, fade_ms: float = 5.0) -> np.ndarray:
    n_fade = min(int(round(sr * fade_ms / 1000.0)), len(x) // 2)
    if n_fade <= 0:
        return x
    out = x.copy()
    ramp = np.linspace(0.0, 1.0, n_fade, dtype=np.float64)
    out[:n_fade] *= ramp
    out[-n_fade:] *= ramp[::-1]
    return out


def synthesize_siren(
    style: str,
    duration_s: float,
    rng: np.random.Generator,
    sr: int = DEFAULT_SR,
) -> np.ndarray:
    """Synthesize a continuous mono siren waveform ('wail', 'yelp', or 'hilo')."""
    n = int(round(duration_s * sr))
    t = np.arange(n, dtype=np.float64) / sr
    phase_offset = float(rng.uniform(0.0, 2.0 * np.pi))

    if style == "wail":
        # ~0.22 Hz sweep between 620 Hz and 1480 Hz
        lfo_hz = float(rng.uniform(0.20, 0.28))
        f_low, f_high = 620.0, 1480.0
        mod = 0.5 * (1.0 - np.cos(2.0 * np.pi * lfo_hz * t + phase_offset))
        inst_freq = f_low + (f_high - f_low) * mod
    elif style == "yelp":
        # Fast ~2.8 Hz sweep between 640 Hz and 1520 Hz
        lfo_hz = float(rng.uniform(2.5, 3.3))
        f_low, f_high = 640.0, 1520.0
        mod = 0.5 * (1.0 - np.cos(2.0 * np.pi * lfo_hz * t + phase_offset))
        inst_freq = f_low + (f_high - f_low) * mod
    elif style == "hilo":
        # European alternating two-tone (~660 Hz / ~880 Hz at ~1.4 Hz)
        step_hz = float(rng.uniform(1.25, 1.6))
        gate = np.sin(2.0 * np.pi * step_hz * t + phase_offset) >= 0.0
        inst_freq = np.where(gate, 880.0, 660.0)
        # Smooth 4 ms transitions between tones
        win = max(3, int(round(0.004 * sr)))
        inst_freq = np.convolve(inst_freq, np.ones(win) / win, mode="same")
    else:
        raise ValueError(f"Unknown siren style: {style}")

    phase = 2.0 * np.pi * np.cumsum(inst_freq) / sr
    # Brassy horn-driver harmonics + mild waveshaping
    sig = (
        0.65 * np.sin(phase)
        + 0.25 * np.sin(2.0 * phase)
        + 0.12 * np.sin(3.0 * phase)
        + 0.06 * np.sin(4.0 * phase)
    )
    sig = np.tanh(1.3 * sig)
    sig = _fade_edges(sig, sr, fade_ms=10.0)
    rms = np.sqrt(np.mean(sig ** 2) + 1e-12)
    return (sig / rms * 0.25).astype(np.float32)


def apply_doppler(
    mono_sig: np.ndarray,
    distances_m: np.ndarray,
    sr: int = DEFAULT_SR,
    ref_distance_m: float = 4.0,
    speed_of_sound: float = 343.0,
) -> np.ndarray:
    """Apply physical time-varying Doppler delay, inverse-distance gain, and air absorption."""
    n = len(mono_sig)
    t = np.arange(n, dtype=np.float64) / sr
    tau = distances_m / speed_of_sound
    # Anchor delay so closest approach stays causal within buffer
    tau_rel = tau - np.min(tau)
    src_idx = np.clip((t - tau_rel) * sr, 0.0, n - 1.0001)
    i0 = np.floor(src_idx).astype(np.int64)
    frac = src_idx - i0
    delayed = (1.0 - frac) * mono_sig[i0] + frac * mono_sig[np.minimum(i0 + 1, n - 1)]

    # Inverse distance attenuation (clamped so very close pass doesn't explode)
    att = ref_distance_m / np.maximum(distances_m, 1.5)
    att = np.clip(att, 0.05, 2.0)

    # Gentle distance air absorption (1-pole lowpass blend for far segments)
    b, a = signal.butter(1, 2200.0 / (0.5 * sr), btype="low")
    lpf = signal.lfilter(b, a, delayed)
    far_mix = np.clip((distances_m - 6.0) / 30.0, 0.0, 0.65)
    out = ((1.0 - far_mix) * delayed + far_mix * lpf) * att
    return _fade_edges(out, sr, fade_ms=15.0).astype(np.float32)


def synthesize_smoke_alarm_t3(
    duration_s: float,
    rng: np.random.Generator,
    f0: float = 3100.0,
    onset_s: float = 0.0,
    sr: int = DEFAULT_SR,
) -> np.ndarray:
    """Synthesize a UL 217 Temporal-Three (T3) smoke alarm (0.5s on/off x3 + 1.5s off)."""
    n = int(round(duration_s * sr))
    t = np.arange(n, dtype=np.float64) / sr
    out = np.zeros(n, dtype=np.float64)

    # Slight device-to-device pitch tolerance (2950 - 3250 Hz)
    freq = float(f0 + rng.uniform(-100.0, 100.0))
    carrier = 0.85 * np.sin(2.0 * np.pi * freq * t) + 0.18 * np.sin(2.0 * np.pi * min(2.0 * freq, 0.45 * sr) * t)

    # T3 cycle = 4.0 s: beeps at [0.0, 0.5], [1.0, 1.5], [2.0, 2.5], then 1.5s pause
    cycle_s = 4.0
    t_rel = t - onset_s
    active = t_rel >= 0.0
    in_cycle = np.mod(np.maximum(t_rel, 0.0), cycle_s)
    beep = (
        ((in_cycle >= 0.0) & (in_cycle < 0.5))
        | ((in_cycle >= 1.0) & (in_cycle < 1.5))
        | ((in_cycle >= 2.0) & (in_cycle < 2.5))
    ) & active

    # Smooth 4 ms envelope edges per beep
    win = max(3, int(round(0.004 * sr)))
    env = np.convolve(beep.astype(np.float64), np.ones(win) / win, mode="same")
    out = carrier * env
    return (out * 0.25).astype(np.float32)


def synthesize_co_alarm_t4(
    duration_s: float,
    rng: np.random.Generator,
    f0: float = 3100.0,
    onset_s: float = 0.0,
    sr: int = DEFAULT_SR,
) -> np.ndarray:
    """Synthesize a UL 2034 Temporal-Four (T4) CO alarm (4x 0.1s on/0.1s off + 5.0s off)."""
    n = int(round(duration_s * sr))
    t = np.arange(n, dtype=np.float64) / sr
    freq = float(f0 + rng.uniform(-80.0, 80.0))
    carrier = 0.85 * np.sin(2.0 * np.pi * freq * t) + 0.20 * np.sin(2.0 * np.pi * min(2.0 * freq, 0.45 * sr) * t)

    # T4 cycle = 5.8 s: 4 pulses of 0.1s on, 0.1s off -> [0.0..0.1], [0.2..0.3], [0.4..0.5], [0.6..0.7]
    cycle_s = 5.8
    t_rel = t - onset_s
    active = t_rel >= 0.0
    in_cycle = np.mod(np.maximum(t_rel, 0.0), cycle_s)
    beep = np.zeros(n, dtype=bool)
    for k in range(4):
        s0 = 0.2 * k
        beep |= (in_cycle >= s0) & (in_cycle < s0 + 0.1)
    beep &= active

    win = max(3, int(round(0.003 * sr)))
    env = np.convolve(beep.astype(np.float64), np.ones(win) / win, mode="same")
    out = carrier * env
    return (out * 0.25).astype(np.float32)


def synthesize_home_hum(
    duration_s: float,
    rng: np.random.Generator,
    sr: int = DEFAULT_SR,
) -> np.ndarray:
    """Synthesize a quiet indoor refrigerator/HVAC room tone + subtle clock tick."""
    n = int(round(duration_s * sr))
    t = np.arange(n, dtype=np.float64) / sr

    # Subtle pink-ish noise floor
    white = rng.standard_normal(n)
    b, a = signal.butter(2, 650.0 / (0.5 * sr), btype="low")
    hvac = signal.lfilter(b, a, white)
    hvac = hvac / (np.std(hvac) + 1e-9) * 0.012

    # 60 Hz / 120 Hz appliance hum
    hum = 0.006 * np.sin(2.0 * np.pi * 60.0 * t) + 0.004 * np.sin(2.0 * np.pi * 120.0 * t)

    # Gentle wall clock tick every 1.0 s
    ticks = np.zeros(n, dtype=np.float64)
    tick_len = int(round(0.018 * sr))
    tt = np.arange(tick_len, dtype=np.float64) / sr
    tick_ir = np.exp(-tt / 0.003) * (0.6 * np.sin(2 * np.pi * 1900.0 * tt) + 0.4 * np.sin(2 * np.pi * 3400.0 * tt))
    for sec in range(int(duration_s)):
        idx = int(round((sec + 0.25) * sr))
        if idx + tick_len < n:
            ticks[idx : idx + tick_len] += 0.04 * tick_ir * (1.0 if sec % 2 == 0 else 0.8)

    out = hvac + hum + ticks
    return _fade_edges(out, sr, fade_ms=20.0).astype(np.float32)


def synthesize_music(
    duration_s: float,
    rng: np.random.Generator,
    style: str = "lofi",
    sr: int = DEFAULT_SR,
) -> np.ndarray:
    """Synthesize original deterministic background music (chords + bass + soft drums)."""
    n = int(round(duration_s * sr))
    out = np.zeros(n, dtype=np.float64)

    # Choose tempo and original chord progression (MIDI notes) from rng
    bpm = float(rng.choice([84.0, 92.0, 100.0])) if style == "lofi" else float(rng.choice([96.0, 108.0]))
    beat_s = 60.0 / bpm
    bar_s = 4.0 * beat_s

    progressions = [
        # ii7 - V7 - Imaj7 - vi7 in C major
        ([50, 57, 60, 64, 67], [43, 55, 59, 62, 65], [48, 55, 59, 64, 67], [45, 57, 60, 64, 67]),
        # Imaj7 - iii7 - IVmaj7 - V6 in F major
        ([41, 53, 57, 60, 64], [45, 57, 60, 64, 67], [46, 58, 62, 65, 69], [48, 55, 60, 64, 69]),
        # i7 - iv7 - bVIImaj7 - bIIImaj7 in D minor
        ([50, 57, 60, 65, 69], [43, 55, 58, 62, 65], [48, 55, 60, 62, 67], [46, 58, 62, 65, 69]),
    ]
    prog = progressions[int(rng.integers(0, len(progressions)))]

    def midi_to_hz(m: float) -> float:
        return 440.0 * (2.0 ** ((m - 69.0) / 12.0))

    # 1. Warm Rhodes/electric-piano pad + bass per bar
    t_all = np.arange(n, dtype=np.float64) / sr
    n_bars = int(np.ceil(duration_s / bar_s)) + 1
    for bar_idx in range(n_bars):
        t0 = bar_idx * bar_s
        i0 = int(round(t0 * sr))
        if i0 >= n:
            break
        i1 = min(n, int(round((t0 + bar_s) * sr)))
        seg_len = i1 - i0
        if seg_len <= 16:
            continue
        ts = np.arange(seg_len, dtype=np.float64) / sr
        chord = prog[bar_idx % len(prog)]

        # Chord pad envelope: gentle 35 ms attack, warm decay
        atk = np.minimum(ts / 0.035, 1.0)
        pad_env = atk * np.exp(-ts / (1.4 * bar_s))
        chord_sig = np.zeros(seg_len, dtype=np.float64)
        for idx, note in enumerate(chord[1:]):
            f = midi_to_hz(note)
            # Subtle chorus detune + warm 2nd harmonic
            chord_sig += (0.7 / (1.0 + 0.15 * idx)) * (
                np.sin(2.0 * np.pi * f * ts)
                + 0.22 * np.sin(2.0 * np.pi * 2.0 * f * ts) * np.exp(-ts / 0.35)
                + 0.15 * np.sin(2.0 * np.pi * (f * 1.003) * ts)
            )
        out[i0:i1] += 0.18 * chord_sig * pad_env

        # Bass notes on beats 1 and 3
        bass_f = midi_to_hz(chord[0])
        for beat_off in (0.0, 2.0 * beat_s):
            bi0 = int(round((t0 + beat_off) * sr))
            if bi0 >= n:
                break
            bi1 = min(n, int(round((t0 + beat_off + 1.5 * beat_s) * sr)))
            bt = np.arange(bi1 - bi0, dtype=np.float64) / sr
            b_env = np.minimum(bt / 0.015, 1.0) * np.exp(-bt / 0.45)
            bass_sig = 0.85 * np.sin(2.0 * np.pi * bass_f * bt) + 0.25 * np.sin(2.0 * np.pi * 2.0 * bass_f * bt)
            out[bi0:bi1] += 0.26 * bass_sig * b_env

    # 2. Soft brushed drums on 8th-note grid
    eighth_s = 0.5 * beat_s
    n_eighths = int(np.ceil(duration_s / eighth_s))
    # Pre-synthesize soft kick, brush snare, and hi-hat grains
    k_len = int(round(0.14 * sr))
    kt = np.arange(k_len, dtype=np.float64) / sr
    kick_freq = 48.0 + 70.0 * np.exp(-kt / 0.025)
    kick = np.sin(2.0 * np.pi * np.cumsum(kick_freq) / sr) * np.exp(-kt / 0.045) * 0.22

    s_len = int(round(0.12 * sr))
    st = np.arange(s_len, dtype=np.float64) / sr
    b_sn, a_sn = signal.butter(2, [700.0 / (0.5 * sr), 3600.0 / (0.5 * sr)], btype="band")
    snare = signal.lfilter(b_sn, a_sn, rng.standard_normal(s_len)) * np.exp(-st / 0.032) * 0.14

    h_len = int(round(0.05 * sr))
    ht = np.arange(h_len, dtype=np.float64) / sr
    b_hh, a_hh = signal.butter(2, 3200.0 / (0.5 * sr), btype="high")
    hihat = signal.lfilter(b_hh, a_hh, rng.standard_normal(h_len)) * np.exp(-ht / 0.014) * 0.06

    for step in range(n_eighths):
        idx = int(round(step * eighth_s * sr))
        if idx >= n:
            break
        in_bar = step % 8
        if in_bar in (0, 3):
            m = min(k_len, n - idx)
            out[idx : idx + m] += kick[:m]
        if in_bar in (2, 6):
            m = min(s_len, n - idx)
            out[idx : idx + m] += snare[:m]
        m = min(h_len, n - idx)
        out[idx : idx + m] += hihat[:m] * (1.0 if step % 2 == 0 else 0.55)

    # Warm low-pass rolloff so background music sits naturally behind speech
    b_lp, a_lp = signal.butter(2, 3600.0 / (0.5 * sr), btype="low")
    out = signal.lfilter(b_lp, a_lp, out)
    # Subtle amplitude swell so track sounds organic
    out *= 0.92 + 0.08 * np.sin(2.0 * np.pi * 0.08 * t_all)
    out = _fade_edges(out, sr, fade_ms=30.0)
    rms = np.sqrt(np.mean(out ** 2) + 1e-12)
    return (out / rms * 0.10).astype(np.float32)

