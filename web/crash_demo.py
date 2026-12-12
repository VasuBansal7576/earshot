"""Match delivered, unmodified QNX stereo PCM to its kernel and decision trace."""
from pathlib import Path
from shutil import copyfile
import csv
import hashlib
import json
import sys

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'qnx'))
from source_trace import last_session
LISTEN = ROOT/"site/listen"
OUT = LISTEN/"crash"
EVIDENCE = ROOT/"docs/evidence/field"
SPEECH = "260-123288-0011"
FREQ = 16000
BLOCK = 96
# Approximate phrase boundaries in the dry reference. The scheduler trace and
# the returned samples, not the transcript, determine the handoff location.
WORDS = "But if we have now ceased to advance, why do we yet leave that sail loose, which at the first shock of the tempest may capsize us in a moment?".split()
ONSET = [0,.62,.72,.84,1,1.3,1.64,1.86,2.76,2.88,3.04,3.18,3.34,3.62,3.90,4.20,5,5.14,5.26,5.42,5.6,6.02,6.24,6.36,6.82,7.16,7.72,7.92,8.04,8.16]
ENDS = {7:2.22, 15:4.50, 29:8.34}
assert len(WORDS)==len(ONSET)


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def stereo(path):
    x, rate = sf.read(path,dtype="float32",always_2d=True)
    assert x.shape[1]==2 and rate==FREQ and np.isfinite(x).all()
    return x


def clip(name,take):
    d=ROOT/"bridge/out"/name
    summary=read(d/"summary.json")
    assert summary["sent"]==summary["received"]==1400 and not summary["seq_errors"]
    assert not summary["error"] and not summary["mic"] and summary["guest"]["engine"]=="onnxruntime"
    sync=read(d/"sync.json")
    action=sync["action"]
    assert action["action"]==1 and action["rc"]==0 and action["pid"]!=sync["new_pid"]
    marker=action["requested_ns"]
    x,y=stereo(d/"in.wav"),stereo(d/"out.wav")
    assert x.shape==y.shape==(1400*BLOCK,2)
    assert np.array_equal(x,stereo(ROOT/"world/out/talk_with_friend/mix_binaural.wav")[:len(x)])
    logs=[json.loads(line) for line in (d/"output.jsonl").read_text().splitlines()]
    logs=last_session(logs,1400)
    assert all(b["id"]==a["id"]+1 for a,b in zip(logs,logs[1:]))
    rows=[r for r in logs if not r["host_repeat"]]
    assert [r["seq"] for r in rows]==list(range(1400))
    peak=np.max(np.abs(y.reshape(1400,-1)),axis=1)
    error=np.max(np.abs(peak-[r["peak"] for r in rows]))
    assert error<1e-6 and peak.max()<.501188 and np.count_nonzero(peak==0)==summary["silent_blocks"]
    assert np.count_nonzero(peak)==1400
    lanes=("RAW","SMALL","BIG")
    steps="".join(str(r["ladder"]) for r in rows)
    stop=min(range(1400),key=lambda i:abs(rows[i]["finish_ns"]-marker))
    first=next(i for i in range(stop-1,stop+20) if steps[i]!="2")
    last=next(i for i in range(first,1400) if steps[i]=="2")
    assert steps[first-1]=="2" and "1" in steps[first:last]
    dispatch="word-dispatch.json" if take=="word" else "field-dispatch.json"
    kernel="word_kernel.json" if take=="word" else "crash_kernel.json"
    trace=read(LISTEN/dispatch)
    assert trace["pids"]==[action["pid"],sync["new_pid"]]
    assert trace["received"]==1400
    assert any(e["name"]=="BIG thread died" for e in read(EVIDENCE/kernel)["traceEvents"])
    plotted=[]
    for r in logs:
        t=(r["finish_ns"]-marker)/1e3
        if -300000<t<900000:
            plotted.append([round(t,2),r["seq"],lanes[r["ladder"]],r["peak"],r["host_repeat"]])
    assert plotted==trace["blocks"]
    # The SMA/return block boundary is exact. Request time in the compressed
    # audio timeline is interpolated between its two surrounding finish stamps.
    j=next(i for i,r in enumerate(rows) if r["finish_ns"]>marker)
    a,b=rows[j-1]["finish_ns"],rows[j]["finish_ns"]
    requested=(j-1+(marker-a)/(b-a))*.006
    offsets=[(r["finish_ns"]-marker)/1e6 for r in rows]
    csvname=take+"-blocks.csv"
    with (EVIDENCE/csvname).open("w") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(["sequence","sample_offset","arrival_ns","finish_ns","finish_vs_request_ms",
                         "lane","monitor","abs_peak","limiter_db"])
        for i,r in enumerate(rows):
            writer.writerow([i,i*BLOCK,r["arrival_ns"],r["finish_ns"],round(offsets[i],6),lanes[r["ladder"]],
                             r["safety"],r["peak"],r["gr_db"]])
    files={}
    for which in ("in","out"):
        file=OUT/(take+"-"+which+".wav")
        copyfile(d/(which+".wav"),file)
        files[which]={"path":"listen/crash/"+file.name,"sha256":digest(file)}
    word_id=next((k for k in range(len(WORDS)) if ONSET[k]<=requested<ENDS.get(k,ONSET[k+1] if k+1<len(ONSET) else 8.34)),None)
    data=dict(id=take,speech=SPEECH,dispatch=dispatch,kernel=kernel,records=csvname,files=files,
              first=first,last=last,small=steps[first:last].count("1"),raw=steps[first:last].count("0"),
              pids=trace["pids"],death_us=trace["death_us"],clock_drift_ns=trace["drift_ns"],
              sequence=steps,marker_s=round(requested,6),word_index=word_id,first_ms=round(offsets[first],5),
              restored_ms=round(offsets[last],5),sent=summary["sent"],received=len(steps),
              held=len(logs)-len(rows),over_12ms=int((np.diff([r["finish_ns"] for r in logs])>12000000).sum()),
              max_interval_ms=round(float(max(np.diff([r["finish_ns"] for r in logs])))*1e-6,6),
              silent=summary["silent_blocks"],peak_error=float(error),hashes={
                  "dispatch":digest(LISTEN/dispatch),"kernel":digest(EVIDENCE/kernel),
                  "csv":digest(EVIDENCE/csvname),"log":digest(d/"output.jsonl"),"sync":digest(d/"sync.json")})
    print(name,requested,WORDS[word_id] if word_id is not None else "pause",first,last-1,data["small"],data["raw"],data["held"])
    return data


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    takes=[clip("field-kill","pause")]
    if (ROOT/"bridge/out/field-word/sync.json").is_file():
        takes.insert(0,clip("field-word","word"))
    transcript=[[v,t,ENDS.get(i,ONSET[i+1] if i+1<len(WORDS) else 8.34)] for i,(v,t) in enumerate(zip(WORDS,ONSET))]
    payload={"takes":takes,"words":transcript}
    (OUT/"index.json").write_text(json.dumps(payload,separators=(",",":"))+"\n")
    (EVIDENCE/"handoff.json").write_text(json.dumps(payload,indent=2)+"\n")
