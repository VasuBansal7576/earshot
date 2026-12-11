"""Score QNX bridge captures with HASPI v2, CEC2 convention.

Usage:
    python score_qnx.py                       # batch: bridge/out/haspi/<scene>/<condition>/
    python score_qnx.py --smoke DIR:PROFILE ... # dev check on bridge/out/real-* (no meta.json)

Batch layout (written by the bridge run; checked against the real meta.json files):
    bridge/out/haspi/<scene>/<condition>/{in.wav,out.wav,meta.json,...}
    scene   = "scene_0000_cafe" ... "scene_0029_*" (eval, 6 s) or "cafe" ... "talk_with_friend" (demo, 30 s)
    condition = "ai_<fit>" (Earshot, AI on) or "raw_<fit>" (ladder forced RAW, AI off)
    meta.json: "scene_path", "fit", "ai_enabled", "latency_samples" (delay used), "ladder_step_histogram",
    "safety_episodes", "trace_complete". bridge/out/haspi/_calibration/ is skipped.

What is scored, per eval scene and per demo scene:
  * earshot       QNX output with fitting + AI (eval: fit=moderate; demo: fit = each profile)
  * fitted_raw    QNX output, same fitting, ladder forced to RAW (no AI)           [eval only]
  * unaided       the scene mix, no processing (scored with the moderate audiogram)  [eval only]

CEC2 convention (same as score.py / eval_scene.py; nothing here changes it):
  * REF is the anechoic dry target stem (scene.json "target_dry_stem").
  * PROC is the signal delivered to the ear (QNX output). Never MSBG output.
  * The listener audiogram goes inside HASPI (haspi_v2_be, better ear).
  * 65 dB SPL speech, 120 dB SPL = RMS 1.0 (common.py). The gain that sets REF to 65 dB SPL
    is applied to REF and PROC together.
  * Seed = md5(scene_id) % 1e8, the same for every condition of a scene (paired design).

Two alignments are reported for every capture:
  * meta:  PROC is shifted by the measured delay in meta.json before scoring (primary, "haspi").
  * own:   PROC is not shifted; HASPI's own input_align (clarity/evaluator/haspi/eb.py) is the only
           alignment ("haspi_own_alignment").
  * xcorr_lag_samples is a waveform cross-correlation diagnostic (±0.5 s window), not HASPI's exact
    internal estimate. It is reported so the delay in meta.json can be checked.

Outputs (hearing/out/qnx/): scores.csv, summary.json, haspi_cache.json.
HASPI is slow (about 43 s per 60 s binaural call), so calls run in a process pool and each result is
cached by file identity. Re-runs score only new or changed captures.
"""

from __future__ import annotations

import os

# One BLAS/OpenMP thread per worker; the pool provides the parallelism.
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse
import csv
import hashlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import correlate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import common  # noqa: E402
import score  # noqa: E402

HASPI_DIR = ROOT / "bridge" / "out" / "haspi"
WORLD_OUT = ROOT / "world" / "out"
EVAL_ROOT = WORLD_OUT / "eval"
OUT_DIR = HERE / "out" / "qnx"
DEMO_SCENES = ["cafe", "street", "kitchen", "park", "home_alone", "talk_with_friend"]
SR = common.HASPI_SR  # 16 kHz
EXPECTED_SECONDS = 60.0
BOOT_N = 10000
BOOT_SEED = 0
PROFILE_UNAIDED = "moderate"  # eval scenes are fitted at moderate; unaided is scored with that listener
XCORR_MAX_LAG = 8000  # ±0.5 s at 16 kHz
XCORR_WIN = 5 * SR
ALIGN_TOL = 1e-3  # HASPI-score difference treated as "differs" in the alignment check


# ----------------------------------------------------------------------------- helpers


def rel(p) -> str:
    """Repo-relative path for display and CSV, or the absolute path if outside the repo."""
    p = Path(p)
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def cec2_seed(scene_id: str) -> int:
    return int(hashlib.md5(scene_id.encode("utf-8")).hexdigest(), 16) % 10**8


def tile_to(x: np.ndarray, n: int) -> np.ndarray:
    """Repeat x (the scene loops, as the bridge does) and cut to n samples."""
    reps = int(np.ceil(n / len(x)))
    return np.tile(x, (reps, 1))[:n]


