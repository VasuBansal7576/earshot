#!/usr/bin/env python3
"""Verify capture provenance and write a handoff manifest. Does not calculate HASPI."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'bridge/out/haspi'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    paths=[Path(p) for p in json.loads((DEST/'index.json').read_text())]
    assert len(paths)==78 and len(set(paths))==78
    groups=defaultdict(list)
    for path in paths:
        m=json.loads(path.read_text());folder=path.parent
        assert m['trace_complete'] and m['trace_lost_delta']==0 and not m['playback_enabled']
        assert sum(m['ladder_step_histogram'].values())==m['output_frames']//96
        assert m['latency_samples']==174
        for name in ['in.wav','out.wav']:
            assert digest(folder/name)==m['sha256'][name]
        m['source_sha256']=digest(Path(m['scene_path']))
        m['sha256']['trace.jsonl']=digest(folder/'trace.jsonl')
        trace=[json.loads(line) for line in (folder/'trace.jsonl').read_text().splitlines()]
        m['host_repeat_sequences']=[r['seq'] for r in trace if r['host_repeat']]
        m['host_repeat_before_end_count']=sum(seq < m['output_frames']//96-1 for seq in m['host_repeat_sequences'])
        m['minimum_output_processing_slack_ms']=min(r['slack_ms'] for r in trace)
        m['negative_output_processing_slack_records']=sum(r['slack_ms']<0 for r in trace)
        m['state_reset_policy']='New source sequence resets AI neural/AGC and safety states. Output flushes three zero blocks through FIR/delay into scratch. Compressor envelopes and gain slew state persist across captures; full stack is not restarted between scenes.'
        m['alignment_note']='WAV sample zero is source packet sample zero. No leading transport silence is inserted; no startup or tail samples are removed or appended. For fitted references, align by 174 samples (10.875ms): raw/model64 +221-tap linear-phase FIR110. FIR support and compressor mean this is a group delay, not a pure shifted copy.'
        m['latency_measurement']['method']=('Separate source-indexed stereo impulse peak through this running fitted RAW path.' if not m['ai_enabled'] else 'Separate source-indexed stereo impulse calibration, transferred to the same-fit AI path using the independently verified 64-sample engine contract; not fresh impulse measurement or cross-correlation on each separated speech scene.')
        m['raw_reference_note']='RAW ladder bypasses speech/rest mixer attenuation while retaining identical hearing-loss fit, compressor, safety and ceiling.' if not m['ai_enabled'] else None
        m.setdefault('build_manifest',str(DEST/'build-manifest.json'))
        path.write_text(json.dumps(m,indent=2)+'\n')
        groups[m['condition']].append(m)
    result={}
    for condition,items in sorted(groups.items()):
        hist=Counter()
        for m in items:hist.update(m['ladder_step_histogram'])
        result[condition]=dict(captures=len(items),seconds=sum(m['output_frames']/16000 for m in items),
            eligible_for_haspi=sum(not m.get('exclude_from_haspi',False) for m in items),
            excluded_from_haspi=sum(m.get('exclude_from_haspi',False) for m in items),
            ladder_step_histogram=dict(hist),safety_episodes=sum(m['safety_episode_count'] for m in items),
            near_silent_count=sum(m['near_silent_count'] for m in items),
            post_startup_near_silent_count=sum(m['post_startup_near_silent_count'] for m in items),
            exact_zero_output_blocks=sum(m['exact_zero_output_blocks'] for m in items),
            host_repeat_ticks=sum(m['host_repeat_ticks'] for m in items),latency_samples=174,
            playback_enabled=False)
    assert {k:v['captures'] for k,v in result.items()}=={'ai_mild':6,'ai_moderate':36,'ai_sloping_hf':6,'raw_moderate':30}
    (DEST/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    eligible=[str(p) for p in paths if not json.loads(p.read_text()).get('exclude_from_haspi',False)]
    (DEST/'score_index.json').write_text(json.dumps(eligible,indent=2)+'\n')
    lines=['# Shipping QNX hearing-outcome captures','',f'Output root: `{DEST}`. All 78 runs used `--no-play`; no HASPI scoring, held-out detector evaluation, or commits were performed.','',
        'Six original 30-second demos were each captured at mild, moderate and sloping_hf. The first 30 entries of world/out/eval/index.json were each captured for their original six seconds at moderate, once with both real ORT workers and once with both workers/supervisors stopped. The same real shipping pipeline, fitting, safety and limiter remained active. Full batch audio duration: 900 seconds.','',
        'Natural presets: street → street (+3/−24 dB); home_alone → home (+4/−6 dB); cafe, kitchen, park and talk_with_friend → cafe (+6/−20 dB). All eval conditions use cafe. The existing control name sloping selects the requested sloping_hf fit. RAW is a verified ladder path, not the similarly named raw gain preset.','',
        'Each output directory contains out.wav, exact sent in.wav, meta.json, source-sequence trace.jsonl, bridge.log, timing.csv and summary.json. The index.json enumerates the 78 scene metadata files; build-manifest.json pins the deployed shipping build inputs. Meta records source/output hashes, fit, preset, histogram over returned source blocks, safety episodes, near-silent counts and alignment provenance. Repeated host-starvation processing ticks are recorded separately from the returned-block histogram.','',
        'Separate stereo impulse captures measured **174 samples in both ears for every fit**: 64 alignment +110 group delay from the shipping 221-tap FIR. AI captures use this same fixed delay through the verified64-sample model contract; it was not freshly measured by correlating each AI-altered scene. Host transport RTT is separate in timing.csv. No WAVs were normalized, trimmed, padded or resampled. Every sent scene matches its original source samples exactly, and each returned WAV has the same frame count. Calibration artifacts live under _calibration/.','',
        'Correction to older runtime prose: the deployed shipping FIR is221 taps, not129. Older acceptance metadata called its startup boundary128 frames, but its Python diagnostic actually skipped two96-frame blocks (192 frames). The current capture metadata reports192 accurately. Near-silent means input96-frame RMS >−60dBFS with output <−100dBFS; total and counts after the first192 frames are both retained.','',
        'New sequences reset AI/AGC and safety; output flushes three zero blocks into scratch to clear FIR/delay. Compressor envelopes and mixer slew state persist between captures. RAW bypasses the speech/rest mixer while retaining the same fitting/compressor/limiter. Safety episodes are observations, not false-positive labels: demo/eval sources include genuine danger signals.','',
        '| Condition | Captures | Audio seconds | Near-silent total / after startup | Exact-zero blocks | RAW / SMALL / BIG blocks | Safety episodes |',
        '|---|---:|---:|---:|---:|---|---:|']
    for k,v in result.items():
        h=v['ladder_step_histogram']
        lines.append(f"| {k} | {v['captures']} | {v['seconds']:.0f} | {v['near_silent_count']} / {v['post_startup_near_silent_count']} | {v['exact_zero_output_blocks']} | {h['RAW']} / {h['SMALL']} / {h['BIG']} | {v['safety_episodes']} |")
    lines+=['','All timing/fault statements concern this Earshot application in its emulated test setup. These simulated-scene captures do not establish medical, acoustic or subjective hearing benefit.']
    (ROOT/'qnx/HASPI_CAPTURE_REPORT.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
