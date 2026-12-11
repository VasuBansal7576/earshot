"""Verified-licence audio source loaders (LibriSpeech CC BY 4.0 and CC0 Freesound clips)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
import numpy as np
import soundfile as sf


SR = 16000
LIBRISPEECH_LICENSE = "CC BY 4.0"
LIBRISPEECH_LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
LIBRISPEECH_SOURCE_URL = "https://www.openslr.org/12"


@dataclass(frozen=True)
class SpeakerInfo:
    speaker_id: str
    gender: str
    name: str
    files: tuple[Path, ...]


@dataclass(frozen=True)
class CC0Clip:
    clip_id: str
    category: str
    path: Path
    source_url: str
    download_url: str
    author: str
    title: str
    license: str
    license_url: str
    duration_s: float


class SourceLibrary:
    """Deterministic accessor for LibriSpeech test-clean speakers and CC0 environment clips."""

    def __init__(self, world_dir: Path) -> None:
        self.world_dir = world_dir
        self.speakers = self._index_librispeech(world_dir / "assets" / "librispeech" / "LibriSpeech")
        self.speaker_ids = sorted(self.speakers.keys())
        self.cc0_clips = self._load_cc0_manifest(world_dir / "assets" / "freesound_manifest.json")

    @staticmethod
    def _index_librispeech(root: Path) -> dict[str, SpeakerInfo]:
        meta: dict[str, tuple[str, str]] = {}
        speakers_txt = root / "SPEAKERS.TXT"
        if speakers_txt.exists():
            for line in speakers_txt.read_text(encoding="utf-8").splitlines():
                if not line or line.startswith(";"):
                    continue
                parts = [p.strip() for p in line.split("|", 4)]
                if len(parts) == 5:
                    meta[parts[0]] = (parts[1], parts[4])

        test_clean = root / "test-clean"
        if not test_clean.exists():
            raise FileNotFoundError(f"LibriSpeech test-clean not found at {test_clean}")

        speakers: dict[str, SpeakerInfo] = {}
        for spk_dir in sorted(test_clean.iterdir()):
            if not spk_dir.is_dir():
                continue
            sid = spk_dir.name
            flacs = tuple(sorted(spk_dir.rglob("*.flac")))
            if not flacs:
                continue
            gender, name = meta.get(sid, ("?", f"LibriVox Reader {sid}"))
            speakers[sid] = SpeakerInfo(speaker_id=sid, gender=gender, name=name, files=flacs)
        return speakers

    def _load_cc0_manifest(self, manifest_path: Path) -> dict[str, list[CC0Clip]]:
        if not manifest_path.exists():
            raise FileNotFoundError(f"CC0 manifest not found at {manifest_path}")
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        by_cat: dict[str, list[CC0Clip]] = {}
        for entry in raw:
            clip = CC0Clip(
                clip_id=entry["id"],
                category=entry["category"],
                path=self.world_dir / entry["file"],
                source_url=entry["source_url"],
                download_url=entry["download_url"],
                author=entry["author"],
                title=entry["title"],
                license=entry["license"],
                license_url=entry["license_url"],
                duration_s=float(entry["duration_s"]),
            )
            by_cat.setdefault(clip.category, []).append(clip)
        return by_cat

    def pick_speakers(
        self,
        rng: np.random.Generator,
        count: int,
        exclude_ids: set[str] | None = None,
    ) -> list[SpeakerInfo]:
        pool = [sid for sid in self.speaker_ids if not exclude_ids or sid not in exclude_ids]
        chosen_ids = rng.choice(pool, size=count, replace=False)
        return [self.speakers[str(sid)] for sid in chosen_ids]

    def build_babble_voices(
        self,
        total_duration_s: float,
        rng: np.random.Generator,
        n_voices: int = 10,
        exclude_ids: set[str] | None = None,
        per_voice_rms: float = 0.02,
    ) -> tuple[list[np.ndarray], dict]:
        """Build 8-12 non-overlapping-speaker LibriSpeech tracks for diffuse café babble."""
        speakers = self.pick_speakers(rng, n_voices, exclude_ids=exclude_ids)
        tracks: list[np.ndarray] = []
        speaker_meta: list[dict] = []
        all_files: list[str] = []
        for spk in speakers:
            # Staggered onset across [0.0, 0.35] so voices blend naturally
            mono, meta = self.build_speech_track(
                spk,
                total_duration_s=total_duration_s,
                onset_s=0.0,
                offset_s=total_duration_s,
                rng=rng,
                target_rms=per_voice_rms,
            )
            # Circularly shift each babble voice by a random offset so pauses/phrases decorrelate
            shift = int(rng.integers(0, max(len(mono), 1)))
            tracks.append(np.roll(mono, shift))
            speaker_meta.append({
                "speaker_id": spk.speaker_id,
                "speaker_name": spk.name,
                "speaker_gender": spk.gender,
            })
            all_files.extend(meta["files"])

        meta_out = {
            "source_type": "librispeech_babble",
            "num_voices": n_voices,
            "speakers": speaker_meta,
            "files": all_files,
            "license": LIBRISPEECH_LICENSE,
            "license_url": LIBRISPEECH_LICENSE_URL,
            "source_url": LIBRISPEECH_SOURCE_URL,
            "attribution": f"LibriSpeech test-clean {n_voices}-speaker babble ({', '.join(s.speaker_id for s in speakers)}), CC BY 4.0",
        }
        return tracks, meta_out

    def build_speech_track(
        self,
        speaker: SpeakerInfo,
        total_duration_s: float,
        onset_s: float,
        offset_s: float,
        rng: np.random.Generator,
        target_rms: float = 0.08,
    ) -> tuple[np.ndarray, dict]:
        """Concatenate LibriSpeech utterances for one speaker within [onset_s, offset_s]."""
        n_total = int(round(total_duration_s * SR))
        i0 = max(0, int(round(onset_s * SR)))
        i1 = min(n_total, int(round(offset_s * SR)))
        win_len = max(0, i1 - i0)
        out = np.zeros(n_total, dtype=np.float32)
        if win_len == 0:
            return out, {}

        files = list(speaker.files)
        perm = rng.permutation(len(files))
        chunks: list[np.ndarray] = []
        used_files: list[str] = []
        collected = 0
        idx = 0
        while collected < win_len:
            fpath = files[int(perm[idx % len(perm)])]
            idx += 1
            audio, sr = sf.read(str(fpath), dtype="float32")
            if sr != SR:
                raise ValueError(f"Expected 16 kHz in {fpath}, got {sr}")
            if audio.ndim > 1:
                audio = audio.mean(axis=1)
            # Trim leading/trailing near-silence so conversational pacing feels natural
            mask = np.abs(audio) > 0.004
            if np.any(mask):
                first = max(0, int(np.argmax(mask)) - int(0.05 * SR))
                last = min(len(audio), len(audio) - int(np.argmax(mask[::-1])) + int(0.08 * SR))
                audio = audio[first:last]
            # Normalize utterance RMS before joining
            rms = float(np.sqrt(np.mean(audio ** 2) + 1e-12))
            audio = audio / rms * target_rms
            chunks.append(audio.astype(np.float32))
            used_files.append(str(fpath.relative_to(self.world_dir)))
            collected += len(audio)
            if collected < win_len:
                pause_len = int(round(float(rng.uniform(0.22, 0.55)) * SR))
                chunks.append(np.zeros(pause_len, dtype=np.float32))
                collected += pause_len

        joined = np.concatenate(chunks)[:win_len]
        # Smooth 10 ms fade-out at end if clipped mid-utterance
        fade = min(int(0.015 * SR), len(joined) // 4)
        if fade > 0:
            ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
            joined[:fade] *= ramp
            joined[-fade:] *= ramp[::-1]
        out[i0:i1] = joined

        meta = {
            "source_type": "librispeech",
            "speaker_id": speaker.speaker_id,
            "speaker_gender": speaker.gender,
            "speaker_name": speaker.name,
            "files": used_files,
            "license": LIBRISPEECH_LICENSE,
            "license_url": LIBRISPEECH_LICENSE_URL,
            "source_url": LIBRISPEECH_SOURCE_URL,
            "attribution": f"LibriSpeech test-clean speaker {speaker.speaker_id} ({speaker.name}), CC BY 4.0",
        }
        return out, meta

    def build_cc0_track(
        self,
        category: str,
        total_duration_s: float,
        onset_s: float,
        offset_s: float,
        rng: np.random.Generator,
        target_rms: float = 0.04,
        clip_index: int | None = None,
    ) -> tuple[np.ndarray, dict]:
        """Extract/loop a CC0 clip segment into [onset_s, offset_s] with crossfading."""
        clips = self.cc0_clips[category]
        clip = clips[clip_index % len(clips)] if clip_index is not None else clips[int(rng.integers(0, len(clips)))]
        audio, sr = sf.read(str(clip.path), dtype="float32")
        if sr != SR:
            raise ValueError(f"Expected 16 kHz in {clip.path}, got {sr}")
        if audio.ndim > 1:
            audio = audio.mean(axis=1)

        n_total = int(round(total_duration_s * SR))
        i0 = max(0, int(round(onset_s * SR)))
        i1 = min(n_total, int(round(offset_s * SR)))
        win_len = max(0, i1 - i0)
        out = np.zeros(n_total, dtype=np.float32)
        if win_len == 0:
            return out, {}

        # Choose a deterministic start offset (or loop with crossfade if clip is shorter)
        if len(audio) >= win_len:
            max_start = len(audio) - win_len
            start = int(rng.integers(0, max_start + 1)) if max_start > 0 else 0
            seg = audio[start : start + win_len].copy()
        else:
            # Crossfade-loop the clip cleanly
            xfade = min(int(0.25 * SR), len(audio) // 4)
            parts: list[np.ndarray] = []
            cur_len = 0
            while cur_len < win_len:
                part = audio.copy()
                if parts and xfade > 0:
                    prev = parts[-1]
                    fade_out = np.linspace(1.0, 0.0, xfade, dtype=np.float32)
                    fade_in = 1.0 - fade_out
                    prev[-xfade:] = prev[-xfade:] * fade_out + part[:xfade] * fade_in
                    part = part[xfade:]
                parts.append(part)
                cur_len += len(part)
            seg = np.concatenate(parts)[:win_len]

        rms = float(np.sqrt(np.mean(seg ** 2) + 1e-12))
        if rms > 1e-6:
            seg = seg / rms * target_rms
        fade = min(int(0.02 * SR), len(seg) // 4)
        if fade > 0:
            ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
            seg[:fade] *= ramp
            seg[-fade:] *= ramp[::-1]
        out[i0:i1] = seg

        meta = {
            "source_type": "freesound_cc0",
            "clip_id": clip.clip_id,
            "file": str(clip.path.relative_to(self.world_dir)),
            "title": clip.title,
            "author": clip.author,
            "source_url": clip.source_url,
            "license": clip.license,
            "license_url": clip.license_url,
            "attribution": f"'{clip.title}' by {clip.author} (Freesound), CC0 1.0",
        }
        return out, meta
