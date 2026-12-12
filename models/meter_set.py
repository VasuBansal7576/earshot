"""Generate two balanced sets of unseen mixtures from the small public development clips.

One to five foreground classes per scene. Each class occurs 15 times per
100 scenes, with independently seeded room filtering and background stems.
The SAME source clips recur across splits. No audio leaves the local machine.
"""
import argparse
from collections import Counter
import hashlib
import json

import numpy as np
import soundfile as sf
import torch
from balanced import Quota, LoggedCIPIC, CLASSES, DATA, ROOT

OUT = ROOT/'out/meter'
MANIFEST = ROOT.parent/'docs/evidence/field/meter_inputs.json'
SAMPLES = 833 * 96
SEED = 481250
FADERS = 610420


class Set(Quota):
    def get_random_fg_audio(self, rng, n_fg_sources):
        ids = self.foreground
        assert len(ids) == n_fg_sources
        labels = [CLASSES[i] for i in ids]
        audio = [self.choose_random_fg_audio(label,rng) for label in labels]
        mask = torch.zeros(20)
        mask[ids] = 1
        return audio, labels, mask, labels, ids


def draw(seed):
    rng = np.random.RandomState(seed)
    rows = []
    for size in range(1,6):
        order = rng.permutation(20).tolist()
        rows.extend((order+order)[i:i+size] for i in range(20))
    rng.shuffle(rows)
    assert Counter(k for row in rows for k in row)=={i:15 for i in range(20)}
    return rows


def main(followup=False, faders=False):
    torch.set_num_threads(1)
    opts = json.loads((ROOT/'downloads/big5/config.json').read_text())['onflight_test_data_args']
    hrtf = str(DATA/'hrtf/CIPIC/test_hrtf.txt')
    opts.update(root_dataset_dir=str(DATA.parent),fg_sounds_dir=str(DATA/'scaper_fmt/test'),
                bg_sounds_dir=str(DATA/'bg_scaper_fmt/test'),noise_sounds_dir=str(DATA/'noise_scaper_fmt/test'),
                hrtf_list=hrtf,num_output_channels=5,target_multichannel=False,split='test',resampling_timeout=120.)
    ds = Set(**opts)
    ds.multi_ch_simulator = LoggedCIPIC(hrtf,16000)
    assert ds.fg_sounds == CLASSES
    out = OUT.with_name("faders") if faders else OUT
    out.mkdir(parents=True,exist_ok=True)
    rows = []
    start=582010 if followup else SEED
    plan=draw(start) if followup else draw(SEED)+draw(SEED+100)
    manifest=MANIFEST.with_name('shortcut_inputs.json') if followup else MANIFEST
    if faders:
        start = FADERS
        plan = draw(start)
        manifest = out / 'inputs.json'
        assert sorted((row[0],len(row)) for row in plan) == [(i,k) for i in range(20) for k in range(1,6)]
    for i, labels in enumerate(plan):
        seed = start+i
        np.random.seed(seed)
        ds.paths = []
        ds.foreground = labels
        ds.num_fg_sounds_range = [len(labels)]*2
        inputs, targets = ds[seed]
        x = inputs['mixture'].numpy().T[:SAMPLES]
        ref = targets['target'].numpy()[:len(labels),:SAMPLES]
        assert np.flatnonzero(inputs['label_vector'].numpy()).tolist()==sorted(labels)
        # One common gain across ears and sources, before QNX and its meters.
        gain = min(float(.70/np.max(abs(x))), float(10**(-25/20)/np.sqrt(np.mean(x*x))))
        pcm = np.asarray(x*gain,dtype='<f4',order='C')
        assert pcm.shape==(SAMPLES,2) and np.isfinite(pcm).all()
        target = ref*gain
        assert np.all(np.max(abs(target),axis=1)>1e-7), (i,labels)
        sf.write(out/f'{seed}.wav',pcm,16000,subtype='FLOAT')
        rows.append(dict(seed=seed,split='challenge' if followup else 'calibration' if i<100 else 'evaluation',
                         classes=sorted(labels),samples=SAMPLES,
                         reference_rms_dbfs=[round(float(x),3) for x in 20*np.log10(np.sqrt(np.mean(target**2,axis=1)))],
                         gain=gain, subject=ds.multi_ch_simulator.subject, paths=ds.paths,
                         indices=list(map(int,ds.multi_ch_simulator.indices)),
                         sha256=hashlib.sha256(pcm.tobytes()).hexdigest()))
        if faders:
            # The source draw is ordered. The five-output model maps references
            # to ascending class indices, even when there are fewer than five.
            idx = sorted(labels).index(labels[0])
            stem = np.asarray(target[idx], dtype='<f4', order='C')
            sf.write(out/f'{seed}-stem.wav',stem,16000,subtype='FLOAT')
            rows[-1].update(split='faders', target=labels[0], draw=labels,
                            reference_sha256=hashlib.sha256(stem.tobytes()).hexdigest())
        if i%10==9:print(i+1,'mixtures',flush=True)
    assert len({row['sha256'] for row in rows})==len(plan)
    manifest.write_text(json.dumps(dict(labels=CLASSES,scenes=rows),indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--challenge',action='store_true')
    mode.add_argument('--faders',action='store_true')
    args=parser.parse_args()
    main(args.challenge,args.faders)