def shift_pair(ref: np.ndarray, proc: np.ndarray, delay: int) -> tuple[np.ndarray, np.ndarray]:
    """Align PROC to REF. delay > 0 means PROC is late by `delay` samples (QNX latency)."""
    if delay == 0:
        return ref, proc
    n = min(len(ref), len(proc))
    if delay > 0:
        return ref[: n - delay], proc[delay:n]
    return ref[-delay:n], proc[: n + delay]


def xcorr_lag(ref: np.ndarray, proc: np.ndarray) -> int | None:
    """Samples by which PROC lags REF (positive = late). Diagnostic only.

    Uses ref[MAX:MAX+WIN] against proc[0:WIN+2*MAX] on the left channel, so the search is ±MAX.
    Returns None if either signal is too short for the window.
    """
    if len(ref) < XCORR_MAX_LAG + XCORR_WIN or len(proc) < XCORR_WIN + 2 * XCORR_MAX_LAG:
        return None
    a = ref[XCORR_MAX_LAG : XCORR_MAX_LAG + XCORR_WIN, 0]
    b = proc[: XCORR_WIN + 2 * XCORR_MAX_LAG, 0]
    a = a - a.mean()
    b = b - b.mean()
    c = correlate(b, a, mode="valid", method="fft")
    return int(np.argmax(c) - XCORR_MAX_LAG)


