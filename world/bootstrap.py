"""Create the scene generator's private asset tree from public sources. Never overwrite mismatching originals."""
from pathlib import Path
import json,hashlib,subprocess,tarfile,urllib.request,shutil,wave
ROOT=Path(__file__).resolve().parent
META=json.loads((ROOT/'source_manifest.json').read_text())
ASSETS=ROOT/'assets'
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def download(path,url,key=None):
    expect=META['sha256'][key or str(path.relative_to(ROOT))]
    if path.exists():
        if digest(path)!=expect:raise ValueError(f'Existing input differs from manifest: {path}')
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.part')
    with urllib.request.urlopen(url,timeout=90) as reply,temp.open('wb') as f:shutil.copyfileobj(reply,f)
    if digest(temp)!=expect:raise ValueError(f'Unexpected asset hash: {url}')
    temp.replace(path)
def preview(source, dest, clip_id):
    """Recreate the original mono preview, including its ninety-second upper bound."""
    record = META["decoded"][clip_id]
    if not 0 < record["frames"] <= 90 * 16000:
        raise ValueError("Unexpected Freesound preview length")
    if source.is_symlink() or dest.is_symlink() or source.resolve() == dest.resolve():
        raise ValueError("Use distinct private preview paths")
    if dest.exists():
        with wave.open(str(dest), "rb") as audio:
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getnframes()) != (
                1, 2, 16000, record["frames"]
            ):
                raise ValueError(f"Preserved a different preview at {dest}. Use a fresh directory.")
            raw = audio.readframes(record["frames"])
    else:
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-nostdin", "-i", source, "-ac", "1", "-ar", "16000",
            "-t", "90", "-c:a", "pcm_s16le", "-f", "s16le", "-"
        ])
    if len(raw) != record["frames"] * 2 or hashlib.sha256(raw).hexdigest() != record["pcm_s16le"]:
        raise ValueError(f"Decoded samples differ for {clip_id}. Verify the decoder and input.")
    if not dest.exists():
        with dest.open("xb") as output, wave.open(output, "wb") as audio:
            audio.setnchannels(1)
            audio.setframerate(16000)
            audio.setsampwidth(2)
            audio.writeframes(raw)


def main():
    archive=ROOT.parent/'models/downloads/test-clean.tar.gz'
    download(archive,'https://www.openslr.org/resources/12/test-clean.tar.gz','test-clean.tar.gz')
    corpus=ASSETS/'librispeech'
    if not (corpus/'LibriSpeech/test-clean').exists():
        corpus.mkdir(parents=True,exist_ok=True)
        with tarfile.open(archive,'r:gz') as f:f.extractall(corpus,filter='data')
    if len(list((corpus/'LibriSpeech/test-clean').glob('*/*/*.flac')))!=2620:
        raise ValueError('Incomplete LibriSpeech extraction')
    cipic='https://raw.githubusercontent.com/amini-allight/cipic-hrtf-database/master/'
    for item in ('003','021','165'):
        download(ASSETS/f'cipic/hrir_{item}.mat',cipic+f'standard_hrir_database/subject_{item}/hrir_final.mat')
    download(ASSETS/'cipic/read_me.txt',cipic+'read_me.txt')
    for clip in META['clips']:
        dest=ROOT/clip['file']
        source=dest.with_suffix('.mp3')
        download(source,clip['download_url'])
        preview(source, dest, clip["id"])
    manifest=ASSETS/'freesound_manifest.json'
    if manifest.exists() and json.loads(manifest.read_text())!=META['clips']:
        raise ValueError('The existing Freesound manifest differs')
    if not manifest.exists():manifest.write_text(json.dumps(META['clips'],indent=2)+'\n')
    print('Verified LibriSpeech archive, three CIPIC subjects and',len(META['clips']),'Freesound previews.')
if __name__=='__main__':main()
