#!/usr/bin/env python3
"""Real-time Mac/QNX bridge. Captures exact transmitted float32 samples.

QNX owns pacing: one new packet per return after the initial window of four by default.
No waveform normalization. The WAV sample axes are source-aligned; real transport
latency is saved separately in timing.csv and summary.json, without silent padding.
"""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path
import queue
import socket
import struct
import threading
import time
import urllib.request
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
RATE, FRAMES, CHANNELS = 16000, 96, 2
HEADER = struct.Struct('<QQ')
PACKET_BYTES = HEADER.size + FRAMES * CHANNELS * 4

def receive(sock, n):
    data = bytearray()
    while len(data) < n:
        piece = sock.recv(n-len(data))
        if not piece:
            raise ConnectionError('QNX closed the audio connection')
        data.extend(piece)
    return bytes(data)

def read_loop(wav, counters):
    """Fill a complete packet even when the source is shorter than a period."""
    data = wav.read(FRAMES, dtype='float32', always_2d=True)
    if len(data)==FRAMES:
        return data
    out=np.empty((FRAMES,CHANNELS),dtype='<f4')
    out[:len(data)] = data
    used=len(data)
    while used<FRAMES:
        wav.seek(0)
        counters['source_loops']+=1
        more=wav.read(FRAMES-used,dtype='float32',always_2d=True)
        if not len(more):
            raise ValueError('Empty sound file')
        out[used:used+len(more)]=more
        used+=len(more)
    return out

class Audio:
    def __init__(self, mic=False, playback=True):
        self.input = queue.Queue(maxsize=8)
        self.output = queue.Queue(maxsize=16)
        self.mic = mic
        self.playback = playback
        self.mic_drops = self.play_drops = self.play_underruns = 0
        self.statuses = 0
        self.ready = False
        self.stream_in = self.stream_out = None
        if mic or playback:
            import sounddevice as sd
            self.sd = sd
            print('CoreAudio devices:', sd.query_devices(), flush=True)
            if mic:
                print('MIC MODE: real room, no ground truth. Mac mono microphone duplicated to stereo.', flush=True)
                def capture(indata, frames, timing, status):
                    if status:
                        self.statuses += 1
                    stereo = np.repeat(indata[:, :1], 2, axis=1).copy()
                    try:
                        self.input.put_nowait(stereo)
                    except queue.Full:
                        self.mic_drops += 1
                self.stream_in = sd.InputStream(samplerate=RATE, blocksize=FRAMES,
                                               channels=1, dtype='float32', callback=capture)
                self.stream_in.start()
            if playback:
                print('Playback default output:', sd.query_devices(kind='output')['name'], flush=True)
                def render(outdata, frames, timing, status):
                    if status:
                        self.statuses += 1
                    if not self.ready and self.output.qsize() >= 4:
                        self.ready = True
                    if self.ready:
                        try:
                            outdata[:] = self.output.get_nowait()
                        except queue.Empty:
                            outdata.fill(0)
                            self.play_underruns += 1
                    else:
                        outdata.fill(0)
                self.stream_out = sd.OutputStream(samplerate=RATE, blocksize=FRAMES,
                                                 channels=2, dtype='float32', callback=render)
                self.stream_out.start()
    def play(self, block):
        if self.playback:
            try:
                self.output.put_nowait(block.copy())
            except queue.Full:
                self.play_drops += 1
    def close(self):
        if self.stream_in:
            self.stream_in.stop(); self.stream_in.close()
        if self.stream_out:
            deadline = time.monotonic()+1
            while not self.output.empty() and time.monotonic() < deadline:
                time.sleep(.005)
            self.stream_out.stop(); self.stream_out.close()