def bootstrap_ci(values: np.ndarray, n_boot: int = BOOT_N, seed: int = BOOT_SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(values), size=(n_boot, len(values)))
    means = values[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def bootstrap_ci_median(values: np.ndarray, n_boot: int = BOOT_N, seed: int = BOOT_SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed + 1)
    idx = rng.integers(0, len(values), size=(n_boot, len(values)))
    meds = np.median(values[idx], axis=1)
    lo, hi = np.percentile(meds, [2.5, 97.5])
    return float(lo), float(hi)


# ----------------------------------------------------------------------------- scenes


def resolve_scene_dir(ref: str | Path | None, fallback_name: str | None = None) -> Path | None:
    """Find a world scene folder from a meta.json path or from the capture folder name."""
    candidates = []
    if ref:
        p = Path(ref)
        candidates.append(p if p.is_absolute() else ROOT / p)
        if candidates[-1].is_file():
            candidates.append(candidates[-1].parent)
    if fallback_name:
        candidates += [EVAL_ROOT / fallback_name, WORLD_OUT / fallback_name]
    for c in candidates:
        if c.is_dir() and (c / "scene.json").exists():
            return c.resolve()
    return None


def scene_set(scene_dir: Path) -> str:
    return "eval" if scene_dir.resolve().parent == EVAL_ROOT.resolve() else "demo"


def load_scene(scene_dir: Path) -> dict:
    scene = json.loads((scene_dir / "scene.json").read_text(encoding="utf-8"))
    dry, dsr = common.read_audio(scene_dir / scene["target_dry_stem"])
    mix, msr = common.read_audio(scene_dir / scene["mix_file"])
    assert dsr == SR and msr == SR, f"{scene_dir}: expected 16 kHz stems"
    return {
        "scene_id": scene["scene_id"],
        "dir": str(scene_dir),
        "set": scene_set(scene_dir),
        "dry": dry,
        "mix": mix,
        "mix_path": str(scene_dir / scene["mix_file"]),
        "dry_path": str(scene_dir / scene["target_dry_stem"]),
    }


def identify_scene_by_input(in_wav: Path, n: int) -> Path | None:
    """Return the world scene whose tiled mix equals in_wav (the bridge input), or None."""
    x, _ = common.read_audio(in_wav)
    x = x[:n]
    candidates = [WORLD_OUT / s for s in DEMO_SCENES] + sorted(p for p in EVAL_ROOT.iterdir() if p.is_dir())
    for cand in candidates:
        if not (cand / "scene.json").exists():
            continue
        mix, _ = common.read_audio(cand / json.loads((cand / "scene.json").read_text())["mix_file"])
        if float(np.max(np.abs(tile_to(mix, len(x)) - x))) < 1e-6:
            return cand
    return None


# ----------------------------------------------------------------------------- meta.json


def _first_key(d: dict, names: list[str]):
    for k in names:
        if k in d and d[k] is not None:
            return k, d[k]
    return None, None


def delay_from_meta(meta: dict) -> tuple[int | None, str]:
    """Measured QNX delay in samples at 16 kHz. Real meta.json: latency_samples (= 64 engine + 110 FIR)."""
    key, val = _first_key(meta, ["latency_samples", "delay_samples", "measured_delay_samples"])
    if key:
        return int(round(float(val))), key
    key, val = _first_key(meta, ["delay_ms", "measured_delay_ms"])
    if key:
        return int(round(float(val) * SR / 1000.0)), key
    key, val = _first_key(meta, ["delay_s", "measured_delay_s"])
    if key:
        return int(round(float(val) * SR)), key
    return None, ""


def ladder_fraction(meta: dict, steps: set[str]) -> float | None:
    """Fraction of ladder steps (per meta.json's ladder_step_histogram) whose name is in `steps`."""
    _, hist = _first_key(meta, ["ladder_histogram", "ladder_step_histogram", "ladder_steps"])
    if hist is None:
        return None
    if isinstance(hist, dict):
        total = sum(float(v) for v in hist.values())
        part = sum(float(v) for k, v in hist.items() if str(k).upper() in steps)
    else:
        total = float(len(hist))
        part = float(sum(1 for s in hist if str(s).upper() in steps))
    return part / total if total else None


def ladder_raw_fraction(meta: dict) -> float | None:
    return ladder_fraction(meta, {"RAW", "0", "STEP0"})


def ladder_big_share(meta: dict) -> float | None:
    return ladder_fraction(meta, {"BIG"})


SKIPPED: list[dict] = []  # captures excluded by exclude_from_haspi or midstream host repeats


def is_forced_raw(meta: dict, cond_name: str) -> bool:
    if "raw" in cond_name.lower():
        return True
    for k in ("ladder_forced", "forced_ladder", "forced_step", "forced_raw"):
        v = meta.get(k)
        if v is True or (isinstance(v, str) and v.upper() == "RAW"):
            return True
    return False


def safety_episodes(meta: dict) -> int | None:
    _, v = _first_key(meta, ["safety_episodes", "safety_episode_count"])
    if v is None:
        return None
    return len(v) if isinstance(v, list) else int(v)


# ----------------------------------------------------------------------------- scoring jobs


def _score_capture_job(job: dict) -> dict:
    """Worker: HASPI for one capture, one profile, one alignment variant."""
    out, sr_out = common.read_audio(job["out_path"])
    assert sr_out == SR, "bridge output must be 16 kHz"
    n = len(out)
    ref = tile_to(common.read_audio(job["dry_path"])[0], n)
    if job["variant"] == "meta":
        ref_a, proc_a = shift_pair(ref, out, job["delay"])
    else:
        ref_a, proc_a = ref, out
    res = score.haspi_cec2(ref_a, SR, proc_a, SR, job["profile"], "be", job["seed"])
    return {"key": job["key"], "haspi_be": res["haspi_be"], "n_samples": len(ref_a)}


def _score_unaided_job(job: dict) -> dict:
    mix = common.read_audio(job["mix_path"])[0]
    dry = common.read_audio(job["dry_path"])[0]
    n = job["n"]
    res = score.haspi_cec2(tile_to(dry, n), SR, tile_to(mix, n), SR, job["profile"], "be", job["seed"])
    return {"key": job["key"], "haspi_be": res["haspi_be"], "n_samples": n}


def _cache_key(*parts) -> str:
    return "|".join(str(p) for p in parts)


def _file_id(path: Path) -> str:
    st = path.stat()
    return f"{path}:{st.st_size}:{st.st_mtime_ns}"


class Cache:
    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(path.read_text()) if path.exists() else {}

    def get(self, key: str):
        return self.data.get(key)

    def put(self, key: str, value: float):
        self.data[key] = value

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1))
        tmp.replace(self.path)


# ----------------------------------------------------------------------------- discovery


