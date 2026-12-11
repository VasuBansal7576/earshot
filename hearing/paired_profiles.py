"""Pair the 18 full 30-second guest captures with the exact input and same audiogram."""
import csv, json, statistics
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import score_qnx as q

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/evidence/full'

def pair(row):
    scene = row['scene_id']
    base = ROOT / 'world/out' / scene
    capture = ROOT / row['capture_dir']
    meta = json.loads((capture/'meta.json').read_text())
    assert meta['input_sample_exact_to_scene'] and row['trace_complete']=='True'
    result = q._score_unaided_job(dict(key=scene, profile=row['profile'], seed=q.cec2_seed(scene),
        mix_path=base/'mix_binaural.wav', dry_path=base/'stems/target_speech_dry.wav', n=meta['input_frames']))
    return dict(scene=scene,profile=row['profile'],unaided=result['haspi_be'],
                earshot=float(row['haspi']),delta=float(row['haspi'])-result['haspi_be'])

if __name__ == '__main__':
    rows = [r for r in csv.DictReader((ROOT/'hearing/out/qnx/scores.csv').open())
            if r['set']=='demo' and r['condition']=='earshot' and r['status']=='ok']
    assert len(rows)==18
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(3) as pool, (OUT/'profiles.csv').open('w') as f:
        pairs = []
        for item in pool.map(pair,rows):
            if not pairs:
                w = csv.DictWriter(f,lineterminator="\n", fieldnames=list(item))
                w.writeheader()
            w.writerow(item)
            f.flush()
            print(item,flush=True)
            pairs.append(item)
    for profile in sorted(set(r['profile'] for r in pairs)):
        print(profile,statistics.mean(r['delta'] for r in pairs if r['profile']==profile))
    (ROOT/'site/listen/profile-data.js').write_text('window.profilePairs='+json.dumps(pairs,separators=(',',':'))+';\n')
