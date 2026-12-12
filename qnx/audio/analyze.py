"""Reconcile all four PCM endpoints of a file-backed sound device trial."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

import numpy as np
from scipy.signal import correlate

from trial import PERIODS, SAMPLES, dump, provenance, sha

RATE = 16000
MARKER = 2048


def read(path):
    return json.loads(path.read_text())


def table(path):
    with path.open(newline='') as file:
        return list(csv.DictReader(file))


def alignment(reference, received):
    """One global stereo lag. Never skip, interpolate or warp a dropout."""
    if len(reference)<512 or min(reference.shape[1],received.shape[1])!=2:
        raise ValueError('Need two stereo recordings')
    ref, got = (samples.astype(float) for samples in (reference,received))
    if min(np.max(abs(ref)), np.max(abs(got))) < 2:
        raise ValueError('Empty audio')
    corr = np.array([correlate(got[:,i],ref[:,i],'full',method='fft') for i in range(2)])
    per_ear = np.argmax(corr,axis=1)-len(ref)+1
    lag = int(np.argmax(corr.sum(axis=0))-len(ref)+1)
    start = max(0,-lag)
    end = min(len(ref),len(got)-lag)
    if end<=start:
        raise ValueError('No audio overlap')
    expected = ref[start:end]
    measured = got[start+lag:end+lag]
    residual = measured-expected
    changed = np.max(abs(residual),axis=1)
    dot = np.sum(expected*measured,axis=0)
    norm = np.linalg.norm(expected,axis=0)*np.linalg.norm(measured,axis=0)
    if min(norm)==0:
        raise ValueError('Missing channel')
    discarded = np.concatenate((ref[:start],ref[end:]))
    excess = np.concatenate((got[:start+lag],got[end+lag:]))
    return dict(reference_frames=len(ref), received_frames=len(got), lag_frames=lag, per_ear_lag=per_ear.tolist(),
                overlap_frames=len(expected), discarded_nonzero=int(np.any(discarded,axis=1).sum()),
                outside_nonzero=int(np.any(excess,axis=1).sum()), changed_frames=int((changed>0).sum()),
                max_abs_lsb=int(changed.max()), rms_error_lsb=float(np.sqrt(np.mean(residual**2))),
                cosine=(dot/norm).tolist())


def exact(match):
    return (match['per_ear_lag']==[match['lag_frames']]*2 and not match['changed_frames']
            and not match['discarded_nonzero'] and not match['outside_nonzero'])


def times(series):
    times = np.array(series)/1e6
    return dict(p50_ms=float(np.median(times)), p99_ms=float(np.percentile(times,99)),
                max_ms=float(np.max(times)), over_12ms=int((times>12).sum()))


def callback_clock(rows, inbound, outbound):
    """Pair each source frame with the callback carrying its output slot.

    All timestamps are taken in the host listener on a single clock. A QNX
    block may contain multiple reads and a write may contain multiple blocks.
    This measures scheduling + buffers. The graph can move energy to a later
    slot, so it does not by itself measure waveform or acoustic delay.
    """
    frames = inbound['reference_frames']
    src, dst = [], []
    sent = received = previous = armed = 0
    writes = []
    for row in rows:
        now = int(row['host_us'])
        size = int(row['bytes'])
        assert now>=previous and size>=0 and size%4==0
        previous=now
        if row['op']=='armed':
            armed+=1
        if row['op']=='read' and armed:
            new=min(frames,sent+size//4)
            src.extend([now]*(new-sent))
            sent=new
        if row['op']=='write':
            dst.extend([now]*(size//4))
            received+=size//4
            if size:
                writes.append(now)
        assert (int(row['source_bytes']),int(row['output_bytes']),int(row['armed']))==(4*sent,4*received,armed)
    if (not exact(inbound) or not exact(outbound) or sent!=frames
            or received!=outbound['received_frames'] or armed!=1):
        raise ValueError('Cannot associate frames across a damaged transport')
    first=inbound['lag_frames']+outbound['lag_frames']
    if first<0 or first+frames>received or len(writes)<2:
        raise ValueError('A measured source position has no output callback')
    elapsed=np.array(dst[first:first+frames],dtype=np.int64)-src
    if min(elapsed)<0:
        raise ValueError('Callback order contradicts the recording')
    return dict(frames=frames, source_to_same_position=times(elapsed*1000),
                writes=len(writes), write_intervals=times(np.diff(writes)*1000))


def lanes(records):
    return Counter(('RAW','SMALL','BIG')[r['ladder']] for r in records)


def disruptions(folder, before, after, records, playback):
    events=[json.loads(line) for line in (folder/'faults.log').read_text().splitlines()
            if line.startswith('{"action"')]
    assert [e['action'] for e in events]==[1,2,'resume_ai',4]
    assert [e['serial'] for e in events]==[1,2,2,3]
    assert all(e['rc']==e['errno']==0 for e in events)
    kill, hold, resume, loud=events
    assert after['restarts']==before['restarts']+1
    assert kill['pid']==before['ai_pid']!=after['ai_pid']==after['ai_ready_pid']
    assert hold['pid']==resume['pid']==after['ai_pid']
    assert resume['at_ns']-hold['at_ns']>=hold['hold_us']*1000==600000000
    starts=np.array([r['arrival_ns'] for r in records])
    k,h,r,l=[int(np.searchsorted(starts,e['at_ns'])) for e in events]
    assert 0<k<h<r<l<len(records)-168
    end=int(np.searchsorted(starts,loud['at_ns']+1000000000))
    def recovery(start,limit):
        loss=next(i for i in range(start-1,limit) if records[i]['ladder']!=2)
        restored=next(i for i in range(loss+1,limit) if records[i]['ladder']==2)
        during=records[loss:restored]
        assert all(row['peak']>0 for row in during)
        return dict(first_missing_big=loss,first_big_again=restored,steps=lanes(during),
                    elapsed_ms=(int(starts[restored])-int(starts[loss]))/1e6)
    rise=max(row['gr_db'] for row in records[l:end])
    peak=int(np.max(abs(playback[96*l:96*end].astype(int))))
    return dict(events=events,kill=recovery(k,h),pause=recovery(h,l),
                hold_ms=(resume['at_ns']-hold['at_ns'])/1e6,
                loud=dict(first=l,end_exclusive=end,peak_s16=peak,max_gr_db=rise,steps=lanes(records[l:end])))


def warning(after, records, capture, playback, lead):
    assert after['g_voice_db']==after['g_rest_db']==-60 and not after['tracks']
    assert set(after['gains'])=={-60}
    active=np.array([r['safety'] for r in records])==1
    onset=lead+MARKER+RATE
    first=int(np.flatnonzero(active & (np.arange(len(records))*SAMPLES>=onset))[0])
    stable=active & np.r_[False,active[:-1]]
    mask=np.repeat(stable,SAMPLES)[64:]
    mask &= np.arange(len(mask))>=onset
    mask &= np.arange(len(mask))<lead+MARKER+1400*SAMPLES
    source=capture[:-64][mask].astype(float)
    result=playback[64:][mask].astype(float)
    assert len(source)>RATE and np.min(np.std(source,axis=0))>0
    per_ear=20*np.log10(np.linalg.norm(result,axis=0)/np.linalg.norm(source,axis=0))
    corr=[float(np.corrcoef(x,y)[0,1]) for x,y in zip(source.T,result.T)]
    return dict(class_id=1, onset_frames=onset, first_active_period=first,
                first_end_ms=((first+1)*SAMPLES-onset)/16, active_periods=int(active.sum()),
                all_gains_db=-60, settled_frames=len(result), lag_frames=64,
                settled_rms_delta_db=per_ear.tolist(),settled_correlation=corr)


def stall_timing(rows, records):
    # Stop only the input owner. Do not pause QEMU, either neural worker,
    # the host listener, the output process or the safety monitor.
    at=PERIODS//2-1
    publish=np.asarray([int(r['publish_ns']) for r in rows])
    tx=np.asarray([int(r['submit_ns']) for r in rows])
    rx=np.asarray([int(r['capture_ns']) for r in rows])
    phase=(tx-tx[0])/1e6-np.arange(len(tx))*6
    base=float(np.median(phase[at-180:at-10]))
    interval=(publish[at+1]-publish[at])/1e6
    assert interval>=30 and records[at]['peak']>0
    # Ten consecutive returns within half a period of the pre-stall clock.
    normal=abs(phase-base)<=3
    recovered=next((i for i in range(at+1,len(tx)-10) if normal[i:i+10].all()),None)
    return dict(pause_after_publish=at,requested_ms=30,observed_interval_ms=float(interval),
                original_phase_ms=base, phase_change_ms=(phase[at-3:at+61]-base).tolist(),
                end_phase_change_ms=float(np.median(phase[-100:])-base),
                recovered_after_periods=None if recovered is None else recovered-at,
                zero_peak_periods=sum(r['peak']==0 for r in records[at-3:at+61]),
                max_pending_ms=float(max(tx-rx)/1e6))


def verify_records(folder):
    trial=read(folder/'trial.json')
    manifest=read(folder/'records.json')
    required={'trial.json','before.json','after.json','device.json','input.s16',
              'capture.s16','playback.s16','output.s16','device.csv','host.csv','listener.log',
              'driver.log','devices.txt','emulator.log','qemu.json','console.log'}
    if trial['mode']!='wire':
        required.add('trace.jsonl')
    if trial['mode']=='faults':
        required.add('faults.log')
    if set(manifest)!=required or any(sha((folder/k).read_bytes())!=manifest[k] for k in required):
        raise ValueError('Capture files changed after trial')
    if trial['input_sha256']!=manifest['input.s16']:
        raise ValueError('Unexpected input fixture')
    return trial,manifest


def analyze(folder):
    trial, manifest=verify_records(folder)
    mode=trial['mode']
    before=read(folder/'before.json')
    device = read(folder/'device.json')
    after = read(folder/'after.json')
    assert device['capture']==device['playback']==PERIODS and device['rate']==RATE and device['channels']==2
    assert device['mmio']==(2 if trial['modern'] else 1)
    files=['input.s16','capture.s16','playback.s16','output.s16']
    data={name:np.fromfile(folder/name,dtype='<i2').reshape(-1,2) for name in files[:4]}
    fixture,capture,playback,output=data.values()
    assert len(capture)==len(playback)==PERIODS*SAMPLES
    assert len(fixture)==SAMPLES*1400+2*MARKER
    assert np.any(fixture[:MARKER,0]!=fixture[:MARKER,1])
    assert not any('mismatch' in line for line in (folder/'listener.log').read_text().splitlines())
    host=table(folder/'host.csv')
    rows=table(folder/'device.csv')
    assert [int(r['period']) for r in rows]==list(range(PERIODS))
    assert sum(int(r['bytes']) for r in host if r['op']=='write')==output.nbytes
    assert int(host[-1]['source_bytes'])==fixture.nbytes
    assert sum(r['op']=='armed' for r in host)==1
    rx,tx=[np.array([int(r[k]) for r in rows], dtype=np.int64) for k in ('capture_ns','submit_ns')]
    assert min(np.diff(rx))>=0 and min(np.diff(tx))>=0 and min(tx-rx)>=0
    measured_in=alignment(fixture,capture)
    measured_out=alignment(playback,output)
    excerpt='street from 14 to 22.4 seconds' if mode=='warning' else 'the first 8.4 seconds of talk_with_friend'
    result=dict(mode=mode,depth=trial['depth'],started=trial['started'],qemu=read(folder/'qemu.json')['version']['qemu'],device=device,
                source='Independent per-ear markers around '+excerpt+'.',
                method='One joint stereo alignment per boundary. No speed, gain, filtering or gap corrections. Any missing or extra nonzero frame counts against exact transfer.',
                physical=False, audio_network=False, input=measured_in, output=measured_out,
                first_to_last_capture_s=float((rx[-1]-rx[0])/1e9),
                capture_intervals=times(np.diff(rx)), submit_intervals=times(np.diff(tx)),
                submit_drift_ms=float((tx[-1]-tx[0])/1e6-6*(PERIODS-1)),
                first_second_ms=float(np.median((tx-rx)[:167])/1e6),
                last_second_ms=float(np.median((tx-rx)[-167:])/1e6),
                device_to_submit=times(tx-rx), exact_in=exact(measured_in),exact_out=exact(measured_out),
                peak_s16=int(np.max(abs(playback.astype(int)))),
                build_sha256=trial['program']['build_sha256'],
                host_callback=callback_clock(host,measured_in,measured_out),
                number_of_queued_periods=int(max(int(r['tx_pending']) for r in rows)))
    if mode=='wire':
        assert after['source_blocks']==0
        assert np.array_equal(capture,playback)
        result['loopback_sample_exact']=True
    else:
        assert after['safety_missing']==before['safety_missing']==0
        records=list(map(json.loads,(folder/'trace.jsonl').read_text().splitlines()))
        assert [r['seq'] for r in records]==list(range(PERIODS))
        assert after['blocks']==after['source_blocks']==PERIODS
        assert all(not r['host_repeat'] and r['safety_ready_ns']>0 for r in records)
        assert all(int(row['publish_ns'])==r['arrival_ns'] and
                   r['arrival_ns']<=r['finish_ns']<=int(row['observed_ns'])<=int(row['submit_ns'])
                   for r,row in zip(records,rows))
        peaks=np.max(abs(playback.reshape(PERIODS,-1).astype(float)),axis=1)
        assert np.max(abs(peaks-np.array([r['peak'] for r in records])*32768))<=.501
        assert result['peak_s16']<=round(32768*10**(-6/20))
        selected=lanes(records)
        start=measured_in['lag_frames']+MARKER
        clean=records[(start+SAMPLES-1)//SAMPLES:(start+1400*SAMPLES)//SAMPLES]
        result['excerpt']=dict(full_periods=len(clean), steps=lanes(clean),
                               zero_peak_periods=sum(r['peak']==0 for r in clean))
        if mode=='faults':
            result['disruptions']=disruptions(folder,before,after,records,playback)
        elif mode=='warning':
            result['muted_siren']=warning(after,records,capture,playback,measured_in['lag_frames'])
        elif mode=='stall':
            result['interruption']=stall_timing(rows,records)
        assert selected['BIG'] and not np.array_equal(capture,playback)
        result.update(lanes=selected,active_warnings=sum(bool(r['safety']) for r in records),
                      arrival_to_finish=times([r['finish_ns']-r['arrival_ns'] for r in records]),
                      profile=after['profile'], preset=after['preset'], reference_profile=False)
    result['sha256']=manifest
    print(folder, mode, 'exact input',exact(measured_in),'exact output',exact(measured_out),
          'callback turnaround', result['host_callback']['source_to_same_position'])
    print('Capture to submission',result['device_to_submit'],result.get('lanes',{}))
    return result


SERIES=('wire1','graph2','faults2','warning2','graph1','graph4','stall2')


def collate(folder, output):
    identity=provenance()
    data={}
    for name in SERIES:
        source=folder/name
        trial = read(source/'trial.json')
        if trial['program']!=identity or name!=trial['mode']+str(trial['depth']):
            raise ValueError('Capture identity differs from the current program or requested test')
        result=analyze(source)
        dump(source/'report.json',result)
        data[name]=result
    same=[v for key,v in data.items() if key!='warning2']
    assert len({row['sha256']['input.s16'] for row in same})==1
    assert len({row['device']['mmio'] for row in data.values()})==1
    if not all(row['exact_in'] and row['exact_out'] for row in data.values()):
        raise ValueError('Virtual transport changed one or more samples. See the capture reports.')
    if not all(abs(row['first_to_last_capture_s']-(PERIODS-1)*.006)<.1 and
               row['device_to_submit']['max_ms']<125 for row in data.values()):
        raise ValueError('Device clock drift or a capture backlog invalidates this recording')
    dump(output,dict(**identity,
        receiver='QEMU virtio-sound-device. File-backed D-Bus listener over private Unix sockets. No physical audio or network PCM.',
        times='Device capture completion to playback submission uses the guest clock. Host callbacks match source index to output slot after transport alignment. Processing can shift waveform energy. Neither is a microphone, acoustic or Bluetooth measurement.',
        padding='All device periods are counted. Excerpt statistics exclude the random stereo markers and silence at the end. Empty TX observations count transitions to a drained queue between writes. The device has no verified audible underrun monitor.',
        schema=1,series=data))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='+')
    parser.add_argument('--record',type=Path,metavar='RESULT_JSON')
    args=parser.parse_args()
    if not __debug__:
        raise RuntimeError('Verification requires assertions enabled')
    if args.record:
        if len(args.folder)!=1:
            parser.error('Supply one folder with the six trials')
        collate(args.folder[0],args.record)
    else:
        for folder in args.folder:
            dump(folder/'report.json',analyze(folder))