def main():
    import sys
    sys.path.insert(0, str(ROOT / "qnx"))
    from dev_ports import DEV

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scene', default='talk_with_friend')
    p.add_argument('--wav', type=Path)
    p.add_argument('--focus', type=Path, help='Aligned mono speaker estimate for the same recording')
    p.add_argument('--mic', action='store_true')
    p.add_argument('--seconds', type=float, default=60)
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=DEV.audio)
    p.add_argument('--in-flight',type=int,choices=(4,6,8,10),default=4,
                   help='Recorded source window in 6 ms packets. Microphone sessions use four.')
    p.add_argument('--io-timeout',type=float,default=10,help='Socket timeout in seconds. Does not alter the block deadline.')
    p.add_argument('--capture', type=Path, default=ROOT/'bridge/out/latest')
    p.add_argument('--no-play', action='store_true', help='explicit headless capture mode')
    args = p.parse_args()
    if args.mic and args.in_flight!=4:
        p.error('Microphone capture uses a four-block window')
    if args.seconds <= 0:
        p.error('--seconds must be positive')
    source = args.wav or ROOT/'world/out'/args.scene/'mix_binaural.wav'
    wav = None
    if not args.mic:
        wav = sf.SoundFile(source)
        if wav.samplerate != RATE or wav.channels != 2 or len(wav) == 0:
            p.error('source must be nonempty 16000 Hz stereo WAV; render it before streaming')
    voice = None
    if args.focus:
        voice, sr = sf.read(args.focus, dtype='float32')
        if args.mic or sr!=RATE or len(wav)%FRAMES or voice.shape!=(len(wav),) or not np.isfinite(voice).all() or np.max(abs(voice))>1:
            p.error('focus requires a finite mono waveform matching the room recording')
        voice = np.roll(voice,64)
        voice[:64]=0
    audio = Audio(mic=args.mic, playback=not args.no_play)
    args.capture.mkdir(parents=True, exist_ok=True)
    blocks = int(np.ceil(args.seconds*RATE/FRAMES))
    counters = dict(sent=0, received=0, silent_blocks=0, bit_exact_blocks=0,
                    seq_errors=0, source_loops=0)
    stats = {}
    done = threading.Event()
    def read_stats():
        while not done.is_set():
            try:
                if args.host in ('127.0.0.1', 'localhost') and args.port == DEV.audio:
                    stats.update(DEV.read_stats(timeout=1))
                else:
                    with urllib.request.urlopen(f'http://{args.host}:{args.port+1}/stats', timeout=1) as r:
                        stats.update(json.load(r))
            except Exception as e:
                stats['http_error'] = str(e)
            done.wait(1)
    threading.Thread(target=read_stats, daemon=True).start()
    delays, intervals = [], []
    sent_samples = {}
    def next_block():
        if args.mic:
            return audio.input.get(timeout=3)
        return read_loop(wav,counters)
    started = time.monotonic()
    error = None
    try:
        with socket.create_connection((args.host,args.port+(2 if args.focus else 0)),timeout=args.io_timeout) as sock, \
                sf.SoundFile(args.capture/'in.wav', 'w', RATE, CHANNELS, subtype='FLOAT') as fi, \
                sf.SoundFile(args.capture/'out.wav','w', RATE, CHANNELS, subtype='FLOAT') as fo, \
                (args.capture/'timing.csv').open('w') as ft:
            sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
            writer = csv.writer(ft)
            writer.writerow(['seq','host_send_ns','host_receive_ns','round_trip_ms'])
            def send_one():
                seq = counters['sent']
                a = next_block()
                payload = a.astype('<f4',copy=False).tobytes()
                host_ns = time.monotonic_ns()
                extra=b''
                if voice is not None:
                    start=seq*FRAMES%len(voice)
                    extra=voice[start:start+FRAMES].astype('<f4').tobytes()
                    if len(extra)!=FRAMES*4:raise ValueError('Use complete 96-frame focus blocks')
                sock.sendall(HEADER.pack(seq,host_ns)+payload+extra)
                fi.write(a)
                sent_samples[seq] = payload
                counters['sent'] += 1
            for _ in range(min(args.in_flight,blocks)):
                send_one()
            last = None
            while counters['received'] < blocks:
                packet = receive(sock,PACKET_BYTES)
                now = time.monotonic_ns()
                seq, host_ns = HEADER.unpack_from(packet)
                if seq != counters['received']:
                    counters['seq_errors'] += 1
                    raise RuntimeError(f'nonconsecutive returned seq={seq}, expected={counters["received"]}')
                payload = packet[HEADER.size:]
                a = np.frombuffer(payload,dtype='<f4').reshape(FRAMES,CHANNELS)
                counters['silent_blocks'] += int(not np.any(a))
                counters['bit_exact_blocks'] += int(payload == sent_samples.pop(seq))
                if not np.isfinite(a).all():
                    raise RuntimeError(f'nonfinite returned samples at seq {seq}')
                fo.write(a)
                audio.play(a)
                delay = (now-host_ns)/1e6
                delays.append(delay)
                if last is not None:
                    intervals.append((now-last)/1e6)
                last=now
                writer.writerow([seq,host_ns,now,f'{delay:.6f}'])
                counters['received'] += 1
                if counters['sent'] < blocks:
                    send_one()
                if counters['received']%167 == 0:
                    print(json.dumps(dict(counters,elapsed_s=round(time.monotonic()-started,3),
                                          last_rtt_ms=round(delay,3),
                                          guest={k:stats.get(k) for k in ('miss_host','miss_ai','silent_blocks','restarts')},
                                          playback_underruns=audio.play_underruns)),flush=True)
    except BaseException as e:
        error = repr(e)
        raise
    finally:
        done.set()
        audio.close()
        if wav:
            wav.close()
        summary = dict(counters,packet_window=args.in_flight,seconds_captured=counters['received']*FRAMES/RATE,
                       elapsed_s=time.monotonic()-started,playback_enabled=not args.no_play,
                       mic=args.mic,playback_drops=audio.play_drops,
                       playback_underruns=audio.play_underruns,mic_drops=audio.mic_drops,
                       audio_statuses=audio.statuses,error=error,guest=stats)
        if delays:
            summary['host_round_trip_ms'] = dict(median=float(np.median(delays)),
                                               p99=float(np.percentile(delays,99)),max=max(delays),min=min(delays))
            summary['host_return_interval_ms'] = dict(median=float(np.median(intervals)),max=max(intervals))
        (args.capture/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        print(json.dumps(summary,indent=2),flush=True)

if __name__ == '__main__':
    main()
