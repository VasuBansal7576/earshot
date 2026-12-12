"""Keep a single five-output checkpoint. Expose its extra four heads to the speech runner."""

import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import voice_layout as v

URL = (
    v.PUBLISHER
    + v.REVISION
    + (
        "/tfgridnet_large_snr_ctl_v2_5ch_5spk_5out_20000samples_20sounds_"
        "16000sr_96chunk_film_all_except_first_onflight/checkpoints/last.pt"
    )
)
CHECKPOINT = "59545e7cfb1299771ea29088c12160be4bef340b9aca0c05aacafded3691a342"


def split(meta, blob, tensors):
    # Keep the first real/imaginary pair in the original format. The four remaining
    # pairs share the same neural features. Each gets its own overlap history in C.
    n = len(tensors)
    head = 64 + n * 160
    more = 320
    out = bytearray(blob[:head] + bytes(more) + blob[head:])
    assert struct.unpack_from("<I", blob, 44)[0] == 110280
    struct.pack_into("<I", out, 32, n + 2)
    struct.pack_into("<II", out, 40, head + more, 110280 - 4 * 320)
    direct = {dst: (src, count) for src, dst, count in meta["direct"]}
    copies = []
    for idx, kind in enumerate(("weight", "bias")):
        name = "tfgridnet.deconv." + kind
        pos = next(i for i, t in enumerate(tensors) if t["name"] == name)
        desc = tensors[pos]
        rows, inner = (32, 9) if idx == 0 else (1, 1)
        row = 10 * inner * 4
        offset = desc["float_offset"]
        start = head + offset * 4
        src, size = direct.pop(start)
        assert size == row * rows
        left = 0
        for part, width in enumerate((2, 8)):
            shape = [32, width, 3, 3] if kind == "weight" else [width]
            entry = pos if part == 0 else n + idx
            key = name if part == 0 else "other." + kind
            each = inner * width * 4
            dest = start + more + left * rows
            struct.pack_into(
                "<112sI5IQQ8x",
                out,
                64 + entry * 160,
                key.encode(),
                len(shape),
                *(shape + [0] * (5 - len(shape))),
                (dest - head - more) // 4,
                each * rows // 4,
            )
            for r in range(rows):
                before = start + r * row + left
                after = dest + r * each
                out[after : after + each] = blob[before : before + each]
                copies.append([src + r * row + left, after, each])
            left += each
        assert left == row
    meta["direct"] = [[src, dst + more, count] for dst, (src, count) in direct.items()] + copies
    meta["transpose"] = [[a + more, b + more, r, c] for a, b, r, c in meta["transpose"]]
    meta["constants_at"] += more
    meta["blob_bytes"] = len(out)
    meta["blob_sha256"] = v.sha(out)
    assert v.sha(out[meta["constants_at"] :]) == v.FOURIER
    return bytes(out[: head + more])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    model = v.MODELS / "downloads/big5/checkpoints/last.pt"
    meta, blob, tensors = v.describe("big5", model, URL, CHECKPOINT)
    header = split(meta, blob, tensors)
    # Only structural information and file hashes leave this helper.
    assert len(header) == 64 + 160 * (2 + len(tensors))
    outputs = {
        "big5.layout": header,
        "big5.json": (json.dumps(meta, separators=(",", ":")) + "\n").encode(),
    }
    for name, raw in outputs.items():
        dest = v.DEST / name
        if args.check:
            assert dest.read_bytes() == raw
        else:
            dest.write_bytes(raw)
        print(name, len(raw), v.sha(raw))
    print(meta["blob_bytes"], meta["blob_sha256"])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Validation required")
    main()
