"""3D binaural spatialization using CIPIC HRTFs and linear stereo room reverb."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import numpy as np
import scipy.io
from scipy import signal


CIPIC_AZIMUTHS = np.array(
    [-80, -65, -55, -45, -40, -35, -30, -25, -20, -15, -10, -5, 0,
      5, 10, 15, 20, 25, 30, 35, 40, 45, 55, 65, 80],
    dtype=np.float64,
)
CIPIC_ELEVATIONS = -45.0 + 5.625 * np.arange(50, dtype=np.float64)


@dataclass
class CipicHRTF:
    """Loaded and resampled CIPIC HRTF set for one subject."""

    subject_id: str
    mat_path: Path
    sr: int
    hrir_l: np.ndarray  # (25, 50, T)
    hrir_r: np.ndarray  # (25, 50, T)

    @classmethod
    def load(cls, mat_path: Path, target_sr: int = 16000) -> "CipicHRTF":
        data = scipy.io.loadmat(str(mat_path))
        raw_l = data["hrir_l"].astype(np.float64)
        raw_r = data["hrir_r"].astype(np.float64)
        if target_sr != 44100:
            # 16000 / 44100 == 160 / 441
            from math import gcd
            g = gcd(target_sr, 44100)
            up, down = target_sr // g, 44100 // g
            hl = signal.resample_poly(raw_l, up, down, axis=-1)
            hr = signal.resample_poly(raw_r, up, down, axis=-1)
        else:
            hl, hr = raw_l, raw_r

        # Normalize using frontal (az=0, el=0) energy so 0 deg / 1 m preserves RMS
        az0 = int(np.argmin(np.abs(CIPIC_AZIMUTHS - 0.0)))
        el0 = int(np.argmin(np.abs(CIPIC_ELEVATIONS - 0.0)))
        ref_rms = np.sqrt(0.5 * (np.sum(hl[az0, el0] ** 2) + np.sum(hr[az0, el0] ** 2)) + 1e-12)
        hl = hl / ref_rms
        hr = hr / ref_rms

        stem = mat_path.stem
        subj = stem.replace("hrir_", "subject_")
        return cls(subject_id=subj, mat_path=mat_path, sr=target_sr, hrir_l=hl, hrir_r=hr)

    @staticmethod
    def spherical_to_cipic(azimuth_deg: float, elevation_deg: float) -> tuple[float, float]:
        """Convert listener-centered (az: 0=front, +90=right; el: 0=horiz, +90=up) to CIPIC interaural-polar."""
        az_rad = np.deg2rad(azimuth_deg)
        el_rad = np.deg2rad(elevation_deg)
        fx = np.cos(el_rad) * np.cos(az_rad)
        ry = np.cos(el_rad) * np.sin(az_rad)
        uz = np.sin(el_rad)

        az_cipic = float(np.rad2deg(np.arcsin(np.clip(ry, -1.0, 1.0))))
        el_cipic = float(np.rad2deg(np.arctan2(uz, fx)))
        if el_cipic < -45.0:
            el_cipic += 360.0
        # Clamp into CIPIC grid domain
        az_cipic = float(np.clip(az_cipic, CIPIC_AZIMUTHS[0], CIPIC_AZIMUTHS[-1]))
        el_cipic = float(np.clip(el_cipic, CIPIC_ELEVATIONS[0], CIPIC_ELEVATIONS[-1]))
        return az_cipic, el_cipic

    def get_hrir(self, azimuth_deg: float, elevation_deg: float) -> tuple[np.ndarray, np.ndarray]:
        """Bilinearly interpolate CIPIC (hrir_l, hrir_r) for arbitrary (azimuth, elevation)."""
        az_c, el_c = self.spherical_to_cipic(azimuth_deg, elevation_deg)

        ai = int(np.searchsorted(CIPIC_AZIMUTHS, az_c, side="right")) - 1
        ai = int(np.clip(ai, 0, len(CIPIC_AZIMUTHS) - 2))
        az0, az1 = CIPIC_AZIMUTHS[ai], CIPIC_AZIMUTHS[ai + 1]
        wa = (az_c - az0) / max(az1 - az0, 1e-9)

        ei = int(np.searchsorted(CIPIC_ELEVATIONS, el_c, side="right")) - 1
        ei = int(np.clip(ei, 0, len(CIPIC_ELEVATIONS) - 2))
        el0, el1 = CIPIC_ELEVATIONS[ei], CIPIC_ELEVATIONS[ei + 1]
        we = (el_c - el0) / max(el1 - el0, 1e-9)

        hl = (
            (1 - wa) * (1 - we) * self.hrir_l[ai, ei]
            + wa * (1 - we) * self.hrir_l[ai + 1, ei]
            + (1 - wa) * we * self.hrir_l[ai, ei + 1]
            + wa * we * self.hrir_l[ai + 1, ei + 1]
        )
        hr = (
            (1 - wa) * (1 - we) * self.hrir_r[ai, ei]
            + wa * (1 - we) * self.hrir_r[ai + 1, ei]
            + (1 - wa) * we * self.hrir_r[ai, ei + 1]
            + wa * we * self.hrir_r[ai + 1, ei + 1]
        )
        return hl, hr


def spatialize_static(
    mono: np.ndarray,
    hrtf: CipicHRTF,
    azimuth_deg: float,
    elevation_deg: float = 0.0,
    distance_m: float = 1.0,
    ref_distance_m: float = 1.0,
) -> np.ndarray:
    """Place a static mono source in 3D binaural space. Returns (N, 2) float32."""
    n = len(mono)
    hl, hr = hrtf.get_hrir(azimuth_deg, elevation_deg)

    # Distance gain + subtle air absorption beyond 3 m
    gain = float(np.clip(ref_distance_m / max(distance_m, 0.4), 0.08, 2.2))
    sig = mono.astype(np.float64) * gain
    if distance_m > 3.0:
        cutoff = float(np.clip(7500.0 - 250.0 * (distance_m - 3.0), 2200.0, 7500.0))
        b, a = signal.butter(1, cutoff / (0.5 * hrtf.sr), btype="low")
        far_blend = float(np.clip((distance_m - 3.0) / 12.0, 0.0, 0.55))
        sig = (1.0 - far_blend) * sig + far_blend * signal.lfilter(b, a, sig)

    left = signal.fftconvolve(sig, hl, mode="full")[:n]
    right = signal.fftconvolve(sig, hr, mode="full")[:n]
    return np.stack([left, right], axis=-1).astype(np.float32)


def spatialize_diffuse(
    mono: np.ndarray,
    hrtf: CipicHRTF,
    distance_m: float = 3.0,
    azimuths_deg: tuple[float, ...] = (-45.0, 45.0, -135.0, 135.0),
) -> np.ndarray:
    """Spatialize background ambience as decorrelated multi-azimuth HRTF surround."""
    n = len(mono)
    acc = np.zeros((n, 2), dtype=np.float64)
    k = len(azimuths_deg)
    for idx, az in enumerate(azimuths_deg):
        # Circularly shift each virtual surround feed by a prime-like offset to decorrelate
        shift = int((idx * 0.23 * n)) % max(n, 1)
        rolled = np.roll(mono, shift)
        acc += spatialize_static(rolled, hrtf, azimuth_deg=az, elevation_deg=0.0, distance_m=distance_m) / np.sqrt(k)
    return acc.astype(np.float32)


def spatialize_moving(
    mono_doppler: np.ndarray,
    hrtf: CipicHRTF,
    azimuths_deg: np.ndarray,
    elevations_deg: np.ndarray,
    hop_ms: float = 20.0,
) -> np.ndarray:
    """Time-varying CIPIC HRTF binaural panning using Hann overlap-add."""
    n = len(mono_doppler)
    hop = int(round(hrtf.sr * hop_ms / 1000.0))
    win_len = 2 * hop
    win = np.hanning(win_len).astype(np.float64)
    ir_len = hrtf.hrir_l.shape[-1]

    out_l = np.zeros(n + win_len + ir_len, dtype=np.float64)
    out_r = np.zeros(n + win_len + ir_len, dtype=np.float64)
    padded = np.pad(mono_doppler.astype(np.float64), (0, win_len))

    for start in range(0, n, hop):
        mid = min(start + hop, n - 1)
        az = float(azimuths_deg[mid])
        el = float(elevations_deg[mid])
        hl, hr = hrtf.get_hrir(az, el)
        frame = padded[start : start + win_len] * win
        conv_l = signal.fftconvolve(frame, hl, mode="full")
        conv_r = signal.fftconvolve(frame, hr, mode="full")
        end = start + len(conv_l)
        out_l[start:end] += conv_l
        out_r[start:end] += conv_r

    return np.stack([out_l[:n], out_r[:n]], axis=-1).astype(np.float32)


def make_room_rir(
    rt60_s: float,
    rng: np.random.Generator,
    sr: int = 16000,
    wet_db: float = -12.0,
) -> np.ndarray:
    """Create a linear stereo room impulse response (N_rir, 2) with direct delta at sample 0."""
    if rt60_s <= 0.01:
        rir = np.zeros((1, 2), dtype=np.float64)
        rir[0, :] = 1.0
        return rir

    n_rir = max(int(round(rt60_s * sr * 1.1)), 128)
    rir = np.zeros((n_rir, 2), dtype=np.float64)
    t = np.arange(n_rir, dtype=np.float64) / sr

    # Exponential tail with -60 dB at rt60_s
    decay = np.exp(-6.907755 * t / rt60_s)
    tail = rng.standard_normal((n_rir, 2)) * decay[:, None]
    # Zero initial 8 ms so early reflections sit cleanly after direct path
    early_start = int(round(0.008 * sr))
    tail[:early_start, :] = 0.0

    # Gentle air/wall high-frequency damping
    b, a = signal.butter(1, 3800.0 / (0.5 * sr), btype="low")
    tail[:, 0] = signal.lfilter(b, a, tail[:, 0])
    tail[:, 1] = signal.lfilter(b, a, tail[:, 1])

    # Add 6 discrete early reflections between 8 ms and 35 ms
    for _ in range(6):
        idx = int(rng.integers(early_start, min(int(0.038 * sr), n_rir)))
        ch = int(rng.integers(0, 2))
        amp = float(rng.uniform(0.15, 0.35)) * float(rng.choice([-1.0, 1.0]))
        tail[idx, ch] += amp
        tail[min(idx + int(rng.integers(2, 12)), n_rir - 1), 1 - ch] += amp * 0.5

    # Normalize wet energy relative to unit direct impulse
    wet_rms = np.sqrt(0.5 * np.sum(tail ** 2) + 1e-12)
    wet_gain = 10.0 ** (wet_db / 20.0)
    rir = tail / wet_rms * wet_gain
    rir[0, 0] = 1.0
    rir[0, 1] = 1.0
    return rir


def apply_room_reverb(binaural: np.ndarray, rir: np.ndarray) -> np.ndarray:
    """Apply linear stereo room impulse response identically across stems and mix."""
    n = len(binaural)
    left = signal.fftconvolve(binaural[:, 0].astype(np.float64), rir[:, 0], mode="full")[:n]
    right = signal.fftconvolve(binaural[:, 1].astype(np.float64), rir[:, 1], mode="full")[:n]
    return np.stack([left, right], axis=-1).astype(np.float32)
