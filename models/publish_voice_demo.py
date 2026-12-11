"""Package only the reproducible examples, never user recordings or checkpoint files."""
from voice_demo import *
import subprocess,hashlib
def main():
    dest=ROOT/'site/audio/voices'
    dest.mkdir(parents=True,exist_ok=True)
    report={}
    for name in ['mix','a','b','me','exchange','focus-a','focus-b','focus-auto']:
        path=OUT/f'{name}.wav'
        if name.startswith('focus-'):
            who=name.split('-')[1]
            base=ROOT/f'bridge/out/voice-{who}'
            path=base/'out.wav'
            summary=json.loads((base/'summary.json').read_text())
            assert summary['received']==1000 and summary['seq_errors']==0
            assert np.allclose(mono(base/'in.wav'),mono(OUT/'mix.wav'),atol=1e-6)
            y=mono(path)[64:]
            ref=take(121 if who=='b' else 61,0,6)[:len(y)]
            used.clear()
            report[who]={'blocks':summary['received'],'silent':summary['silent_blocks'],'profile':summary['guest']['profile'],
                'si_snri_db':snr(y,ref)-snr(mono(OUT/'mix.wav')[:len(y)],ref),
                'wav_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        x=mono(path)
        x=normalized(x)
        x*=min(1,.65/abs(x).max())
        sf.write(OUT/'display.wav',x,16000)
        subprocess.run(['ffmpeg','-loglevel','error','-y','-i',OUT/'display.wav','-b:a','96k',dest/f'{name}.mp3'],check=True)
    (ROOT/'docs/evidence/full/voice_qnx.json').write_text(json.dumps(report,indent=2)+'\n')
    print([(k,r['si_snri_db']) for k,r in report.items()])
if __name__=='__main__':main()
