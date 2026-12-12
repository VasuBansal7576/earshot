"""Make the samples from QEMU's actual output callbacks inspectable offline."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import struct
import wave

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'site/listen/device'
FIELD=ROOT/'docs/evidence/field/sound.json'


def digest(b):
    return sha256(b).hexdigest()


def read(path):
    return json.loads(path.read_text())


def sound(name, raw, start):
    path=DEST/(name+'.wav')
    assert len(raw)==1900*384 and 0<=start<=1900*96-134400
    with wave.open(str(path),'wb') as out:
        out.setparams((2,2,16000,len(raw)//4,'NONE','not compressed'))
        out.writeframes(raw)
    data=path.read_bytes()
    assert data[44:]==raw
    return dict(path='listen/device/'+path.name, start_frame=start, frames=134400,
                sha256=digest(data),pcm_sha256=digest(raw))


def export(base):
    DEST.mkdir(parents=True,exist_ok=True)
    fields=read(FIELD)['series']
    samples={}
    runs={}
    for name,results in fields.items():
        src=base/name
        hashes=results['sha256']
        assert all(digest((src/k).read_bytes())==v for k,v in hashes.items())
        if not results['exact_in'] or not results['exact_out']:
            raise ValueError('Audio must match across both interfaces')
        start=2048+results['input']['lag_frames']
        offset=results['output']['lag_frames']
        capture=(src/'capture.s16').read_bytes()
        output=(src/'output.s16').read_bytes()
        assert output==(src/'playback.s16').read_bytes() and offset==0
        if name=='wire1':
            assert capture==output
            samples['room']=sound('room',output,start)
        if name=='warning2':
            samples['street']=sound('street',capture,start)
        summary={k:results[k] for k in ('mode','depth','device','input','output','host_callback',
                    'submit_intervals','device_to_submit','last_second_ms','first_second_ms','submit_drift_ms',
                    'muted_siren','disruptions','interruption','excerpt') if k in results}
        if name in ('graph2','faults2','warning2','stall2'):
            samples[name]=sound(name,output,start)
            raw=[json.loads(line) for line in (src/'trace.jsonl').read_text().splitlines()]
            with (src/'device.csv').open() as f:
                device=list(csv.DictReader(f))
            assert len(raw)==len(device)==1900
            # Preserve the full recording and index the untrimmed driver trace.
            summary['lane']=[3 if row['safety'] else row['ladder'] for row in raw]
            summary['period_peak_s16']=[max(map(abs,block)) for block in
                struct.iter_unpack('<192h',output)]
            summary['reduce_cdb']=[round(row['gr_db']*100) for row in raw]
            summary['device_us']=[round((int(row['submit_ns'])-int(row['capture_ns']))/1000) for row in device]
            summary['arrival_ns']=[row['arrival_ns']-raw[0]['arrival_ns'] for row in raw]
            summary['origin_ns']=raw[0]['arrival_ns']
        runs[name]=summary
    data=dict(rate=16000,period=96,field_sha256=digest(FIELD.read_bytes()),runs=runs,samples=samples)
    (DEST/'index.json').write_text(json.dumps(data,separators=(',',':'),allow_nan=False)+'\n')
    print('Exported the full stereo PCM and matching decisions for the interactive sound card.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path)
    export(p.parse_args().base)
