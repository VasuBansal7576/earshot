"""Build portable listening examples from the scored WAVs and a recorded guest fault.
Run from repo root with hearing/.venv/bin/python. Requires ffmpeg with libmp3lame.
"""
from pathlib import Path
import csv, json, subprocess, re
import numpy as np
import soundfile as sf
import empathy_qnx as emp

root=Path(__file__).resolve().parents[1]
evidence=root/'docs/evidence'
audio=root/'site/audio/room'
audio.mkdir(exist_ok=True)
scenes={}
for row in csv.DictReader((evidence/'scores.csv').open()):
    if row['set']!='eval': continue
    assert row['status']=='ok'
    sid=row['scene_id']
    n=int(sid.split('_')[1])
    s=scenes.setdefault(n,dict(id=n,scene=sid[11:],score={},levels={}))
    s['score'][row['condition']]=float(row['haspi'])
    if row['condition']!='unaided': assert int(row['delay_used_samples'])==174
assert len(scenes)==30
def measure(data,rate):
    r=subprocess.run(['ffmpeg','-hide_banner','-nostats','-f','f32le','-ar',str(rate),'-ac','2','-i','-','-af','ebur128=peak=true','-f','null','-'],input=np.array(data,dtype='<f4').tobytes(),capture_output=True,check=True)
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS',r.stderr.decode())[-1])
def encode(name,x):
    # Only constant gains. No extra compression, gating, or time stretching.
    path=audio/(name+'.mp3')
    assert np.max(abs(x))<.96
    subprocess.run(['ffmpeg','-loglevel','error','-y','-f','f32le','-ar','16000','-ac','2','-i','-','-codec:a','libmp3lame','-b:a','96k',str(path)],input=np.array(x,dtype='<f4').tobytes(),check=True)
    out,sr=sf.read(path)
    assert sr==16000 and len(out)==len(x)
    return measure(out,sr)
def group(i,tracks):
    gains=[10**(-measure(x,16000)/20) for x in tracks]
    level=min(10**(-23/20),.78/max(np.max(abs(x))*g for x,g in zip(tracks,gains)))
    levels=[encode(f'{i}-{j}',x*g*level) for j,(x,g) in enumerate(zip(tracks,gains))]
    assert max(levels)-min(levels)<.6,(i,levels)
    return levels
for n,s in scenes.items():
    d=root/'bridge/out/haspi'/('scene_%04d_%s'%(n,s['scene']))
    def read(p):
        a,sr=sf.read(d/p)
        assert sr==16000 and a.shape==(96000,2)
        return a
    mix=read('ai_moderate/in.wav')
    assert np.array_equal(mix,read('raw_moderate/in.wav'))
    tracks=[mix[:-174],read('ai_moderate/out.wav')[174:],read('raw_moderate/out.wav')[174:]]
    s['levels']['direct']=group(n,tracks)
    if n in (14,8,26):
        gain=emp.common.db_spl_to_rms(emp.common.REF_LEVEL_DB_SPL)/emp.common.rms(mix)
        np.random.seed(42)
        s['levels']['simulation']=group(str(n)+'s',[emp.msbg_fixed_gain(x,16000,gain) for x in tracks])
    print(n,s['levels'],flush=True)
# Third kill in the filmed café run. IDs, ladder, sample peaks and output are from the same recording.
d=root/'video/footage/terminal_kills'
trace=[json.loads(l) for l in (d/'trace-run.jsonl').open()]
a,sr=sf.read(d/'out.wav')
assert sr==16000 and len(a)==len(trace)*96 and all(i==r['seq'] for i,r in enumerate(trace))
rows=trace[4250:5250]
assert [r['ladder'] for r in rows]==[2]*485+[1]*15+[2]*500
pcm=a[4250*96:5250*96]
assert np.all(np.max(np.abs(pcm.reshape(1000,-1)),axis=1)>0)
group('fault',[pcm])
with (evidence/'handoff.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['seq','block_id','source','safety','output_peak'])
    for r,b in zip(rows,pcm.reshape(1000,-1)): w.writerow([r['seq'],r['id'],['raw','small','big'][r['ladder']],r['safety'],float(max(abs(b)))])
(root/'site/listen/data.js').write_text('const scenes = '+json.dumps(list(scenes.values()),ensure_ascii=False,indent=1)+';\n')
waves={}
for p in sorted(audio.glob('*.mp3')):
    x,_=sf.read(p)
    peaks=np.array([np.max(abs(b)) for b in np.array_split(x,120)])
    waves[p.stem]=np.round(95*np.sqrt(peaks/max(peaks))).astype(int).tolist()
waves['detail']=np.round(95*np.sqrt(np.max(abs(pcm.reshape(1000,-1)),axis=1)[480:505]/.502)).astype(int).tolist()
(root/'site/listen/waves.js').write_text('const peaks = '+json.dumps(waves,separators=(',',':'))+';\n')