def discover_captures(haspi_dir: Path, smoke: list[tuple[Path, str]] | None = None) -> tuple[list[dict], list[str]]:
    """Return (captures, notes). Captures are complete only when meta.json and out.wav exist.
    Captures excluded by exclude_from_haspi or midstream host repeats are listed in SKIPPED."""
    captures, notes = [], []
    SKIPPED.clear()
    if smoke is not None:
        for cdir, profile in smoke:
            out_path = cdir / "out.wav"
            in_path = cdir / "in.wav"
            scene_dir = identify_scene_by_input(in_path, int(EXPECTED_SECONDS * SR))
            if scene_dir is None:
                notes.append(f"smoke {cdir}: input did not match any world mix")
                continue
            captures.append(
                {
                    "capture_dir": str(cdir),
                    "scene_dir": scene_dir,
                    "cond_name": "smoke_" + cdir.name,
                    "condition": "smoke",
                    "fit": profile,
                    "profile": profile,
                    "ai": None,
                    "meta": {},
                    "out_path": out_path,
                    "in_path": in_path,
                    "delay_override": None,  # no meta: delay estimated by xcorr
                }
            )
        return captures, notes

    if not haspi_dir.exists():
        return [], [f"{haspi_dir} does not exist yet"]
    # Capture list comes ONLY from score_index.json (the 78 canonical eligible metas). No directory glob:
    # superseded attempts and calibration probes sit in the same tree and must not be scored.
    index_path = haspi_dir / "score_index.json"
    if not index_path.exists():
        return [], [f"{index_path} missing; refusing to glob the directory"]
    index_cdirs = [Path(p).parent for p in json.loads(index_path.read_text(encoding="utf-8"))]
    notes.append(f"index: {len(index_cdirs)} canonical metas from {rel(index_path)}")
    for scene_folder in sorted({c.parent for c in index_cdirs}):
        if scene_folder.name.startswith("_"):
            notes.append(f"{rel(scene_folder)}: calibration folder, not a scene (not scored)")
            continue
        for cdir in sorted(c for c in index_cdirs if c.parent == scene_folder):
            meta_path = cdir / "meta.json"
            out_path = cdir / "out.wav"
            in_path = cdir / "in.wav"
            if not out_path.exists():
                notes.append(f"{rel(cdir)}: no out.wav")
                continue
            if not meta_path.exists():
                notes.append(f"{rel(cdir)}: out.wav present, meta.json missing (not scored)")
                continue
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("calibration"):
                notes.append(f"{rel(cdir)}: calibration run (not scored)")
                continue
            if meta.get("trace_complete") is False:
                notes.append(f"{rel(cdir)}: trace incomplete (not scored)")
                continue
            skip_reasons = []
            if meta.get("exclude_from_haspi") is True:
                skip_reasons.append("exclude_from_haspi=true")
            _, mid = _first_key(meta, ["midstream_host_repeat_count", "host_repeat_before_end_count"])
            if mid not in (None, 0):
                skip_reasons.append(f"midstream host_repeat count={mid}")
            if skip_reasons:
                SKIPPED.append(
                    {
                        "capture_dir": rel(cdir),
                        "scene_folder": scene_folder.name,
                        "condition": cdir.name,
                        "reasons": skip_reasons,
                        "exclude_reason_from_meta": meta.get("exclude_reason", ""),
                    }
                )
                notes.append(f"{rel(cdir)}: skipped ({'; '.join(skip_reasons)})")
                continue
            # scene_path (the mix file) is the authoritative pointer; "scene" is a short name
            scene_dir = resolve_scene_dir(meta.get("scene_path"), None) or resolve_scene_dir(
                meta.get("scene"), scene_folder.name
            )
            if scene_dir is None:
                notes.append(f"{rel(cdir)}: cannot resolve scene folder (not scored)")
                continue
            profile = meta.get("fit") or meta.get("profile_fit")
            if profile not in ("mild", "moderate", "sloping_hf"):
                notes.append(f"{rel(cdir)}: unknown fit {profile!r} (not scored)")
                continue
            ai_flag = meta.get("ai_enabled")
            ai_on = bool(ai_flag) if isinstance(ai_flag, bool) else not is_forced_raw(meta, cdir.name)
            captures.append(
                {
                    "capture_dir": str(cdir),
                    "scene_dir": scene_dir,
                    "cond_name": cdir.name,  # e.g. ai_moderate / raw_moderate
                    "condition": "earshot" if ai_on else "fitted_raw",
                    "fit": profile,
                    "profile": profile,
                    "ai": ai_on,
                    "meta": meta,
                    "out_path": out_path,
                    "in_path": in_path,
                    "delay_override": None,
                }
            )
    return captures, notes


# ----------------------------------------------------------------------------- main scoring


