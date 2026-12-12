"""Build tensor byte ranges and Fourier constants. Never distribute trained parameters."""
from pathlib import Path
import hashlib
import json
import struct
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'site/listen/models'
MODELS = ROOT / 'models'
PUBLISHER = 'https://huggingface.co/ooshyun/fine_grained_soundscape_control/resolve/'
REVISION = '5197565959392e3a56376908cfb4a984c0f7c768'
CHECKPOINTS = {
    'small': '38e9c07a39d9a0f4aa93367c5742c5bc22cf1dc8f5d37a3c45acf8a5a93c455f',
    'big': 'f31c74014305e5e862c03ba92ed46e9f9fb606b6d1acab7b6cbfb7928e9a1e87',
}
FOURIER = 'ee9260225a028a995a60a26aac301b9eea0c4cd7e425fc8592c3eb980cc6cf3f'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def layout(name):
    relative = f'downloads/{name}/checkpoints/last.pt'
    source = MODELS / relative
    flavor = 'large' if name == 'big' else 'small'
    tag = f'tfgridnet_{flavor}_snr_ctl_v2_1ch_1spk_1out_20000samples_20sounds_16000sr_96chunk_film_all_except_first_onflight'
    url = PUBLISHER + REVISION + '/' + tag + '/checkpoints/last.pt'
    meta,blob,_ = describe(name, source, url, CHECKPOINTS[name])
    head = int.from_bytes(blob[40:44], 'little')
    (DEST / 'fourier.dft').write_bytes(blob[meta['constants_at']:])
    (DEST / (name+'.layout')).write_bytes(blob[:head])
    return meta


def describe(name, source, url, expected):
    checkpoint = source.read_bytes()
    assert sha(checkpoint) == expected
    # Read only the stored numeric arrays. Ignore the Python pickle entirely.
    arrays, stored = {}, []
    with zipfile.ZipFile(source) as z:
        for item in z.infolist():
            if '/data/' not in item.filename:
                continue
            assert item.compress_type == zipfile.ZIP_STORED
            sizes = struct.unpack_from('<HH', checkpoint, item.header_offset + 26)
            offset = item.header_offset + 30 + sum(sizes)
            block = checkpoint[offset:offset+item.file_size]
            assert block == z.read(item)
            arrays.setdefault(sha(block),offset)
            stored.append((offset,offset+item.file_size))
    stem = MODELS / 'c_infer' / (name + '.weights')
    desc = json.loads(stem.with_suffix('.weights.json').read_text())
    blob = stem.read_bytes()
    assert sha(blob) == desc['blob_sha256'] and desc['checkpoint_sha256'] == sha(checkpoint)
    tensors = desc['tensors']
    assert [t['name'] for t in tensors[-5:]] == ['dft_r','dft_i','idft_r','idft_i','window']
    head = 64 + len(tensors)*160
    constants_at = head + 4*tensors[-5]['float_offset']
    constants = blob[constants_at:]
    assert sha(constants) == FOURIER
    direct, transpose = [], []
    visited = {}
    for t in tensors[:-5]:
        label = t['name']
        start = head+4*t['float_offset']
        size = 4*t['count']
        if label.endswith('.T'):
            source_at,shape = visited[label[:-2]]
            assert shape[::-1] == t['shape'] and len(shape) == 2
            transpose.append([source_at,start,*shape])
        else:
            values = blob[start:start+size]
            pointer = arrays.get(sha(values))
            if pointer is None:  # Several LSTM parameters can share a storage.
                pointer = checkpoint.find(values)
                assert any(lo <= pointer and pointer+size <= hi for lo,hi in stored)
            direct.append([pointer,start,size])
            visited[label] = start,t['shape']
    meta = dict(url=url, bytes=len(checkpoint), sha256=sha(checkpoint), blob_bytes=len(blob),
                blob_sha256=sha(blob), constants_at=constants_at, direct=direct, transpose=transpose)
    print(name, len(direct), 'source arrays and', len(transpose), 'matrix transposes')
    return meta,blob,tensors


if __name__ == '__main__':
    DEST.mkdir(parents=True, exist_ok=True)
    maps = {key:layout(key) for key in CHECKPOINTS}
    (DEST/'manifest.json').write_text(json.dumps(maps, separators=(',',':'))+'\n')
