"""Create the scene generator's private asset tree from public sources. Never overwrite mismatching originals."""
from pathlib import Path
import json,hashlib,subprocess,tarfile,urllib.request,shutil,os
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
        if not dest.exists():
            subprocess.run(['ffmpeg','-v','error','-nostdin','-n','-i',source,'-ac','1','-ar','16000','-c:a','pcm_s16le',dest],check=True)
    manifest=ASSETS/'freesound_manifest.json'
    if manifest.exists() and json.loads(manifest.read_text())!=META['clips']:
        raise ValueError('The existing Freesound manifest differs')
    if not manifest.exists():manifest.write_text(json.dumps(META['clips'],indent=2)+'\n')
    print('Verified LibriSpeech archive, three CIPIC subjects and',len(META['clips']),'Freesound previews.')
if __name__=='__main__':main()
