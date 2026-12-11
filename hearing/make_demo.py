"""Build the synthetic babble demo and the MSBG "empathy flip" audio clips.

Writes to hearing/out/:
    clean.wav              binaural speech, LibriSpeech 1089-134686-0000, 65 dB SPL
    noisy.wav              clean + synthetic babble at 0 dB SNR (6 talkers, panned)
    clean_with_loss.wav    clean through MSBG, moderate profile   (audible clip, NOT scored)
    noisy_with_loss.wav    noisy through MSBG, moderate profile   (audible clip, NOT scored)

Scoring is not done here. MSBG output is never scored. Scores come from eval_scene.py and
score.py, which use the CEC2 convention (hearing-aid output vs clean reference, audiogram
inside HASPI).

Needs the LibriSpeech test-clean archive extracted under hearing/data/librispeech/extracted
(see REPORT.md for the download command and checksum).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

import common
import simulate

LS_ROOT = common.HERE / "data" / "librispeech" / "extracted" / "LibriSpeech" / "test-clean"
SPEECH_ID = "1089-134686-0000"
LOSS_PROFILE = "moderate"
# Azimuths (degrees, negative = left) for the six babble talkers. Constant-power panning.
BABBLE_AZIMUTHS_DEG = [-75.0, -40.0, -10.0, 15.0, 45.0, 70.0]
SNR_DB = 0.0


def _flac_path(utt_id: str) -> Path:
    speaker, chapter, _ = utt_id.split("-")
    return LS_ROOT / speaker / chapter / f"{utt_id}.flac"


def _read_mono(path: Path) -> np.ndarray:
    x, sr = common.read_audio(path)
    if sr != 16000:
        raise ValueError(f"{path} is {sr} Hz, expected 16 kHz LibriSpeech")
    return x[:, 0]


def load_speech() -> np.ndarray:
    return _read_mono(_flac_path(SPEECH_ID))


def load_babble(n_samples: int) -> tuple[np.ndarray, list[str]]:
    """Six talkers, one per speaker directory (not 1089), each built by concatenating
    that speaker's utterances in sorted order until the length covers the speech."""
    speakers = sorted(p.name for p in LS_ROOT.iterdir() if p.is_dir() and p.name != SPEECH_ID.split("-")[0])
    talkers, used = [], []
    for spk in speakers[: len(BABBLE_AZIMUTHS_DEG)]:
        utts = sorted(LS_ROOT.glob(f"{spk}/*/*.flac"))
        pieces, total = [], 0
        for u in utts:
            x = _read_mono(u)
            pieces.append(x)
            total += len(x)
            used.append(u.stem)
            if total >= n_samples:
                break
        talkers.append(np.concatenate(pieces)[:n_samples])
    return np.stack(talkers, axis=0), used


def pan_gains(azimuth_deg: float) -> tuple[float, float]:
    """Constant-power pan: (left, right) gains. 0 degrees gives 0.707 in each ear."""
    phase = np.pi / 4.0 * (1.0 + np.sin(np.deg2rad(azimuth_deg)))
    return float(np.cos(phase)), float(np.sin(phase))


def build_mixture(speech: np.ndarray) -> dict:
    n = len(speech)
    talkers, utt_ids = load_babble(n)

    # Clean: speech frontal (identical in both ears), calibrated to 65 dB SPL.
    speech_cal = speech / common.rms(speech) * common.db_spl_to_rms(common.REF_LEVEL_DB_SPL)
    clean = np.stack([speech_cal, speech_cal], axis=1)

    babble = np.zeros((n, 2))
    for talker, az in zip(talkers, BABBLE_AZIMUTHS_DEG):
        gl, gr = pan_gains(az)
        babble[:, 0] += gl * talker
        babble[:, 1] += gr * talker

    # Scale babble so that the overall power ratio speech:babble is SNR_DB.
    p_clean = np.mean(clean**2)
    p_babble = np.mean(babble**2)
    babble *= np.sqrt(p_clean / p_babble / 10.0 ** (SNR_DB / 10.0))
    noisy = clean + babble

    achieved_snr = 10 * np.log10(np.mean(clean**2) / np.mean(babble**2))
    return {
        "clean": clean,
        "noisy": noisy,
        "babble_utterances": utt_ids,
        "achieved_snr_db": float(achieved_snr),
        "clean_rms": common.rms(clean),
        "noisy_rms": common.rms(noisy),
    }


def main() -> None:
    out = common.OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    speech = load_speech()
    mix = build_mixture(speech)
    sr = 16000

    common.write_audio(out / "clean.wav", mix["clean"], sr)
    common.write_audio(out / "noisy.wav", mix["noisy"], sr)
    print(f"babble talkers (utterances): {', '.join(mix['babble_utterances'])}")
    print(f"achieved SNR: {mix['achieved_snr_db']:.3f} dB")
    print(f"clean RMS {mix['clean_rms']:.6f} ({common.rms_to_db_spl(mix['clean_rms']):.2f} dB SPL implied)")
    print(f"noisy RMS {mix['noisy_rms']:.6f} ({common.rms_to_db_spl(mix['noisy_rms']):.2f} dB SPL implied)")

    # Audible empathy-flip clips only. These are never scored.
    for src, dst in [("clean.wav", "clean_with_loss.wav"), ("noisy.wav", "noisy_with_loss.wav")]:
        info = simulate.simulate_file(out / src, LOSS_PROFILE, out / dst)
        print(f"MSBG {info['profile']} (audible clip, not scored): {src} -> {dst}  "
              f"out_vs_in={info['out_vs_in_db']:.2f} dB")


if __name__ == "__main__":
    main()
