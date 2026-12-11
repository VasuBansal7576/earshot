#!/usr/bin/env python3
"""Bounded, pinned extra quality assets and per-file licence/attribution ledger."""
import argparse,json,urllib.request,hashlib,zipfile
from pathlib import Path
from common import ROOT
R=ROOT/'downloads/quality';DREV='5e2e67ca0d22193d5a80c0ff10acd7411933eb2d';FREV='ccf1acaff12f3f4a4c10052dddafbb6d22152c9b';MREV='5197565959392e3a56376908cfb4a984c0f7c768'
def main(downloads_only=False):
 urls={}
 def get(url,dest):
  urls[str(dest.relative_to(ROOT))]=url
  if not dest.exists():
   print(url,flush=True);dest.parent.mkdir(parents=True,exist_ok=True);urllib.request.urlretrieve(url,dest)
 get(f'https://huggingface.co/datasets/ooshyun/fine-grained-soundscape/resolve/{DREV}/BinauralCuratedDataset_mini.tar.gz',R/'mini.tar.gz')
 get(f'https://huggingface.co/datasets/ooshyun/fine-grained-soundscape/resolve/{DREV}/README.md',R/'dataset-README.md')
 get(f'https://huggingface.co/datasets/ooshyun/fine-grained-soundscape/resolve/{DREV}/cipic_hrtf/read_me.txt',R/'CIPIC-read_me.txt')
 for file in ['metadata/eval_clips_info_FSD50K.json','metadata/dev_clips_info_FSD50K.json','README.md','LICENSE-DATASET.md']:
  get(f'https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/{FREV}/{file}',R/('FSD50K-'+Path(file).name))
 get(f'https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/{FREV}/clips/eval/371179.wav',R/'fsd50k_371179.wav')
 chosen=json.loads((ROOT/'downloads/chosen.json').read_text())
 get(f'https://huggingface.co/ooshyun/fine_grained_soundscape_control/resolve/{MREV}/{chosen["big5"]}/checkpoints/last.pt',ROOT/'downloads/big5/checkpoints/last.pt')
 revfile=R/'ESC50-license-revision.txt'
 if revfile.exists():esc_rev=revfile.read_text().strip()
 else:
  get('https://api.github.com/repos/karolpiczak/ESC-50/commits/master',R/'ESC50-commit.json');esc_rev=json.loads((R/'ESC50-commit.json').read_text())['sha'];revfile.write_text(esc_rev+'\n')
 get(f'https://raw.githubusercontent.com/karolpiczak/ESC-50/{esc_rev}/LICENSE',R/'ESC50-LICENSE.txt')
 get('https://zenodo.org/api/records/2589280',R/'TAU-record.json')
 get('https://zenodo.org/api/records/2589280/files/TAU-urban-acoustic-scenes-2019-development.doc.zip/content',R/'TAU-doc.zip')
 if not (R/'TAU-doc/TAU-urban-acoustic-scenes-2019-development/LICENSE').exists():
  with zipfile.ZipFile(R/'TAU-doc.zip') as z:z.extractall(R/'TAU-doc')
 (R/'urls.json').write_text(json.dumps(urls,indent=2))
 if downloads_only:return
 ev=json.loads((R/'FSD50K-eval_clips_info_FSD50K.json').read_text());dv=json.loads((R/'FSD50K-dev_clips_info_FSD50K.json').read_text())
 paths=[]
 for tag in ['set','calibration']:
  rows=json.loads((ROOT/f'out/quality/{tag}/manifest.json').read_text());paths.extend(p for x in rows for p in x['paths'])
 out=[]
 for p in sorted(set(paths)):
  name=Path(p).name
  if name.startswith('fsd50k_'):
   fid=name[len('fsd50k_'):-4];meta=ev.get(fid,dv.get(fid));assert meta is not None,fid
   out.append({'path':p,'dataset':'FSD50K','id':fid,'source_url':f'https://freesound.org/s/{fid}/',**meta})
  elif name.startswith('esc-50_'):
   row={'path':p,'dataset':'ESC-50','license':'CC BY-NC 3.0 (conservative package licence)','attribution':'Karol J. Piczak, ESC-50; original Freesound ID embedded in filename'}
   official=R/'ESC50-LICENSE.txt'
   if official.exists():
    stem=Path(p).stem.removeprefix('esc-50_');row['original_credit_line']=next((line for line in official.read_text().splitlines() if '['+stem+'.ogg]' in line),'not found')
   out.append(row)
  elif name.startswith('musdb18_'):out.append({'path':p,'dataset':'MUSDB18','license':'Academic/non-commercial custom','attribution':'MUSDB18 / artist and song title in filename'})
  elif name.startswith('disco_noises_'):out.append({'path':p,'dataset':'DISCO','license':'CC BY 4.0','attribution':'Nicolas Furnon, Noise files for DISCO, Zenodo 4019030'})
  elif name.startswith('tau-acoustic-sounds_'):out.append({'path':p,'dataset':'TAU-2019','license':'Tampere University custom / research use; official notice governs','attribution':'TAU Urban Acoustic Scenes 2019; Heittola, Mesaros, Virtanen; Zenodo 2589280'})
 (R/'used-mini-asset-licenses.json').write_text(json.dumps(out,indent=2));print('Recorded',len(out),'used source files and',len(urls),'download URLs')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--downloads-only',action='store_true');a=p.parse_args();main(a.downloads_only)
