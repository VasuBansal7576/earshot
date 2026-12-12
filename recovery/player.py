"""Index exact DEFLATE members of the evidence ZIPs. No second set of audio exports."""

import argparse
import io
import re
import struct
import zlib
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np

from evidence import INDEX, SIZE, read, unpack, member
from sources import PUBLIC, ROOT, ALL, k

VIEW = ROOT / "site/listen/return.json"
PAGE = ROOT / "site/return.html"


def difference(entry, raw, steady):
    """Post-study waveform check. Include the first crossfade back in the middle."""
    start, after = entry["start"], entry["back"] + 1
    assert 0 < start < after < 1000
    assert after - 1 - start == entry["raw"] + entry["backup"]
    # Use identical sample scales and timings. Do not compare playback gains.
    a = np.frombuffer(raw, "<f4").reshape(1000, 192).astype(float)
    b = np.frombuffer(steady, "<f4").reshape(1000, 192)
    e = np.square(a - b).sum(1)
    total = e.sum()
    peak = int(e.argmax()) if total else None
    return {
        "start": start, "main": after - 1, "largest": peak,
        "before": round(float(e[:start].sum()/total), 8) if total else None,
        "during": round(float(e[start:after].sum()/total), 8) if total else None,
        "after": round(float(e[after:].sum()/total), 8) if total else None,
        "different_after": int(np.count_nonzero(e[after:])),
    }


def controls():
    # Eight blocks of unit total energy. Include the boundaries on both sides.
    base = np.zeros((1000, 192), dtype="<f4")
    x = base.copy()
    x[[9, 10, 11, 12, 13, 14, 15, 16]] = .125
    event = dict(start=10, back=13, raw=0, backup=3)
    test = difference(event, x, base)
    assert test == dict(start=10, main=13, largest=9, before=.125, during=.5,
                        after=.375, different_after=3)
    x[14:] = 0
    x[13] *= 2
    test = difference(event, x, base)
    assert test["largest"] == 13 and test["different_after"] == 0
    assert difference(event, base, base)["largest"] is None


def positions(blob, boot):
    meta, tracks = unpack(blob)
    references = {r["name"]: r for r in boot["records"]}
    assert len(references) == len(ALL)
    clips = {}
    with ZipFile(io.BytesIO(blob)) as z:
        for key, raw in tracks.items():
            name, other = member(key)
            item = z.getinfo(name)
            start = item.header_offset
            assert item.compress_type == ZIP_DEFLATED and item.file_size == SIZE
            assert blob[start:start+4] == b"PK\x03\x04"
            start += 30 + sum(struct.unpack_from("<HH", blob, start + 26))
            body = blob[start:start+item.compress_size]
            assert zlib.decompress(body, wbits=-15) == z.read(name)
            entry = references[key]
            assert k.sha(raw) == meta["takes"][key]["output"] == entry["output"]
            clips[key] = {
                "at": start, "length": len(body), "digest": k.sha(body),
                "signal": entry["output"], "reference": other,
                "db": entry["change"], "verified": entry["verified"],
                "request": entry.get("at_ms"), "delay": entry.get("return_ms"),
                "backup": entry.get("backup"), "raw": entry.get("raw"),
                "replay": entry["context"], "late": len(entry["late"]),
                "window": difference(entry, raw, tracks[other]) if other else None,
            }
    return clips


def render():
    data = read(INDEX)
    boots = []
    for boot in data["boots"]:
        name = f"boot-{boot['boot']}.zip"
        blob = (PUBLIC / name).read_bytes()
        assert k.sha(blob) == boot["archive"]
        boots.append(dict(
            path="../docs/evidence/field/recovery/" + name, bytes=len(blob), digest=k.sha(blob),
            enabled=boot["enabled"], id=boot["boot"], clips=positions(blob, boot),
            metrics=boot["metrics"],
        ))
    cases = []
    ledger = k.ledger()
    for i, db, tick in ALL:
        if not tick:
            continue
        uid = next(t["source_info"]["speaker_id"] for t in ledger[i]["scene"]["sources"]
                   if t["id"] == "target_speech")
        assert str(uid).isdigit()
        cases.append(dict(name=k.name(i, db, tick), reader=str(uid), db=db, tick=tick, example=i==14))
    return k.as_json(dict(study=k.sha(INDEX.read_bytes()), cases=cases, boots=boots, pairs=data["pairs"],
                          listening=data["listening"]))


def build(publish):
    controls()
    raw = render()
    stamp = k.sha(raw)
    if publish:
        k.put(VIEW, raw)
        text = PAGE.read_text().replace('data-proof="PENDING"', f'data-proof="{stamp}"')
        PAGE.write_text(text)
    assert VIEW.read_bytes() == raw
    assert re.findall(r'data-proof="([^"]*)"', PAGE.read_text()) == [stamp]
    print("Verified all 144 browser offsets, raw DEFLATE members and full sample digests.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--publish", action="store_true")
    group.add_argument("--check", action="store_true")
    build(parser.parse_args().publish)
