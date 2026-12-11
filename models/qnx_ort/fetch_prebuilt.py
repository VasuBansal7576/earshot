#!/usr/bin/env python3
"""Fetch official QNX8 aarch64 ORT and resolve its real ELF DT_NEEDED closure.

SONAME naming map informed by qverify/setup_store.py, Apache-2.0,
https://github.com/Rebell-Leader/qverify @57d3aca733fab442799ffa61c18958c48f6231fa.
No guest package install and no SDK mutation. Package SHA256s are recorded locally;
these are not claimed to be upstream published SHA256 signatures.
"""
import hashlib,json,re,struct,tarfile,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent;ARCH='aarch64';BASE='https://repo.oss.qnx.com';REPOS=['8.0.5/extra','8.0.5/core','8.0.3/extra','8.0.3/core']
MAP={'libprotobuf':'libprotobuf','libprotobuf-lite':'libprotobuf-lite','libutf8_range':'libutf8-range','libutf8_validity':'libutf8-range','libonnx':'onnx','libonnx_proto':'onnx','libre2':'re2','libflatbuffers':'flatbuffers','libicuuc':'icu-libs','libicui18n':'icu-libs','libicudata':'icu-data','libiconv':'libiconv','libcharset':'libiconv','libc++':'libc++','libc++abi':'libc++','libunwind':'libunwind','libz':'zlib-ng'}
def get(url,dest):
 dest.parent.mkdir(parents=True,exist_ok=True)
 if not dest.exists():
  print('fetch',url,flush=True)
  with urllib.request.urlopen(url,timeout=90) as r: data=r.read()
  dest.write_bytes(data)
 return dest

def needed(path):
 data=path.read_bytes()
 if data[:4]!=b'\x7fELF':return []
 assert data[4:6]==b'\x02\x01',(path,'need ELF64LE')
 e=struct.unpack_from('<16sHHIQQQIHHHHHH',data);assert e[2]==183,(path,'notAarch64',e[2]);phoff=e[5];phents=e[9];phnum=e[10]
 loads=[];dynamic=None
 for i in range(phnum):
  h=struct.unpack_from('<IIQQQQQQ',data,phoff+i*phents)
  if h[0]==1:loads.append(h)
  if h[0]==2:dynamic=h
 if dynamic is None:return []
 tags=[]
 for off in range(dynamic[2],dynamic[2]+dynamic[5],16):
  tag,val=struct.unpack_from('<qQ',data,off)
  if tag==0:break
  tags.append((tag,val))
 tab=next((v for t,v in tags if t==5),None)
 if tab is None:return []
 segment=next(h for h in loads if h[3]<=tab<h[3]+h[5]);stroff=segment[2]+tab-segment[3];out=[]
 for t,v in tags:
  if t==1:
   off=stroff+v;end=data.index(0,off);out.append(data[off:end].decode())
 return out

def unpack(apk,dest):
 dest.mkdir(parents=True,exist_ok=True)
 with tarfile.open(apk) as t:
  members=[m for m in t.getmembers() if not m.name.startswith('.') and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts]
  t.extractall(dest,members=members,filter='data')
 return dest

def main():
 providers={};records={};have={};sdproot=Path('/Users/vasu/qnx800/target/qnx/aarch64le');sdp={p.name:str(p) for d in ['lib','usr/lib'] for p in (sdproot/d).glob('*.so*')};pending=[]
 for repo in REPOS:
  try:
   path=get(f'{BASE}/{repo}/{ARCH}/APKINDEX.tar.gz',ROOT/'packages/index'/repo.replace('/','-')/'APKINDEX.tar.gz')
  except Exception as e:print('index error',repo,str(e),flush=True);continue
  with tarfile.open(path) as t:s=t.extractfile('APKINDEX').read().decode()
  for block in s.split('\n\n'):
   d={line[0]:line[2:] for line in block.splitlines() if len(line)>2 and line[1]==':'}
   if 'P' not in d:continue
   rec={'name':d['P'],'version':d['V'],'repo':repo,'arch':d.get('A'),'license':d.get('L'),'size':int(d.get('S',0)),'upstream':d.get('U'),'declared_dependencies':d.get('D','')}
   cur=providers.get(rec['name']);key=lambda s:tuple(int(v) for v in re.findall(r'\d+',s))
   if cur is None or (cur['repo']==repo and key(rec['version'])>key(cur['version'])):providers[rec['name']]=rec
 def fetch(name):
  if name in records:return
  if name not in providers:raise RuntimeError('no package provider for '+name)
  rec=providers[name].copy();key=f'{rec["name"]}-{rec["version"]}';url=f'{BASE}/{rec["repo"]}/{ARCH}/{key}.apk';path=get(url,ROOT/'packages/apk'/f'{key}.apk');assert path.stat().st_size==rec['size'],key
  rec.update(url=url,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),bytes=path.stat().st_size);dest=unpack(path,ROOT/'packages/extract'/key);records[name]=rec
  for p in (dest/'usr/lib').glob('*.so*'):
   if p.is_file() or p.is_symlink():
    have[p.name]=str(p)
    if not p.is_symlink():pending.extend(needed(p))
 fetch('onnxruntime');fetch('onnxruntime-dev');satisfied={};missing=[]
 while pending:
  so=pending.pop()
  if so in have:continue
  if so in sdp:satisfied[so]=sdp[so];continue
  base=so.split('.so')[0];pkg='abseil-cpp-'+base[len('libabsl_'):].replace('_','-') if base.startswith('libabsl_') else MAP.get(base)
  if not pkg:missing.append(so);continue
  fetch(pkg)
  if so not in have:missing.append(so)
 # Staged runtime is private and contains only runtime libraries, no target install.
 lib=ROOT/'bundle/lib';lib.mkdir(parents=True,exist_ok=True)
 import shutil
 for so,src in have.items():
  dest=lib/so
  if dest.exists() or dest.is_symlink():dest.unlink()
  p=Path(src)
  if p.is_symlink():dest.symlink_to(p.readlink().name)
  else:shutil.copyfile(p,dest)
 manifest={'source':'QNX official public APK repository','architecture':ARCH,'root':records['onnxruntime'],'packages':list(records.values()),'satisfied_by_sdk_pending_guest_verification':satisfied,'unresolved':sorted(set(missing)),'libraries':have,'binary_elf_machine':183,'bundled_library_count':len(have),'total_apk_bytes':sum(r['bytes'] for r in records.values())}
 (ROOT/'packages/manifest.json').write_text(json.dumps(manifest,indent=2));print('DONE',len(records),'packages',len(have),'libs; missing',missing,flush=True)
 if missing:raise SystemExit(1)
if __name__=='__main__':main()
