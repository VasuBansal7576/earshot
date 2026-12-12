"""Map the actual QNX readings, speech and blocks to screen coordinates."""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import soundfile as sf

from script import FIELD, FPS, MASTER, PHONE_INTERVALS, ROOT, SITE, SOURCE, SR


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def rows(name):
    with (FIELD/name).open() as f:
        return list(csv.DictReader(f))


def signal(x,bars):
    assert x.ndim==2 and len(x)>=bars
    bins=np.array_split(np.max(abs(x),axis=1),bars)
    peaks=np.array([np.max(piece) for piece in bins])
    return np.sqrt(peaks/max(peaks.max(),1e-7)).tolist()


class Evidence:
    def __init__(self):
        self.timeline=read(MASTER/'timeline.json')
        self.beats={b['id']:b for b in self.timeline['beats']}
        self.time=self.timeline['duration_s']
        assert self.timeline['fps']==FPS and self.timeline['rate']==SR
        self.phone_take()
        self.results()
        self.sounds()

    def phone_take(self):
        pointer=read(SOURCE/'take.json')
        self.base=SOURCE/pointer['folder']
        assert sha(self.base/'record.json')==pointer['sha256']
        self.report=read(self.base/'record.json')
        for name,expected in self.report['hashes'].items():
            assert sha(self.base/name)==expected
        assert self.report['app']['app']==sha(FIELD/'build.json')
        assert self.report['app']['controller']==sha(ROOT/'phone/index.html')
        self.phone=read(self.base/'phone/take.json')
        self.frames=self.phone['frames']
        self.readings=self.phone['readings']
        self.shell=read(self.base/'shell.json')
        assert self.report['blocks']==6500 and self.phone['engine']=='onnxruntime'
        assert self.report['session']==self.phone['start']
        self.restart=self.report['restart']
        action=self.restart
        readings=[r['state'] for r in self.readings]
        first,last=readings[0],readings[-1]
        assert first['ai_pid']==action['main']!=action['replacement']==last['ai_pid']
        assert last['ai_ready_pid']==last['ai_pid']>1
        assert last['restarts']==first['restarts']+1
        assert last['action_pid']==first['ai_pid'] and last['action_rc']==0 and last['action']==1
        assert last['action_serial']==action['serial']==first['action_serial']+1
        assert last['action_ns']==action['request_ns']
        assert all(r['small_pid']==action['backup'] and r['streaming'] for r in readings)
        assert all(a['source_blocks']<=b['source_blocks'] for a,b in zip(readings,readings[1:]))
        assert all(str(pid) in self.shell[1]['response'] for pid in (first['ai_pid'],first['small_pid']))
        taps=self.phone['events'][-2:]
        assert all(e['selector']=='[data-chaos="kill_ai"]' for e in taps)
        assert 0<taps[1]['tap']-taps[0]['tap']<4
        for frame in self.frames:
            assert sha(self.base/'phone'/frame['name'])==frame['sha256']
        assert 'errno=13' in self.shell[4]['response']

    def results(self):
        self.controller=read(FIELD/'denials.json')
        assert self.controller['denial output shm']==13
        self.worker=read(FIELD/'worker_checks.json')
        for which in ('big','small'):
            assert all(int(t['output'])==13 and int(t['network'])==1 for t in self.worker[which]['probes'])
        assert all(v['attacks']==10000 and 0.49<v['peak']<=10**(-6/20) for v in read(FIELD/'output.json').values())
        self.load=[v for v in read(FIELD/'load.json') if v['name'] in ('quiet','contended','high')]
        assert [round(r['target_si_snr_db'],2) for r in self.load]==[7.87,5.55,1.67]
        assert all(r['received']==1400 and sum(r['ladder'].values())==1400 for r in self.load)
        trial=(FIELD/'primary.txt').read_text().strip()
        assert trial=='quiet','Run the dedicated trial and verify its results first.'
        self.primary=read(FIELD/trial/'endurance.json')
        self.mixed=read(FIELD/'soak/endurance.json')
        for e in (self.primary,self.mixed):
            assert e['blocks']==1_000_000 and e['zero_pcm']==e['nonfinite']==e['seq_errors']==0
            assert e['guest_kills_confirmed']==e['kills']==e['hangs']==1000
            assert e['intervals_over_12ms']>0 and e['finish_interval_ms_p50_p99_max'][-1]>12
        self.alarms=read(FIELD/'982451/alarm_route.json')
        self.success=[bool(e['first_ms']) and float(e['active_delta_db'])>=0 for e in rows('982451/alarm_route.csv')]
        assert len(self.success)==500 and sum(self.success)==self.alarms['joint_detection_and_level']==496
        assert self.alarms['detected']==499 and self.alarms['both_ears_at_input']==495
        examples=read(FIELD/'recordings.json')
        self.ambulance=next(a for a in examples['samples'] if a['id']==378257)
        self.road=self.ambulance['trials'][0]
        assert self.ambulance['group']=='Siren' and self.ambulance['frames']==180433
        assert self.road['guest']==[[0,1880]] and self.road['sample_peak']==0
        assert self.road['opened']==0 and self.road['web_differences']==0
        self.field_sirens=examples['conditions']['default']['groups']['Siren']
        assert self.field_sirens['files']==34
        self.hearing=read(FIELD/'hearing.json')
        assert self.hearing['scores_sha256']==sha(FIELD/'scores.csv')
        data={}
        for r in rows('scores.csv'):
            if r['set']=='eval':
                data.setdefault(r['scene_id'],{})[r['condition']]=float(r['haspi'])
        self.scores=sorted((d['earshot']-d['unaided'],n,d) for n,d in data.items())
        assert len(self.scores)==30 and sum(v>0 for v,n,d in self.scores)==20
        assert self.scores[0][1]=='scene_0011_talk_with_friend' or self.scores[0][1]=='scene_0012_cafe'
        self.cafe=data['scene_0012_cafe']
        assert self.cafe['earshot']<self.cafe['unaided']
        self.kitchen=data['scene_0014_kitchen']
        self.means=self.hearing['eval']['means']
        assert (round(self.means['unaided'],3),round(self.means['earshot'],3))==(.537,.598)
        self.turn=read(SITE/'listen/turn-data.json')
        self.pair=self.turn['clips'][0]
        assert self.pair['seed']==733940 and round(self.pair['rotation'])==51
        f=self.turn['summary']['follow']
        assert (f['n'],f['helped'],f['declined'],f['false_match'])==(160,104,56,2)
        assert read(FIELD/'turns.json')['native']['agreement']==320
        self.device=read(SITE/'listen/device/index.json')['runs']['warning2']
        self.siren=self.device['muted_siren']
        assert self.siren['all_gains_db']==-60 and self.siren['first_end_ms']==78
        assert self.device['device']['capture']==self.device['device']['playback']==1900
        dispatch=read(SITE/'listen/crash/index.json')
        self.word=dispatch['takes'][0]
        self.words=dispatch['words']
        assert self.word['first']==664 and self.word['last']==688 and self.word['small']==24
        assert self.word['over_12ms']==2 and self.word['held']==3 and self.word['silent']==0
        self.blocks=rows('word-blocks.csv')
        assert len(self.blocks)==1400 and len(self.words)==30
        assert [b['lane'] for b in self.blocks[663:689]]==['BIG']+24*['SMALL']+['BIG']
        assert self.words[14][1] < self.word['marker_s'] < self.words[14][2]
        self.primary_paths=[
            'build.json','quiet/endurance.json','soak/endurance.json','denials.json','worker_checks.json',
            'output.json','982451/alarm_route.csv','982451/alarm_route.json','scores.csv','hearing.json',
            'turns.json','turn_qnx.json','handoff.json','word-blocks.csv','word_kernel.json',
            'load.json','sound.json','meeting_inputs.json','listening.json','phrases.json','recordings.json'
        ]

    def sounds(self):
        x,rate=sf.read(MASTER/'sound.wav',dtype='float32')
        assert rate==SR and hashlib.sha256(x.astype('<f4').tobytes()).hexdigest()==self.timeline['sound_sha256']
        self.waves={}
        for name in ('before','after','two','one','crash','siren','ami'):
            a=self.beats[name]['start']*(SR//FPS)
            seconds=self.timeline['items'][name+'.0']['seconds']
            span=x[a:a+round(seconds*SR)]
            self.waves[name]={bars:signal(span,bars) for bars in (36,96,180)}
        for name in ('before','after','two','one'):
            levels=self.timeline['items']
            other={'before':'after','two':'one'}.get(name,name)
            assert abs(levels[name+'.0']['rendered_lufs']-levels[other+'.0']['rendered_lufs'])<.1
        street=read(SITE/'listen/device/index.json')['samples']['street']
        assert sha(SITE/street['path'])==street['sha256']
        raw,rate=sf.read(SITE/street['path'])
        assert rate==16000
        start=street['start_frame']
        self.waves['street']={180:signal(raw[start:start+60800],180)}
        path=SITE/'listen/recordings/378257.pcm'
        assert sha(path)==self.ambulance['sha256']
        raw=np.frombuffer(path.read_bytes(),'<i2').astype('f4')/32768
        assert len(raw)==self.ambulance['frames'] and abs(raw).max()==.25
        self.waves['ambulance']={180:signal(raw[:,None],180)}

    def inputs(self):
        # A later verification must refer to the evidence and captions used at
        # encode time. Never re-stamp an old movie with a new set of results.
        paths = [FIELD / name for name in self.primary_paths]
        paths += [ROOT / x for x in (
            'phone/index.html', 'site/listen/turn-data.json', 'site/listen/device/index.json',
            'site/listen/recordings/378257.pcm',
            'site/listen/meeting/index.json', 'site/listen/meeting-words.js', 'site/listen/crash/index.json',
        )]
        paths += [Path(__file__).with_name(name) for name in (
            'facts.py', 'render.py', 'paper.py', 'scenes.py', 'script.py', 'sound.py', 'gather.py',
            'record.py', 'take.cjs',
        )]
        for source in self.timeline['sources'].values():
            if 'wav_sha256' in source:
                path = ROOT / source['origin']
                assert sha(path) == source['wav_sha256']
                paths.append(path)
        assert self.timeline['sources'] == read(SOURCE / 'audio.json')
        screen = {}
        for key, (start, end) in PHONE_INTERVALS.items():
            assert 0 <= start < end <= self.frames[-1]['t']
            length = self.beats[key]['frames'] / FPS
            screen[key] = dict(first_s=start, end_s=end, length_s=length, speed=(end-start)/length)
        return {
            'release': {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(set(paths))},
            'master': {name: sha(MASTER / name) for name in (
                'Earshot.mp4', 'Earshot.srt', 'Earshot.vtt', 'timeline.json', 'Cover.png', 'Thumbnail.jpg',
            )},
            'phone_and_guest': {
                'record_sha256': sha(self.base / 'record.json'), 'hashes': self.report['hashes'],
                'frames': len(self.frames), 'readings': len(self.readings), 'edit':screen,
                'blocks': self.report['blocks'], 'holds': self.report['held'], 'restart': self.restart,
                'silent': self.report['silent'], 'peak': self.report['peak'],
            },
        }
