"""Deterministic 3D binaural scene generator for Earshot (16 kHz stereo + stems + ground truth)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any
import numpy as np
import soundfile as sf

from spatial import (
    CipicHRTF,
    apply_room_reverb,
    make_room_rir,
    spatialize_diffuse,
    spatialize_moving,
    spatialize_static,
)
from sources import SR, SourceLibrary
from synth import (
    apply_doppler,
    synthesize_co_alarm_t4,
    synthesize_home_hum,
    synthesize_music,
    synthesize_siren,
    synthesize_smoke_alarm_t3,
)


WORLD_DIR = Path(__file__).resolve().parent
CIPIC_LICENSE = "University of California CIPIC Notice (free for any educational, research, or commercial use with copyright notice)"
CIPIC_SOURCE_URL = "https://github.com/amini-allight/cipic-hrtf-database"
CIPIC_LICENSE_URL = "https://raw.githubusercontent.com/amini-allight/cipic-hrtf-database/master/read_me.txt"
SYNTH_LICENSE = "Earshot Original Synthesis (MIT / CC0-compatible)"

RECIPES = ("cafe", "street", "kitchen", "park", "home_alone", "talk_with_friend")
DEMO_RECIPES = ("cafe", "street", "kitchen", "park", "home_alone", "talk_with_friend")


def dbfs_to_rms(dbfs: float) -> float:
    return float(10.0 ** (dbfs / 20.0))


def configure_levels(target_speech_dbfs: float = -21.0) -> dict[str, float]:
    """Single source-of-truth level configuration scaled from target speech dBFS."""
    speech_rms = dbfs_to_rms(target_speech_dbfs)
    return {
        "target_speech_dbfs": float(target_speech_dbfs),
        "target_speech": speech_rms,
        "interference_speech": speech_rms * dbfs_to_rms(-1.5),
        "babble_per_voice": speech_rms * dbfs_to_rms(-13.5),
        "background": speech_rms * dbfs_to_rms(-5.5),
        "background_event": speech_rms * dbfs_to_rms(-9.0),
        "music": speech_rms * dbfs_to_rms(-10.5),
        "vehicle": speech_rms * dbfs_to_rms(-2.5),
        "danger_horn": speech_rms * dbfs_to_rms(-2.5),
        "danger_siren": speech_rms * dbfs_to_rms(6.0),
        "danger_alarm": speech_rms * dbfs_to_rms(8.0),
    }


@dataclass
class SourceSpec:
    source_id: str
    category: str
    mono: np.ndarray
    onset_s: float
    offset_s: float
    source_info: dict[str, Any]
    spatial_mode: str  # "static" | "diffuse" | "moving" | "babble"
    azimuth_deg: float = 0.0
    elevation_deg: float = 0.0
    distance_m: float = 1.0
    trajectory: dict[str, Any] | None = None
    azimuths_seq: np.ndarray | None = None
    elevations_seq: np.ndarray | None = None
    babble_tracks: list[np.ndarray] | None = None
    babble_positions: list[tuple[float, float]] | None = None


def _rms_dbfs(x: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2) + 1e-12))
    return round(float(20.0 * np.log10(max(rms, 1e-7))), 2)


def _linear_pass_trajectory(
    duration_s: float,
    onset_s: float,
    offset_s: float,
    start_az: float,
    end_az: float,
    closest_dist_m: float,
    far_dist_m: float,
    behind: bool = True,
    elevation_deg: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    """Compute sample-wise (azimuth, elevation, distance) for a linear vehicle pass-by."""
    n = int(round(duration_s * SR))
    t = np.arange(n, dtype=np.float64) / SR
    span = max(offset_s - onset_s, 0.5)
    u = np.clip((t - onset_s) / span, 0.0, 1.0)  # 0 -> 1 over active pass

    # Lateral coordinate x_lat moves linearly across the listener's path; depth y_depth is fixed
    # Listener at origin, +front (fx), +right (ry).
    # For a pass behind, fx_const = -closest_dist_m; for a pass in front/side, fx_const = +closest_dist_m.
    fx_const = -closest_dist_m if behind else closest_dist_m
    half_x = np.sqrt(max(far_dist_m ** 2 - closest_dist_m ** 2, 1.0))
    sign = 1.0 if end_az >= start_az else -1.0
    ry = sign * half_x * (2.0 * u - 1.0)
    fx = np.full(n, fx_const, dtype=np.float64)
    uz = np.full(n, np.sin(np.deg2rad(elevation_deg)) * closest_dist_m, dtype=np.float64)

    dist = np.sqrt(fx ** 2 + ry ** 2 + uz ** 2)
    az = np.rad2deg(np.arctan2(ry, fx))
    el = np.rad2deg(np.arcsin(np.clip(uz / np.maximum(dist, 1e-6), -1.0, 1.0)))

    meta = {
        "type": "moving_doppler",
        "start": {"azimuth_deg": round(float(az[int(onset_s * SR)]), 1), "distance_m": round(float(dist[int(onset_s * SR)]), 1)},
        "closest": {"azimuth_deg": 180.0 if behind else 0.0, "distance_m": round(float(closest_dist_m), 1)},
        "end": {"azimuth_deg": round(float(az[min(n - 1, int(offset_s * SR))]), 1), "distance_m": round(float(dist[min(n - 1, int(offset_s * SR))]), 1)},
        "doppler": True,
    }
    return az, el, dist, meta


def _make_siren_pass_source(
    source_id: str,
    style: str,
    duration_s: float,
    onset_s: float,
    offset_s: float,
    rng: np.random.Generator,
    behind: bool = True,
    closest_dist_m: float = 6.0,
    far_dist_m: float = 26.0,
    level: float = 0.24,
) -> SourceSpec:
    n = int(round(duration_s * SR))
    raw_siren = synthesize_siren(style=style, duration_s=duration_s, rng=rng, sr=SR)

    # Gate active window with smooth fade
    t = np.arange(n, dtype=np.float64) / SR
    gate = ((t >= onset_s) & (t <= offset_s)).astype(np.float64)
    fade = max(3, int(round(0.25 * SR)))
    win = np.ones(fade) / fade
    gate = np.convolve(gate, win, mode="same")

    left_to_right = bool(rng.integers(0, 2)) if behind else bool(rng.integers(0, 2))
    start_az = -120.0 if left_to_right else 120.0
    end_az = 120.0 if left_to_right else -120.0
    az, el, dist, traj_meta = _linear_pass_trajectory(
        duration_s=duration_s,
        onset_s=onset_s,
        offset_s=offset_s,
        start_az=start_az,
        end_az=end_az,
        closest_dist_m=closest_dist_m,
        far_dist_m=far_dist_m,
        behind=behind,
    )
    doppler_mono = apply_doppler(raw_siren * gate, dist, sr=SR, ref_distance_m=closest_dist_m)
    rms = float(np.sqrt(np.mean(doppler_mono ** 2) + 1e-12))
    if rms > 1e-6:
        doppler_mono = doppler_mono / rms * level * np.sqrt(max(offset_s - onset_s, 0.5) / duration_s)

    return SourceSpec(
        source_id=source_id,
        category="danger_siren",
        mono=doppler_mono.astype(np.float32),
        onset_s=round(onset_s, 3),
        offset_s=round(offset_s, 3),
        spatial_mode="moving",
        trajectory=traj_meta,
        azimuths_seq=az,
        elevations_seq=el,
        source_info={
            "source_type": "synthesized",
            "generator": f"synth.synthesize_siren(style={style!r}) + synth.apply_doppler",
            "license": SYNTH_LICENSE,
            "attribution": "Synthesized emergency siren with physical Doppler propagation delay",
        },
    )


def _make_synthesized_music_source(
    source_id: str,
    duration_s: float,
    rng: np.random.Generator,
    target_rms: float,
    azimuth_deg: float,
    elevation_deg: float,
    distance_m: float,
    style: str = "lofi",
) -> SourceSpec:
    mus = synthesize_music(duration_s, rng, style=style, sr=SR)
    rms = float(np.sqrt(np.mean(mus ** 2) + 1e-12))
    if rms > 1e-6:
        mus = (mus / rms * target_rms).astype(np.float32)
    return SourceSpec(
        source_id=source_id,
        category="music",
        mono=mus,
        onset_s=0.0,
        offset_s=duration_s,
        spatial_mode="static",
        azimuth_deg=azimuth_deg,
        elevation_deg=elevation_deg,
        distance_m=distance_m,
        source_info={
            "source_type": "synthesized",
            "generator": f"synth.synthesize_music(style={style!r})",
            "license": SYNTH_LICENSE,
            "attribution": "Original deterministic chord progression, bass, and brush-drum synthesis",
        },
    )


def _build_cafe_or_friend(
    recipe: str,
    lib: SourceLibrary,
    duration_s: float,
    rng: np.random.Generator,
    levels: dict[str, float],
    include_extras: bool,
) -> tuple[list[SourceSpec], dict[str, float]]:
    speakers = lib.pick_speakers(rng, 3)
    fg_ids = {s.speaker_id for s in speakers}
    sources: list[SourceSpec] = []

    # 1. Target talker directly in front at 1.0 m
    t_mono, t_meta = lib.build_speech_track(
        speakers[0], duration_s, 0.4, duration_s - 0.3, rng, target_rms=levels["target_speech"]
    )
    sources.append(SourceSpec(
        source_id="target_speech",
        category="target_speech",
        mono=t_mono,
        onset_s=0.4,
        offset_s=round(duration_s - 0.3, 3),
        spatial_mode="static",
        azimuth_deg=0.0,
        elevation_deg=0.0,
        distance_m=1.0,
        source_info=t_meta,
    ))

    # 2 & 3. Two other-table talkers
    az1 = float(rng.uniform(-55.0, -35.0))
    d1 = float(rng.uniform(2.2, 2.8))
    o1_start = float(rng.uniform(0.2, 0.8))
    o1_mono, o1_meta = lib.build_speech_track(
        speakers[1], duration_s, o1_start, duration_s - 0.2, rng, target_rms=levels["interference_speech"]
    )
    sources.append(SourceSpec(
        source_id="other_talker_1",
        category="interference_speech",
        mono=o1_mono,
        onset_s=round(o1_start, 3),
        offset_s=round(duration_s - 0.2, 3),
        spatial_mode="static",
        azimuth_deg=round(az1, 1),
        elevation_deg=0.0,
        distance_m=round(d1, 2),
        source_info=o1_meta,
    ))

    az2 = float(rng.uniform(38.0, 62.0))
    d2 = float(rng.uniform(2.3, 3.1))
    o2_start = float(rng.uniform(0.3, 1.0))
    o2_mono, o2_meta = lib.build_speech_track(
        speakers[2], duration_s, o2_start, duration_s - 0.2, rng, target_rms=levels["interference_speech"] * 0.94
    )
    sources.append(SourceSpec(
        source_id="other_talker_2",
        category="interference_speech",
        mono=o2_mono,
        onset_s=round(o2_start, 3),
        offset_s=round(duration_s - 0.2, 3),
        spatial_mode="static",
        azimuth_deg=round(az2, 1),
        elevation_deg=0.0,
        distance_m=round(d2, 2),
        source_info=o2_meta,
    ))

    # 4. Cafe crowd babble from 8-12 distinct LibriSpeech voices (diffuse surround, low level)
    n_babble = int(rng.integers(8, 13))
    babble_tracks, babble_meta = lib.build_babble_voices(
        duration_s,
        rng,
        n_voices=n_babble,
        exclude_ids=fg_ids,
        per_voice_rms=levels["babble_per_voice"],
    )
    babble_positions = [
        (round(float(-165.0 + (330.0 * k / max(n_babble - 1, 1)) + rng.uniform(-8.0, 8.0)), 1),
         round(float(rng.uniform(3.2, 5.4)), 2))
        for k in range(n_babble)
    ]
    sources.append(SourceSpec(
        source_id="cafe_babble",
        category="background",
        mono=np.sum(babble_tracks, axis=0).astype(np.float32),
        onset_s=0.0,
        offset_s=duration_s,
        spatial_mode="babble",
        distance_m=4.0,
        babble_tracks=babble_tracks,
        babble_positions=babble_positions,
        source_info=babble_meta,
    ))

    # 5. Verified CC0 dishes clinking
    dish_mono, dish_meta = lib.build_cc0_track(
        "dishes", duration_s, 0.5, duration_s - 0.5, rng, target_rms=levels["background_event"]
    )
    sources.append(SourceSpec(
        source_id="dishes",
        category="background_event",
        mono=dish_mono,
        onset_s=0.5,
        offset_s=round(duration_s - 0.5, 3),
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(75.0, 115.0)), 1),
        elevation_deg=0.0,
        distance_m=2.8,
        source_info=dish_meta,
    ))

    if include_extras:
        # Original synthesized overhead cafe music
        sources.append(_make_synthesized_music_source(
            source_id="cafe_music",
            duration_s=duration_s,
            rng=rng,
            target_rms=levels["music"],
            azimuth_deg=-25.0,
            elevation_deg=25.0,
            distance_m=3.0,
            style="lofi",
        ))

    # 6. Scripted passing siren with Doppler behind the cafe window/street
    if duration_s >= 20.0:
        s_on, s_off = 12.0, 21.0
    else:
        s_on = round(float(rng.uniform(0.8, 1.8)), 2)
        s_off = round(min(duration_s - 0.4, s_on + float(rng.uniform(3.0, 3.8))), 2)
    style = str(rng.choice(["wail", "yelp"]))
    sources.append(_make_siren_pass_source(
        source_id="siren_passing",
        style=style,
        duration_s=duration_s,
        onset_s=s_on,
        offset_s=s_off,
        rng=rng,
        behind=True,
        closest_dist_m=6.0,
        far_dist_m=26.0,
        level=levels["danger_siren"],
    ))
    return sources, {"rt60_s": 0.35, "wet_db": -12.0}


def _build_street(lib: SourceLibrary, duration_s: float, rng: np.random.Generator, levels: dict[str, float]) -> tuple[list[SourceSpec], dict[str, float]]:
    speakers = lib.pick_speakers(rng, 1)
    sources: list[SourceSpec] = []

    t_mono, t_meta = lib.build_speech_track(
        speakers[0], duration_s, 0.3, duration_s - 0.3, rng, target_rms=levels["target_speech"]
    )
    sources.append(SourceSpec(
        source_id="target_speech",
        category="target_speech",
        mono=t_mono,
        onset_s=0.3,
        offset_s=round(duration_s - 0.3, 3),
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(-10.0, 10.0)), 1),
        elevation_deg=0.0,
        distance_m=1.1,
        source_info=t_meta,
    ))

    st_mono, st_meta = lib.build_cc0_track("street", duration_s, 0.0, duration_s, rng, target_rms=levels["background"] * 1.15)
    sources.append(SourceSpec(
        source_id="street_ambience",
        category="background",
        mono=st_mono,
        onset_s=0.0,
        offset_s=duration_s,
        spatial_mode="diffuse",
        distance_m=4.0,
        source_info=st_meta,
    ))

    # Passing car with Doppler
    c_on = 3.0 if duration_s >= 20.0 else 0.5
    c_off = 11.0 if duration_s >= 20.0 else duration_s - 0.5
    car_mono, car_meta = lib.build_cc0_track("car", duration_s, c_on, c_off, rng, target_rms=levels["vehicle"])
    az_c, el_c, dist_c, traj_c = _linear_pass_trajectory(
        duration_s, c_on, c_off, -85.0, 85.0, closest_dist_m=4.2, far_dist_m=22.0, behind=False
    )
    car_doppler = apply_doppler(car_mono, dist_c, sr=SR, ref_distance_m=4.2)
    sources.append(SourceSpec(
        source_id="car_passing",
        category="vehicle",
        mono=car_doppler,
        onset_s=round(c_on, 3),
        offset_s=round(c_off, 3),
        spatial_mode="moving",
        trajectory=traj_c,
        azimuths_seq=az_c,
        elevations_seq=el_c,
        source_info=car_meta,
    ))

    # Car horn event
    h_on = 9.0 if duration_s >= 20.0 else 1.8
    h_off = min(duration_s - 0.3, h_on + (2.0 if duration_s >= 20.0 else 1.4))
    horn_mono, horn_meta = lib.build_cc0_track("horn", duration_s, h_on, h_off, rng, target_rms=levels["danger_horn"])
    sources.append(SourceSpec(
        source_id="car_horn",
        category="danger_horn",
        mono=horn_mono,
        onset_s=round(h_on, 3),
        offset_s=round(h_off, 3),
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(-65.0, 65.0)), 1),
        elevation_deg=0.0,
        distance_m=5.5,
        source_info=horn_meta,
    ))

    # Passing siren
    s_on = 15.0 if duration_s >= 20.0 else 1.4
    s_off = 24.5 if duration_s >= 20.0 else min(duration_s - 0.3, 4.9)
    style = str(rng.choice(["wail", "yelp", "hilo"]))
    sources.append(_make_siren_pass_source(
        source_id="siren_passing",
        style=style,
        duration_s=duration_s,
        onset_s=s_on,
        offset_s=s_off,
        rng=rng,
        behind=False,
        closest_dist_m=5.0,
        far_dist_m=28.0,
        level=levels["danger_siren"] * 1.1,
    ))
    return sources, {"rt60_s": 0.14, "wet_db": -18.0}


def _build_kitchen(lib: SourceLibrary, duration_s: float, rng: np.random.Generator, levels: dict[str, float]) -> tuple[list[SourceSpec], dict[str, float]]:
    speakers = lib.pick_speakers(rng, 2)
    sources: list[SourceSpec] = []

    t_mono, t_meta = lib.build_speech_track(
        speakers[0], duration_s, 0.4, duration_s - 0.3, rng, target_rms=levels["target_speech"]
    )
    sources.append(SourceSpec(
        source_id="target_speech",
        category="target_speech",
        mono=t_mono,
        onset_s=0.4,
        offset_s=round(duration_s - 0.3, 3),
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(-12.0, 12.0)), 1),
        elevation_deg=0.0,
        distance_m=1.25,
        source_info=t_meta,
    ))

    o_mono, o_meta = lib.build_speech_track(
        speakers[1], duration_s, 1.0, duration_s - 0.4, rng, target_rms=levels["interference_speech"] * 0.9
    )
    sources.append(SourceSpec(
        source_id="other_talker_1",
        category="interference_speech",
        mono=o_mono,
        onset_s=1.0,
        offset_s=round(duration_s - 0.4, 3),
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(-65.0, -40.0)), 1),
        elevation_deg=0.0,
        distance_m=2.5,
        source_info=o_meta,
    ))

    kit_mono, kit_meta = lib.build_cc0_track("kitchen", duration_s, 0.0, duration_s, rng, target_rms=levels["background"] * 1.15)
    sources.append(SourceSpec(
        source_id="kitchen_ambience",
        category="background",
        mono=kit_mono,
        onset_s=0.0,
        offset_s=duration_s,
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(35.0, 65.0)), 1),
        elevation_deg=-5.0,
        distance_m=2.1,
        source_info=kit_meta,
    ))

    dish_mono, dish_meta = lib.build_cc0_track("dishes", duration_s, 0.3, duration_s - 0.2, rng, target_rms=levels["background_event"] * 1.3)
    sources.append(SourceSpec(
        source_id="dishes",
        category="background_event",
        mono=dish_mono,
        onset_s=0.3,
        offset_s=round(duration_s - 0.2, 3),
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(-50.0, -25.0)), 1),
        elevation_deg=-10.0,
        distance_m=1.9,
        source_info=dish_meta,
    ))

    sources.append(_make_synthesized_music_source(
        source_id="kitchen_music",
        duration_s=duration_s,
        rng=rng,
        target_rms=levels["music"] * 1.1,
        azimuth_deg=115.0,
        elevation_deg=5.0,
        distance_m=2.9,
        style="acoustic",
    ))
    return sources, {"rt60_s": 0.32, "wet_db": -11.0}


def _build_park(lib: SourceLibrary, duration_s: float, rng: np.random.Generator, levels: dict[str, float]) -> tuple[list[SourceSpec], dict[str, float]]:
    speakers = lib.pick_speakers(rng, 2)
    sources: list[SourceSpec] = []

    t_mono, t_meta = lib.build_speech_track(
        speakers[0], duration_s, 0.3, duration_s - 0.3, rng, target_rms=levels["target_speech"]
    )
    sources.append(SourceSpec(
        source_id="target_speech",
        category="target_speech",
        mono=t_mono,
        onset_s=0.3,
        offset_s=round(duration_s - 0.3, 3),
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(-8.0, 8.0)), 1),
        elevation_deg=0.0,
        distance_m=1.15,
        source_info=t_meta,
    ))

    o_mono, o_meta = lib.build_speech_track(
        speakers[1], duration_s, 0.8, duration_s - 0.5, rng, target_rms=levels["interference_speech"] * 0.85
    )
    sources.append(SourceSpec(
        source_id="other_talker_1",
        category="interference_speech",
        mono=o_mono,
        onset_s=0.8,
        offset_s=round(duration_s - 0.5, 3),
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(55.0, 85.0)), 1),
        elevation_deg=0.0,
        distance_m=3.4,
        source_info=o_meta,
    ))

    pk_mono, pk_meta = lib.build_cc0_track("park", duration_s, 0.0, duration_s, rng, target_rms=levels["background"])
    sources.append(SourceSpec(
        source_id="park_ambience",
        category="background",
        mono=pk_mono,
        onset_s=0.0,
        offset_s=duration_s,
        spatial_mode="diffuse",
        distance_m=4.5,
        source_info=pk_meta,
    ))

    bird_mono, bird_meta = lib.build_cc0_track("birds", duration_s, 0.0, duration_s, rng, target_rms=levels["background_event"] * 1.2)
    sources.append(SourceSpec(
        source_id="birds",
        category="nature",
        mono=bird_mono,
        onset_s=0.0,
        offset_s=duration_s,
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(-45.0, 45.0)), 1),
        elevation_deg=round(float(rng.uniform(25.0, 40.0)), 1),
        distance_m=3.5,
        source_info=bird_meta,
    ))

    # Distant car along perimeter road
    c_on = 10.0 if duration_s >= 20.0 else 1.0
    c_off = 19.0 if duration_s >= 20.0 else duration_s - 0.6
    car_mono, car_meta = lib.build_cc0_track("car", duration_s, c_on, c_off, rng, target_rms=levels["vehicle"] * 0.65)
    az_c, el_c, dist_c, traj_c = _linear_pass_trajectory(
        duration_s, c_on, c_off, -135.0, 135.0, closest_dist_m=9.0, far_dist_m=24.0, behind=True
    )
    car_doppler = apply_doppler(car_mono, dist_c, sr=SR, ref_distance_m=9.0)
    sources.append(SourceSpec(
        source_id="distant_car",
        category="vehicle",
        mono=car_doppler,
        onset_s=round(c_on, 3),
        offset_s=round(c_off, 3),
        spatial_mode="moving",
        trajectory=traj_c,
        azimuths_seq=az_c,
        elevations_seq=el_c,
        source_info=car_meta,
    ))
    return sources, {"rt60_s": 0.10, "wet_db": -20.0}


def _build_home_alone(lib: SourceLibrary, duration_s: float, rng: np.random.Generator, levels: dict[str, float]) -> tuple[list[SourceSpec], dict[str, float]]:
    sources: list[SourceSpec] = []

    hum_mono = synthesize_home_hum(duration_s, rng, sr=SR)
    sources.append(SourceSpec(
        source_id="home_ambience",
        category="background",
        mono=hum_mono,
        onset_s=0.0,
        offset_s=duration_s,
        spatial_mode="static",
        azimuth_deg=65.0,
        elevation_deg=0.0,
        distance_m=2.4,
        source_info={
            "source_type": "synthesized",
            "generator": "synth.synthesize_home_hum",
            "license": SYNTH_LICENSE,
            "attribution": "Synthesized indoor HVAC/fridge hum and wall clock tick",
        },
    ))

    sources.append(_make_synthesized_music_source(
        source_id="room_music",
        duration_s=duration_s,
        rng=rng,
        target_rms=levels["music"] * 1.15,
        azimuth_deg=-30.0,
        elevation_deg=0.0,
        distance_m=2.4,
        style="lofi",
    ))

    # Soft speech (reading/podcast/voice) so every scene has a CEC2 anechoic target reference
    speakers = lib.pick_speakers(rng, 1)
    sp_end = 10.0 if duration_s >= 20.0 else duration_s - 0.5
    sp_mono, sp_meta = lib.build_speech_track(
        speakers[0], duration_s, 0.5, sp_end, rng, target_rms=levels["target_speech"] * 0.72
    )
    sources.append(SourceSpec(
        source_id="target_speech",
        category="target_speech",
        mono=sp_mono,
        onset_s=0.5,
        offset_s=round(sp_end, 3),
        spatial_mode="static",
        azimuth_deg=-15.0,
        elevation_deg=0.0,
        distance_m=1.8,
        source_info=sp_meta,
    ))

    # Smoke alarm (T3 pattern ~3.1 kHz)
    sm_on = 4.5 if duration_s >= 20.0 else 0.8
    sm_off = 16.5 if duration_s >= 20.0 else duration_s - 0.3
    smoke_mono = synthesize_smoke_alarm_t3(duration_s, rng, f0=3100.0, onset_s=sm_on, sr=SR)
    t = np.arange(len(smoke_mono), dtype=np.float32) / SR
    smoke_mono *= ((t >= sm_on) & (t <= sm_off)).astype(np.float32)
    rms_sm = float(np.sqrt(np.mean(smoke_mono ** 2) + 1e-12))
    if rms_sm > 1e-6:
        smoke_mono = (smoke_mono / rms_sm * (levels["danger_alarm"] * 0.5)).astype(np.float32)
    sources.append(SourceSpec(
        source_id="smoke_alarm_t3",
        category="danger_smoke_alarm",
        mono=smoke_mono,
        onset_s=round(sm_on, 3),
        offset_s=round(sm_off, 3),
        spatial_mode="static",
        azimuth_deg=round(float(rng.uniform(25.0, 55.0)), 1),
        elevation_deg=38.0,
        distance_m=2.8,
        source_info={
            "source_type": "synthesized",
            "generator": "synth.synthesize_smoke_alarm_t3(f0=3100Hz)",
            "license": SYNTH_LICENSE,
            "attribution": "Synthesized UL 217 Temporal-Three (T3) ~3.1 kHz smoke alarm",
        },
    ))

    # CO alarm (T4 pattern) in 30s demo and half of eval scenes
    if duration_s >= 20.0 or int(rng.integers(0, 2)) == 1:
        co_on = 18.0 if duration_s >= 20.0 else 1.5
        co_off = 28.5 if duration_s >= 20.0 else duration_s - 0.3
        co_mono = synthesize_co_alarm_t4(duration_s, rng, f0=3100.0, onset_s=co_on, sr=SR)
        co_mono *= ((t >= co_on) & (t <= co_off)).astype(np.float32)
        rms_co = float(np.sqrt(np.mean(co_mono ** 2) + 1e-12))
        if rms_co > 1e-6:
            co_mono = (co_mono / rms_co * (levels["danger_alarm"] * 0.42)).astype(np.float32)
        sources.append(SourceSpec(
            source_id="co_alarm_t4",
            category="danger_co_alarm",
            mono=co_mono,
            onset_s=round(co_on, 3),
            offset_s=round(co_off, 3),
            spatial_mode="static",
            azimuth_deg=round(float(rng.uniform(-130.0, -90.0)), 1),
            elevation_deg=22.0,
            distance_m=3.6,
            source_info={
                "source_type": "synthesized",
                "generator": "synth.synthesize_co_alarm_t4(f0=3100Hz)",
                "license": SYNTH_LICENSE,
                "attribution": "Synthesized UL 2034 Temporal-Four (T4) ~3.1 kHz CO alarm",
            },
        ))

    return sources, {"rt60_s": 0.28, "wet_db": -13.0}


def generate_scene(
    recipe: str,
    seed: int,
    duration_s: float,
    out_dir: Path,
    lib: SourceLibrary,
    hrtf: CipicHRTF,
    scene_id: str | None = None,
    target_speech_dbfs: float = -21.0,
) -> dict[str, Any]:
    """Generate one binaural scene with clean stems and scene.json ground truth."""
    if recipe not in RECIPES:
        raise ValueError(f"Unknown recipe {recipe!r}; expected one of {RECIPES}")

    levels = configure_levels(target_speech_dbfs=target_speech_dbfs)
    rng = np.random.default_rng(seed)
    if recipe == "cafe":
        specs, room_cfg = _build_cafe_or_friend(recipe, lib, duration_s, rng, levels, include_extras=True)
    elif recipe == "talk_with_friend":
        specs, room_cfg = _build_cafe_or_friend(recipe, lib, duration_s, rng, levels, include_extras=False)
    elif recipe == "street":
        specs, room_cfg = _build_street(lib, duration_s, rng, levels)
    elif recipe == "kitchen":
        specs, room_cfg = _build_kitchen(lib, duration_s, rng, levels)
    elif recipe == "park":
        specs, room_cfg = _build_park(lib, duration_s, rng, levels)
    elif recipe == "home_alone":
        specs, room_cfg = _build_home_alone(lib, duration_s, rng, levels)
    else:
        raise ValueError(recipe)

    rir = make_room_rir(room_cfg["rt60_s"], rng, sr=SR, wet_db=room_cfg["wet_db"])
    n_samples = int(round(duration_s * SR))
    stems_bin: list[np.ndarray] = []
    target_dry_bin: np.ndarray | None = None
    target_dry_id: str | None = None

    for spec in specs:
        if spec.spatial_mode == "static":
            dry_bin = spatialize_static(
                spec.mono, hrtf, azimuth_deg=spec.azimuth_deg, elevation_deg=spec.elevation_deg, distance_m=spec.distance_m
            )
        elif spec.spatial_mode == "diffuse":
            dry_bin = spatialize_diffuse(spec.mono, hrtf, distance_m=spec.distance_m)
        elif spec.spatial_mode == "babble":
            assert spec.babble_tracks is not None and spec.babble_positions is not None
            dry_bin = np.zeros((n_samples, 2), dtype=np.float32)
            for v_track, (v_az, v_dist) in zip(spec.babble_tracks, spec.babble_positions):
                dry_bin += spatialize_static(
                    v_track, hrtf, azimuth_deg=v_az, elevation_deg=0.0, distance_m=v_dist
                )
        elif spec.spatial_mode == "moving":
            assert spec.azimuths_seq is not None and spec.elevations_seq is not None
            dry_bin = spatialize_moving(spec.mono, hrtf, spec.azimuths_seq, spec.elevations_seq)
        else:
            raise ValueError(spec.spatial_mode)

        if spec.category == "target_speech":
            target_dry_bin = dry_bin[:n_samples]
            target_dry_id = spec.source_id

        wet_bin = apply_room_reverb(dry_bin, rir)[:n_samples]
        stems_bin.append(wet_bin)

    mix = np.sum(stems_bin, axis=0).astype(np.float64)
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    scale = 0.89 / peak if peak > 0.89 else 1.0
    global_gain_db = round(float(20.0 * np.log10(scale)), 3)

    out_dir.mkdir(parents=True, exist_ok=True)
    stems_dir = out_dir / "stems"
    stems_dir.mkdir(parents=True, exist_ok=True)

    mix_scaled = (mix * scale).astype(np.float32)
    sf.write(str(out_dir / "mix_binaural.wav"), mix_scaled, SR, subtype="PCM_16")

    target_dry_rel: str | None = None
    if target_dry_bin is not None and target_dry_id is not None:
        target_dry_rel = f"stems/{target_dry_id}_dry.wav"
        dry_scaled = (target_dry_bin.astype(np.float64) * scale).astype(np.float32)
        sf.write(str(out_dir / target_dry_rel), dry_scaled, SR, subtype="PCM_16")

    sources_json: list[dict[str, Any]] = []
    for spec, stem_arr in zip(specs, stems_bin):
        stem_scaled = (stem_arr.astype(np.float64) * scale).astype(np.float32)
        stem_rel = f"stems/{spec.source_id}.wav"
        sf.write(str(out_dir / stem_rel), stem_scaled, SR, subtype="PCM_16")

        if spec.spatial_mode == "static":
            pos_meta: dict[str, Any] = {
                "type": "static",
                "azimuth_deg": spec.azimuth_deg,
                "elevation_deg": spec.elevation_deg,
                "distance_m": spec.distance_m,
            }
        elif spec.spatial_mode == "diffuse":
            pos_meta = {
                "type": "diffuse_surround",
                "azimuths_deg": [-45.0, 45.0, -135.0, 135.0],
                "elevation_deg": 0.0,
                "distance_m": spec.distance_m,
            }
        elif spec.spatial_mode == "babble":
            assert spec.babble_positions is not None
            pos_meta = {
                "type": "diffuse_babble",
                "voices": [{"azimuth_deg": az, "distance_m": d} for az, d in spec.babble_positions],
            }
        else:
            pos_meta = spec.trajectory or {"type": "moving_doppler"}

        sources_json.append({
            "id": spec.source_id,
            "category": spec.category,
            "stem_file": stem_rel,
            "position": pos_meta,
            "onset_s": spec.onset_s,
            "offset_s": spec.offset_s,
            "level_dbfs": _rms_dbfs(stem_scaled),
            "source_info": spec.source_info,
        })

    scene_meta: dict[str, Any] = {
        "scene_id": scene_id or out_dir.name,
        "recipe": recipe,
        "seed": seed,
        "duration_s": duration_s,
        "sample_rate": SR,
        "channels": 2,
        "target_speech_dbfs": target_speech_dbfs,
        "mix_file": "mix_binaural.wav",
        "target_dry_stem": target_dry_rel,
        "mix_level_dbfs": _rms_dbfs(mix_scaled),
        "global_gain_db": global_gain_db,
        "hrtf": {
            "database": "CIPIC HRTF Database (Release 1.1)",
            "subject": hrtf.subject_id,
            "file": str(hrtf.mat_path.resolve().relative_to(WORLD_DIR.resolve())),
            "source_url": CIPIC_SOURCE_URL,
            "license": CIPIC_LICENSE,
            "license_url": CIPIC_LICENSE_URL,
        },
        "room_reverb": room_cfg,
        "sources": sources_json,
    }
    (out_dir / "scene.json").write_text(json.dumps(scene_meta, indent=2), encoding="utf-8")
    return scene_meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Earshot 3D binaural scene generator")
    parser.add_argument("--demo", action="store_true", help="Generate all 6 x 30s demo scenes (5 envs + talk_with_friend) into world/out/")
    parser.add_argument("--eval-count", type=int, default=0, help="Number of 6s seeded eval scenes in world/out/eval/")
    parser.add_argument("--recipe", choices=RECIPES, help="Generate a single custom scene")
    parser.add_argument("--seed", type=int, default=42, help="Seed for single scene or base seed for batch")
    parser.add_argument("--duration", type=float, default=30.0, help="Duration in seconds for single scene")
    parser.add_argument("--target-speech-dbfs", type=float, default=-21.0, help="Target speech RMS level in dBFS (scales all scene levels)")
    parser.add_argument("--out-dir", type=Path, default=WORLD_DIR / "out", help="Output root directory")
    parser.add_argument("--hrtf", type=str, default="hrir_021.mat", help="CIPIC .mat filename in assets/cipic/")
    args = parser.parse_args()

    lib = SourceLibrary(WORLD_DIR)
    cipic_dir = WORLD_DIR / "assets" / "cipic"
    hrtf_cache = {
        p.name: CipicHRTF.load(p, target_sr=SR)
        for p in sorted(cipic_dir.glob("hrir_*.mat"))
    }
    default_hrtf = hrtf_cache[args.hrtf]

    if args.demo:
        for idx, recipe in enumerate(DEMO_RECIPES):
            scene_seed = args.seed + idx * 101
            scene_dir = args.out_dir / recipe
            meta = generate_scene(
                recipe=recipe,
                seed=scene_seed,
                duration_s=30.0,
                out_dir=scene_dir,
                lib=lib,
                hrtf=default_hrtf,
                scene_id=recipe,
                target_speech_dbfs=args.target_speech_dbfs,
            )
            print(f"[demo] {recipe}: seed={scene_seed}, sources={len(meta['sources'])}, mix_dbfs={meta['mix_level_dbfs']}")

    if args.eval_count > 0:
        eval_root = args.out_dir / "eval"
        eval_root.mkdir(parents=True, exist_ok=True)
        hrtf_names = sorted(hrtf_cache.keys())
        index_rows: list[dict[str, Any]] = []
        for i in range(args.eval_count):
            recipe = RECIPES[i % len(RECIPES)]
            scene_seed = 10000 + i
            hrtf_obj = hrtf_cache[hrtf_names[i % len(hrtf_names)]]
            scene_id = f"scene_{i:04d}_{recipe}"
            scene_dir = eval_root / scene_id
            meta = generate_scene(
                recipe=recipe,
                seed=scene_seed,
                duration_s=6.0,
                out_dir=scene_dir,
                lib=lib,
                hrtf=hrtf_obj,
                scene_id=scene_id,
                target_speech_dbfs=args.target_speech_dbfs,
            )
            index_rows.append({
                "scene_id": scene_id,
                "recipe": recipe,
                "seed": scene_seed,
                "hrtf_subject": hrtf_obj.subject_id,
                "num_sources": len(meta["sources"]),
                "mix_level_dbfs": meta["mix_level_dbfs"],
            })
            if (i + 1) % 25 == 0 or i + 1 == args.eval_count:
                print(f"[eval] generated {i + 1}/{args.eval_count} scenes")
        (eval_root / "index.json").write_text(json.dumps(index_rows, indent=2), encoding="utf-8")

    if args.recipe and not args.demo and args.eval_count == 0:
        meta = generate_scene(
            recipe=args.recipe,
            seed=args.seed,
            duration_s=args.duration,
            out_dir=args.out_dir / f"{args.recipe}_{args.seed}",
            lib=lib,
            hrtf=default_hrtf,
            target_speech_dbfs=args.target_speech_dbfs,
        )
        print(f"[single] {args.recipe}: seed={args.seed}, sources={len(meta['sources'])}, mix_dbfs={meta['mix_level_dbfs']}")


if __name__ == "__main__":
    main()
