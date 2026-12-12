"""Recover the actual source audio with the hearing environment, before MP3 encoding."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from script import CLIPS, FIELD, SITE, SOURCE, ROOT

sys.path.insert(0, str(ROOT / "hearing"))
from build_listening_room import tracks  # noqa: E402


def read(p):
    return json.loads(p.read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    SOURCE.mkdir(parents=True, exist_ok=True)
    data = read(FIELD / 'listening.json')
    assert data['source_scores_sha256'] == sha((FIELD / 'scores.csv').read_bytes())
    _, simulated = tracks({'id': 14, 'scene': 'kitchen'})
    report = {}
    for j, name in enumerate(['kitchen-in','kitchen-out']):
        ref = data['files'][f'14s-{j}']
        block = np.asarray(simulated[j], dtype='<f4')
        assert block.shape == (95826, 2)
        assert sha(block.tobytes()) == ref['pcm_sha256']
        (SOURCE / (name + '.f32')).write_bytes(block.tobytes())
        report[name] = dict(origin='docs/evidence/field/listening.json', position=f'14s-{j}',
                            pcm_sha256=ref['pcm_sha256'], samples=len(block))
    device = read(SITE / 'listen/device/index.json')
    assert device['field_sha256'] == sha((FIELD / 'sound.json').read_bytes())
    clip = read(SITE / 'listen/turn-data.json')['clips'][0]
    assert clip['id']=='better' and clip['first']==48000 and clip['seed']==733940
    assert read(FIELD / 'turn_qnx.json')['better']['follow']['delay']==174
    word = read(SITE / 'listen/crash/index.json')['takes'][0]
    assert word['id']=='word' and word['held']==3 and word['sent']==word['received']==1400 and word['silent']==0
    meeting = read(SITE / 'listen/meeting/index.json')['cuts'][0]
    assert meeting['scene']=='brief' and meeting['profile']=='normal'
    assert device['samples']['warning2']['start_frame']==2048
    for name, ref in [('better-room',clip['files']['room']), ('better-follow',clip['files']['follow']),
                      ('word-out',word['files']['out']), ('warning2',device['samples']['warning2']),
                      ('brief-earshot',meeting['files']['earshot'])]:
        path = SITE / ref['path']
        assert path.stem == name and sha(path.read_bytes())==ref['sha256']
        x, rate = sf.read(path,dtype='float32')
        assert rate==16000 and x.shape[1]==2 and np.isfinite(x).all()
        data = x.astype('<f4').tobytes()
        (SOURCE / (name + '.f32')).write_bytes(data)
        report[name] = dict(origin=str(path.relative_to(ROOT)), wav_sha256=ref['sha256'],
                            pcm_sha256=sha(data), samples=len(x))
    for key, (name,a,b) in CLIPS.items():
        assert 0<=a<b<=report[name]['samples']
        report[name].update(first=a, end_exclusive=b, beat=key)
    (SOURCE / 'audio.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Verified',len(report),'stereo recordings')


if __name__ == '__main__':
    main()