def build_rows(captures: list[dict], scene_cache: dict, cache: Cache, workers: int) -> tuple[list[dict], dict]:
    rows: list[dict] = []
    pending: dict[str, dict] = {}  # cache key -> job
    pending_meta: list[tuple[dict, str, str, str]] = []  # (row, key_meta, key_own, ...)
    results: dict[str, float] = {}

    prepared = []
    for cap in captures:
        out, sr = common.read_audio(cap["out_path"])
        n = len(out)
        skey = str(cap["scene_dir"])
        if skey not in scene_cache:
            scene_cache[skey] = load_scene(cap["scene_dir"])
        scene = scene_cache[skey]
        delay, delay_key = (None, "")
        if cap["meta"]:
            delay, delay_key = delay_from_meta(cap["meta"])
        xc = None
        if cap["in_path"].exists():
            in_x = common.read_audio(cap["in_path"])[0]
            mix_diff = float(np.max(np.abs(tile_to(scene["mix"], len(in_x)) - in_x)))
            ref_full = tile_to(scene["dry"], n)
        else:
            mix_diff = None
            ref_full = tile_to(scene["dry"], n)
        xc = xcorr_lag(ref_full, out)
        if delay is None:
            if xc is None:
                raise ValueError(f"{cap['capture_dir']}: no meta delay and capture too short for xcorr")
            delay, delay_key = xc, "xcorr_fallback"
        prepared.append((cap, scene, n, delay, delay_key, xc, mix_diff))

    for cap, scene, n, delay, delay_key, xc, mix_diff in prepared:
        seed = cec2_seed(scene["scene_id"])
        base = {
            "scene_id": scene["scene_id"],
            "set": scene["set"],
            "condition": cap["condition"],
            "profile": cap["profile"],
            "fit": cap["fit"],
            "ai": "" if cap["ai"] is None else ("on" if cap["ai"] else "off"),
            "capture_dir": rel(cap["capture_dir"]),
            "seconds": round(n / SR, 3),
            "delay_meta_samples": delay if delay_key not in ("", "xcorr_fallback") else "",
            "delay_used_samples": delay,
            "delay_source": delay_key,
            "xcorr_lag_samples": xc,
            "in_vs_scene_mix_max_abs": "" if mix_diff is None else f"{mix_diff:.3e}",
            "ladder_raw_fraction": "",
            "safety_episodes": "",
            "status": "ok",
        }
        if cap["meta"]:
            base["trace_complete"] = cap["meta"].get("trace_complete", "")
            raw_frac = ladder_raw_fraction(cap["meta"])
            base["ladder_raw_fraction"] = "" if raw_frac is None else round(raw_frac, 6)
            big = ladder_big_share(cap["meta"])
            base["ladder_big_share"] = "" if big is None else round(big, 6)
            se = safety_episodes(cap["meta"])
            base["safety_episodes"] = "" if se is None else se
        fp = _file_id(cap["out_path"])
        key_meta = _cache_key("cap", "meta", fp, cap["profile"], delay, seed, n)
        key_own = _cache_key("cap", "own", fp, cap["profile"], 0, seed, n)
        for key, variant in ((key_meta, "meta"), (key_own, "own")):
            if cache.get(key) is None and key not in pending:
                pending[key] = {
                    "kind": "capture", "key": key, "variant": variant, "out_path": str(cap["out_path"]),
                    "dry_path": scene["dry_path"], "profile": cap["profile"], "seed": seed, "delay": delay,
                }
        rows.append({"base": base, "key_meta": key_meta, "key_own": key_own})

    # unaided: one per eval scene, at the same length as that scene's captures (real eval captures
    # are one pass of the 6 s scene; the Earshot capture's length wins if the two differ)
    unaided_rows = []
    eval_len: dict[str, int] = {}
    eval_obj: dict[str, dict] = {}
    for cap, scene, n_cap, *_ in prepared:
        if scene["set"] != "eval":
            continue
        if cap["condition"] == "earshot" or scene["scene_id"] not in eval_len:
            if scene["scene_id"] in eval_len and eval_len[scene["scene_id"]] != n_cap:
                raise ValueError(f"{scene['scene_id']}: capture lengths differ between conditions")
            eval_len[scene["scene_id"]] = n_cap
            eval_obj[scene["scene_id"]] = scene
    for sid in sorted(eval_len):
        scene = eval_obj[sid]
        n = eval_len[sid]
        key = _cache_key("unaided", scene["mix_path"], PROFILE_UNAIDED, cec2_seed(sid), n)
        if cache.get(key) is None and key not in pending:
            pending[key] = {
                "kind": "unaided", "key": key, "mix_path": scene["mix_path"], "dry_path": scene["dry_path"],
                "profile": PROFILE_UNAIDED, "seed": cec2_seed(sid), "n": n,
            }
        unaided_rows.append(
            {
                "scene_id": sid, "set": "eval", "condition": "unaided", "profile": PROFILE_UNAIDED,
                "fit": "", "ai": "off", "capture_dir": "", "seconds": round(n / SR, 3),
                "delay_meta_samples": 0, "delay_used_samples": 0, "delay_source": "none (no processing)",
                "xcorr_lag_samples": "", "in_vs_scene_mix_max_abs": "", "ladder_raw_fraction": "",
                "safety_episodes": "", "status": "ok", "key": key,
            }
        )

    # run pending jobs in a pool
    t0 = time.time()
    jobs = list(pending.values())
    if jobs:
        print(f"[score] {len(jobs)} HASPI calls to run (cache hits skipped), workers={workers}", flush=True)
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futs = {}
            for job in jobs:
                fn = _score_unaided_job if job["kind"] == "unaided" else _score_capture_job
                futs[pool.submit(fn, job)] = job["key"]
            done = 0
            for fut in as_completed(futs):
                r = fut.result()
                cache.put(r["key"], r["haspi_be"])
                done += 1
                if done % 10 == 0 or done == len(jobs):
                    cache.save()
                    print(f"[score] {done}/{len(jobs)} done ({time.time() - t0:.0f} s)", flush=True)
        cache.save()

    out_rows = []
    for r in rows:
        b = dict(r["base"])
        b["haspi"] = cache.get(r["key_meta"])
        b["haspi_own_alignment"] = cache.get(r["key_own"])
        b["alignment_used"] = (
            f"meta:{b['delay_used_samples']:+d} samples ({b['delay_source']})"
            if b["delay_source"] not in ("xcorr_fallback",)
            else f"xcorr:{b['delay_used_samples']:+d} samples (no meta)"
        )
        out_rows.append(b)
    for u in unaided_rows:
        b = dict(u)
        key = b.pop("key")
        b["haspi"] = cache.get(key)
        b["haspi_own_alignment"] = b["haspi"]
        b["alignment_used"] = "none (unaided: no processing)"
        out_rows.append(b)

    info = {"calls_run": len(jobs), "elapsed_s": round(time.time() - t0, 1)}
    return out_rows, info


