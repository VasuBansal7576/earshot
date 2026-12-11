"""Fetch pinned public checkpoints locally. Verify before loading and never publish the weights."""
import hashlib,urllib.request
from pathlib import Path
DEST=Path(__file__).resolve().parent/'out/voice'
FILES={
 'speaker.onnx':('onnx-community/wespeaker-voxceleb-resnet34-LM/resolve/6a61a1833ff2583aabeba044f5c8221f00b67ceb/onnx/model.onnx','3955447b0499dc9e0a4541a895df08b03c69098eba4e56c02b5603e9f7f4fcbb'),
 'sepformer.onnx':('codebucketsolutions/sepformer-libri2mix-onnx/resolve/f8c3c60de6155dbe3828717ac89db246bd792d07/sepformer.onnx','57c178deed0aa6001a17d28f69178f0d8fdec730abb46b7cc6fbcc8e62f0df64')}
def verified(path):
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==FILES[path.name][1]
if __name__=='__main__':
    DEST.mkdir(parents=True,exist_ok=True)
    for name,(url,digest) in FILES.items():
        path=DEST/name
        if verified(path):continue
        tmp=path.with_suffix('.part')
        urllib.request.urlretrieve('https://huggingface.co/'+url,tmp)
        if hashlib.sha256(tmp.read_bytes()).hexdigest()!=digest:raise ValueError('Checkpoint mismatch')
        tmp.replace(path)
