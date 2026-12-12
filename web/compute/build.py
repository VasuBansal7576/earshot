"""Build an interactive time-budget comparison from four complete QNX recordings."""
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"qnx"))
from timing_archive import FORMAT
from timing_run import BLOCKS,LANES,timing

F=ROOT/"docs/evidence/field/native"
SITE=ROOT/"site/compute.html"
UNIT_NS=50000
LIMITS=np.arange(0,6_000_001,UNIT_NS,dtype=np.int64)


def read(file):
    return json.loads(file.read_text())


def distribution(ns,reference):
    values=np.asarray(ns,dtype=np.int64)
    summary=timing(values)
    assert summary==reference
    # An exact tie counts as on time. Durations beyond 6 ms remain in the
    # population, including on the rightmost stop.
    counts=len(values)-np.searchsorted(np.sort(values),LIMITS,side="right")
    assert counts[-1]==summary["over_6ms"]
    return {**summary,"over":counts.tolist()}


def record(label):
    data=read(F/(label+".json"))
    archive=(F/(label+".ns.gz")).read_bytes()
    assert data["replay"]=={"format":FORMAT,"sha256":hashlib.sha256(archive).hexdigest()}
    header,body=gzip.decompress(archive).split(b"\n",1)
    info=json.loads(header)
    assert info["format"]==FORMAT and info["blocks"]==BLOCKS==105000
    assert data["session"]==info["session"] and data["output_ticks"]==info["ticks"]
    raw=np.frombuffer(body,offset=20*info["ticks"],dtype="<i4").reshape(9,BLOCKS)
    assert LANES[1:]==("SMALL","BIG") or list(LANES[1:])==["SMALL","BIG"]
    result={}
    for j,lane in enumerate(LANES[1:]):
        delay,step,write=raw[j*3:j*3+3].astype(np.int64)
        good=step>=0
        assert np.array_equal(delay>=0,good) and np.array_equal(write>=0,good)
        assert (~good).sum()==data["without_worker_result"][lane]
        values=step[good]
        result[lane]={
            "first":distribution(values[:100000],data["model_compute"][lane]),
            "all":distribution(values,data["model_compute_all"][lane]),
            "ready":distribution((step+delay+write)[good],data["arrival_to_worker_ready"][lane]),
        }
    return result


def dataset():
    rows=["1-ort","2-neon","3-neon","4-ort"]
    summary=read(F/"summary.json")
    groups=summary["recordings"]
    assert [r["trial"] for r in groups]==rows
    assert summary["favorable"]==all(summary["criteria"].values())
    assert len(groups)==4
    for row in groups:
        row["times"]=record(row["trial"])
        for name,lane in [("main","BIG"),("backup","SMALL")]:
            series=row["times"][lane]
            assert row[name+"_ms"]==series["first"]["p99_ms"]
            assert row[name+"_all_ms"]==series["all"]["p99_ms"]
            assert row[name+"_missing"]==BLOCKS-series["all"]["n"]
            assert row[name+"_late"]==series["all"]["over"][-1]
    summary["step_ms"]=UNIT_NS/1e6
    # Natural names and units only. Do not include the runs' local paths or
    # environment details in the static, pasteable report.
    models=read(F/"steps.json")["results"]
    summary["parity"]={name:measures["native"] for name,measures in models.items()}
    return summary


def render(data, standalone):
    css=(HERE/"report.css").read_text()
    script=(HERE/"report.js").read_text()
    raw=json.dumps(data,separators=(",",":"),allow_nan=False)
    assert "<" not in raw
    text=(HERE/"template.html").read_text()
    # The standalone version can be copied by itself without broken links.
    if standalone:
        for key in ("navigation","references"):
            a=text.index("<!-- "+key+" -->")
            b=text.index("<!-- /"+key+" -->",a)
            text=text[:a]+text[b:]
    else:
        text=text.replace("<!-- navigation -->","").replace("<!-- references -->","")
    html=text.replace("@@css@@",css).replace("@@js@@",script).replace("@@data@@",raw)
    assert "@@" not in html and "/Users/" not in html and "/private/" not in html
    return html


def controls():
    v=np.array([0,1,2,3_000_000,3_000_001,6_000_000,6_000_001,24_000_000])
    result=distribution(v,timing(v))
    assert result["over"][0]==7 and result["over"][60]==4 and result["over"][120]==2
    print("PASS exact deadline, over-budget and outlier checks")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--publish",action="store_true")
    group.add_argument("--check",action="store_true")
    group.add_argument("--controls",action="store_true")
    group.add_argument("--standalone",type=Path)
    args=parser.parse_args()
    if not __debug__:
        parser.error("Assertions are required")
    controls()
    if args.controls:
        raise SystemExit(0)
    html=render(dataset(),bool(args.standalone))
    if args.check:
        assert SITE.read_text()==html
    elif args.standalone:
        with args.standalone.open("x") as file:
            file.write(html)
    else:
        SITE.write_text(html)
    print("Compared all four QNX recordings at every 50 microseconds, third window includes dispatch.")
