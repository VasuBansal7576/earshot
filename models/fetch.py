#!/usr/bin/env python3
"""Pinned public downloads. Approximately 410 MB of model/audio assets; no full dataset."""
import json,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
REV='5197565959392e3a56376908cfb4a984c0f7c768'
SUFFIX='_20000samples_20sounds_16000sr_96chunk_film_all_except_first_onflight'
MODELS={'mlp5':'tfmlpnet_snr_ctl_v2_5ch_5spk_5out'+SUFFIX,'small':'tfgridnet_small_snr_ctl_v2_1ch_1spk_1out'+SUFFIX,'big':'tfgridnet_large_snr_ctl_v2_1ch_1spk_1out'+SUFFIX,'big5':'tfgridnet_large_snr_ctl_v2_5ch_5spk_5out'+SUFFIX,'big20':'tfgridnet_large_snr_ctl_v2_20ch_5spk_20out'+SUFFIX}
def main():
 d=ROOT/'downloads';d.mkdir(exist_ok=True);urls={}
 def get(url,path):
  path.parent.mkdir(parents=True,exist_ok=True);urls[str(path.relative_to(ROOT))]=url
  if not path.exists():print('Downloading',url,flush=True);urllib.request.urlretrieve(url,path)
 for name,subdir in MODELS.items():
  for file in (['config.json','checkpoints/best.pt','checkpoints/last.pt'] if name in ['small','big','big20','big5','mlp5'] else ['config.json','checkpoints/best.pt']):
   get(f'https://huggingface.co/ooshyun/fine_grained_soundscape_control/resolve/{REV}/{subdir}/{file}',d/name/file)
 get(f'https://huggingface.co/ooshyun/fine_grained_soundscape_control/resolve/{REV}/README.md',d/'HF-README.md')
 get('https://www.openslr.org/resources/12/test-clean.tar.gz',d/'test-clean.tar.gz')
 get('https://www.openslr.org/12/',d/'openslr-12.html')
 get('https://arxiv.org/html/2603.00395v3',d/'paper.html')
 get('https://huggingface.co/api/models/ooshyun/fine_grained_soundscape_control',d/'hf-model.json')
 get('https://huggingface.co/api/models/ooshyun/fine_grained_soundscape_control/tree/main?recursive=true',d/'hf-tree.json')
 (d/'chosen.json').write_text(json.dumps(MODELS,indent=2));(d/'urls.json').write_text(json.dumps(urls,indent=2))
if __name__=='__main__':main()