CSV_FIELDS = [
    "scene_id", "set", "condition", "profile", "fit", "ai", "haspi", "alignment_used",
    "haspi_own_alignment", "delay_meta_samples", "delay_used_samples", "delay_source", "xcorr_lag_samples",
    "ladder_raw_fraction", "ladder_big_share", "safety_episodes", "seconds", "in_vs_scene_mix_max_abs",
    "trace_complete",
    "capture_dir", "status",
]


def write_csv(rows: list[dict], path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fp:
        w = csv.DictWriter(fp, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in sorted(rows, key=lambda r: (r["set"], r["scene_id"], r["condition"], r["profile"])):
            w.writerow(r)


# ----------------------------------------------------------------------------- summary


def summarise(rows: list[dict]) -> dict:
    def vals(filter_fn, col="haspi"):
        out = {}
        for r in rows:
            if filter_fn(r) and r.get(col) not in (None, ""):
                out[r["scene_id"]] = float(r[col])
        return out

    groups = []
    keys = sorted({(r["set"], r["condition"], r["profile"]) for r in rows})
    for s, c, p in keys:
        d = vals(lambda r, s=s, c=c, p=p: r["set"] == s and r["condition"] == c and r["profile"] == p)
        if not d:
            continue
        v = np.array(list(d.values()))
        sel = [r for r in rows if r["set"] == s and r["condition"] == c and r["profile"] == p]
        bigs = [float(r["ladder_big_share"]) for r in sel if r.get("ladder_big_share") not in ("", None)]
        raws = [float(r["ladder_raw_fraction"]) for r in sel if r.get("ladder_raw_fraction") not in ("", None)]
        groups.append(
            {
                "set": s, "condition": c, "profile": p, "n": int(len(v)),
                "mean_ladder_big_share": float(np.mean(bigs)) if bigs else None,
                "mean_ladder_raw_fraction": float(np.mean(raws)) if raws else None,
                "mean": float(v.mean()), "median": float(np.median(v)),
                "min": float(v.min()), "max": float(v.max()),
                "ci95_mean": list(bootstrap_ci(v)),
                "ci95_median": list(bootstrap_ci_median(v)),
                "scenes": sorted(d),
            }
        )

    paired = []
    eval_moderate = lambda r: r["set"] == "eval" and r["profile"] == PROFILE_UNAIDED  # noqa: E731
    for lhs, other in (("earshot", "fitted_raw"), ("earshot", "unaided"), ("fitted_raw", "unaided")):
        a = vals(lambda r, l=lhs: eval_moderate(r) and r["condition"] == l)
        b = vals(lambda r, o=other: eval_moderate(r) and r["condition"] == o)
        common_ids = sorted(set(a) & set(b))
        if not common_ids:
            continue
        diff = np.array([a[s] - b[s] for s in common_ids])
        paired.append(
            {
                "set": "eval", "comparison": f"{lhs} - {other}", "profile": PROFILE_UNAIDED,
                "n": int(len(diff)), "mean_diff": float(diff.mean()), "median_diff": float(np.median(diff)),
                "ci95_mean_diff": list(bootstrap_ci(diff)),
                "n_earshot_worse": int(np.sum(diff < 0)), "n_earshot_better": int(np.sum(diff > 0)),
                "n_tie": int(np.sum(diff == 0)),
                "worse_scenes": [s for s, dv in zip(common_ids, diff) if dv < 0],
            }
        )

    # alignment check: meta-shift vs HASPI's own alignment (captures only)
    cap = [r for r in rows if r["condition"] in ("earshot", "fitted_raw", "smoke") and r.get("haspi") not in ("", None)]
    if cap:
        dd = np.array([float(r["haspi"]) - float(r["haspi_own_alignment"]) for r in cap])
        align = {
            "n": int(len(dd)),
            "n_differ_gt_tol": int(np.sum(np.abs(dd) > ALIGN_TOL)),
            "tol": ALIGN_TOL,
            "mean_meta_minus_own": float(dd.mean()),
            "max_abs_meta_minus_own": float(np.max(np.abs(dd))),
        }
    else:
        align = {"n": 0}
    return {"groups": groups, "paired": paired, "alignment_check": align}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--haspi-dir", type=Path, default=HASPI_DIR)
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--smoke", nargs="*", default=None, help="DIR:PROFILE pairs for a dev check (no meta.json)")
    args = ap.parse_args()

    smoke = None
    if args.smoke is not None:
        smoke = []
        for spec in args.smoke:
            d, p = spec.rsplit(":", 1)
            smoke.append((ROOT / d if not Path(d).is_absolute() else Path(d), p))

    captures, notes = discover_captures(args.haspi_dir, smoke)
    for note in notes:
        print(f"[discover] {note}")
    print(f"[discover] {len(captures)} captures to score")

    out_dir = args.out if smoke is None else args.out / "smoke"
    cache = Cache(out_dir / "haspi_cache.json")
    scene_cache: dict = {}

    rows, info = build_rows(captures, scene_cache, cache, args.workers)
    write_csv(rows, out_dir / "scores.csv")
    summary = summarise(rows)
    summary["skipped"] = list(SKIPPED)  # captures excluded by exclude_from_haspi / midstream host repeats
    summary["meta"] = {
        "convention": "cec2",
        "metric": "HASPI v2 better-ear (haspi_v2_be), CEC2 convention; reference = anechoic dry target stem",
        "listener": "audiogram inside HASPI; fit profile for captures, moderate for unaided",
        "bootstrap": {"n_resamples": BOOT_N, "seed": BOOT_SEED, "ci": 0.95, "method": "percentile"},
        "captures_scored": len(captures),
        "captures_skipped": len(SKIPPED),
        "host_contention_suspected_by_condition": {
            c: sum(1 for x in captures if x["cond_name"].startswith(c) and x["meta"].get("host_contention_suspected"))
            for c in ("ai_mild", "ai_moderate", "ai_sloping_hf", "raw_moderate")
        },
        "notes": notes,
        **info,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[done] wrote {out_dir / 'scores.csv'} and {out_dir / 'summary.json'}")


if __name__ == "__main__":
    main()
