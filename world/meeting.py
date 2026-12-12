"""Recreate three 12-second AMI meeting excerpts from the original PCM range requests.

Only the parts used here are downloaded. Do not redistribute the full corpus.
No microphone, synthetic speech, mixed-in noise, or spatial rendering.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT/'world/assets/ami'
OUT = ROOT/'world/out/meeting'
RECORD = ROOT/'docs/evidence/field/meeting_inputs.json'
MEETING = 'ES2002a'
BASE = 'https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/'+MEETING+'/audio/'+MEETING+'.'
# The three parts of the agenda were chosen using the transcript before processing.
CUTS = [('brief',130), ('finance',463), ('controls',794)]
DURATION=12
RATE=16000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fetch(name,offset,n):
    path=CACHE/f'{name}.{offset}.{n}.pcm'
    if path.exists():
        data=path.read_bytes()
    else:
        end=offset+n-1
        receipt=subprocess.run(['curl','-fLsS','--max-time','50','--retry','2','--max-filesize',str(n),
                                '--range',f'{offset}-{end}','-D','-','-o',str(path)+'.part',BASE+name+'.wav'],
                               check=True,capture_output=True,text=True)
        if f'content-range: bytes {offset}-{end}/' not in receipt.stdout.lower():
            raise ValueError('Unexpected response to byte range request')
        data=Path(str(path)+'.part').read_bytes()
        if len(data)==n:
            Path(str(path)+'.part').replace(path)
    if len(data)!=n:
        raise ValueError('Unexpected input length')
    return data


def build():
    OUT.mkdir(exist_ok=True,parents=True)
    CACHE.mkdir(exist_ok=True,parents=True)
    names=['Array1-01','Array1-05','Mix-Headset']
    for name in names:
        h=fetch(name,0,44)
        assert h[:4]==b'RIFF' and h[8:16]==b'WAVEfmt ' and h[36:40]==b'data'
        assert struct.unpack_from('<IHHIIHH',h,16)==(16,1,1,RATE,32000,2,16)
    cuts=[]
    for scene,sec in CUTS:
        n=2*DURATION*RATE
        start=44+sec*2*RATE
        data=[fetch(name,start,n) for name in names]
        x,y,close=[np.frombuffer(v,dtype='<i2').astype('float32')/32768 for v in data]
        pair=np.column_stack((x,y))
        assert np.isfinite(pair).all() and np.max(abs(pair))>0 and np.any(close)
        # The model hears the two raw array microphones. Headsets are only a listening reference.
        paths=[OUT/(scene+'-'+label+'.wav') for label in ['room','close']]
        sf.write(paths[0],pair,RATE,subtype='FLOAT')
        sf.write(paths[1],np.column_stack((close,close)),RATE,subtype='FLOAT')
        cuts.append(dict(scene=scene,offset_s=sec,seconds=DURATION,range_start=start,range_end=start+n-1,
                         source_pcm16_sha256=dict(zip(names,[sha(v) for v in data])),
                         input_f32_sha256=sha(pair.astype('<f4').tobytes())))
        print(scene,'room peak',float(np.max(abs(pair))),'RMS',float(20*np.log10(np.sqrt(np.mean(pair**2)))))
    return dict(meeting=MEETING,sources={name:BASE+name+'.wav' for name in names}, excerpts=cuts,
                credit='AMI Consortium. AMI Meeting Corpus, ES2002a. Three excerpts, 16 kHz. Two array channels paired as stereo and headset mix duplicated to both channels.',
                license='https://creativecommons.org/licenses/by/4.0/',source='https://groups.inf.ed.ac.uk/ami/corpus/')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--record',action='store_true',help='Write the initial identities, refusing to overwrite them')
    args=p.parse_args()
    result=build()
    if args.record:
        with RECORD.open('x') as f:
            json.dump(result,f,indent=2)
            f.write('\n')
    elif json.loads(RECORD.read_text())!=result:
        raise SystemExit('AMI source recording changed')
