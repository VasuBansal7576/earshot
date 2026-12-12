"""Exercise the actual QNX wire, isolation, monitor fallback and remote controls.
Synthetic data only. No microphone, speaker, system audio or physical listeners.
"""
import hashlib
import json
import socket
import struct
import subprocess
import time
from datetime import datetime, timezone
import numpy as np
from acceptance import ROOT, SSH, stats
from fault_session import FaultSession
from socket_client import ws_connect, ws_send_text, wait_for

E = ROOT / "bridge/out/guest-contract"
FRAME = struct.Struct("<QQ192f")


def until(pred, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        state = stats()
        if pred(state):
            return state
        time.sleep(.025)
    raise TimeoutError("Guest state transition")


def stream(source, first=0, focus=None):
    """Send a finite recording. The sequence can deliberately start away from zero."""
    data = np.asarray(source, dtype="<f4").reshape(-1,192)
    port = 7002 if focus is not None else 7000
    with socket.create_connection(("127.0.0.1",port),timeout=3) as connection:
        packets = connection.makefile("rb")
        output = []
        def send(i):
            payload = FRAME.pack(first+i, 5000+i, *data[i])
            if focus is not None:
                payload += np.asarray(focus[i], dtype="<f4").tobytes()
            connection.sendall(payload)
        for i in range(min(4,len(data))):
            send(i)
        for i in range(len(data)):
            seq, stamp, *samples = FRAME.unpack(packets.read(FRAME.size))
            assert (seq,stamp)==(first+i,5000+i)
            output.append(samples)
            if i+4 < len(data):
                send(i+4)
        packets.close()
    until(lambda s:not s["streaming"])
    y = np.asarray(output,dtype=np.float32)
    assert np.isfinite(y).all() and np.max(abs(y)) <= 10**(-6/20)
    return y


def pause_monitor(source):
    """Ensure independent restoration during a bounded monitor interruption."""
    # Resume even if the host process exits. Validate our own exact process
    # and stay on the loopback-only development guest.
    cmd = """cd /data/earshot || exit 1
pid=$(cat run/earshot-safety.pid)
case "$pid" in ''|*[!0-9]*) exit 2;; esac
test "$pid" -gt 1 && test "$(cat /proc/$pid/exefile)" = /data/earshot/./earshot-safety || exit 3
kill -STOP "$pid" || exit 4
trap 'kill -CONT "$pid"' EXIT HUP INT TERM
echo PAUSED
sleep 1
"""
    proc = subprocess.Popen(SSH+[cmd],stdout=subprocess.PIPE,text=True)
    try:
        assert proc.stdout.readline().strip() == "PAUSED"
        result = stream(source)
    finally:
        if proc.wait(timeout=8):
            raise RuntimeError("Could not verify monitor recovery")
    return result


def main():
    if not __debug__:
        raise SystemExit("Run the guest checks with assertions enabled")
    initial = stats()
    assert initial["engine"]=="onnxruntime" and not initial["streaming"]
    assert initial["safety_engine"]==initial["pipeline"]=="core_real"
    assert initial["high_res_timer"]==1
    report = dict(high_res_timer=True)
    ws = ws_connect("127.0.0.1",7001)
    def send(payload, check):
        ws_send_text(ws,json.dumps(payload))
        return wait_for(ws,lambda s:s.get("t")=="stats" and check(s))[0]
    def reset():
        send(dict(t="tracks",value="off"),lambda s:not s["tracks"])
        send(dict(t="fit",profile="normal"),lambda s:s["profile"]=="normal")
        send(dict(t="preset",name="cafe"),lambda s:s["preset"]=="cafe")
    control = FaultSession(7001)
    audio = np.zeros((64,192),np.float32)
    t = np.arange(len(audio)*96)/16000
    audio[:,::2] = (.05*np.sin(2*np.pi*287*t)).reshape(-1,96)
    audio[:,1::2] = -.45*audio[:,::2]
    try:
        reset()
        one = stream(audio[:1], 42)
        assert np.array_equal(one[0,:128], np.zeros(128)) and np.array_equal(one[0,128:], audio[0,:64])
        report["single_packet"] = True
        # Both streams use adjacent sequence numbers. Samples and the
        # focused-voice flag must never cross a connection boundary.
        silence = np.zeros_like(audio)
        for profile in ["normal","moderate","sloping","mild"]:
            send(dict(t="fit",profile=profile), lambda s:s["profile"]==profile)
            stream(audio[:32],100,np.full((32,96),.1))
            y = stream(silence[:12],132)
            assert not np.any(y) and not stats()["focused"]
            report[profile+"_leaked_samples"] = int(np.count_nonzero(y))
        reset()
        damaged=audio.copy()
        damaged[0,8]=np.nan
        damaged[1,5]=np.inf
        damaged[2,10]=1e30
        bad = np.zeros((64,96),dtype=np.float32)
        bad[:,1]=np.nan
        stream(damaged, focus=bad)
        report["repaired_invalid_blocks"] = stats()["invalid_input"]-initial["invalid_input"]
        assert report["repaired_invalid_blocks"] == 3
        send(dict(t="set",g_voice_db=-60,g_rest_db=-60),
             lambda s:s["g_voice_db"]==s["g_rest_db"]==-60)
        # A healthy monitor allows the requested mute on healthy workers.
        muted = stream(audio)
        report["muted_blocks"] = int((np.max(abs(muted),axis=1)==0).sum())
        assert report["muted_blocks"]>32
        before = stats()["safety_missing"]
        raw = pause_monitor(audio)
        error = float(np.max(abs(raw.reshape(-1)[192:] - audio.reshape(-1)[64:-128])))
        report["monitor_paused"] = dict(measured_blocks=len(raw),
              missing_decisions=stats()["safety_missing"]-before, stereo_max_error=error,
              output_sha256=hashlib.sha256(raw).hexdigest())
        assert error < 1e-6 and report["monitor_paused"]["missing_decisions"] >= len(raw)
        time.sleep(.18)
        before = stats()["safety_missing"]
        muted = stream(audio)
        assert stats()["safety_missing"]==before and (np.max(abs(muted),axis=1)==0).sum()>32
        report["monitor_resumed"]=True
        reset()
        report["faults"]=[]
        for action,seconds in (("hang",.1),("hang",.625),("kill_small",0),("kill",0)):
            trial=control.request(action,seconds,stats())
            report["faults"].append(trial)
            assert trial["rc"]==0,trial
        report["sessions"]=stats()["source_sessions"]-initial["source_sessions"]
        print(json.dumps(report,indent=2))
        E.mkdir(parents=True,exist_ok=True)
        path = E / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ.json")
        with path.open("x") as recording:
            recording.write(json.dumps(report,indent=2)+"\n")
        print("Saved", path)
    finally:
        control.close()
        reset()
        ws.close()


if __name__=="__main__":
    main()
