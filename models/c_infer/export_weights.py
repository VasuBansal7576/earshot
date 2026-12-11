#!/usr/bin/env python3
"""Export strict-loaded last checkpoints. No pickle execution, no training."""
import hashlib, json, struct, sys
from pathlib import Path
import numpy as np
import torch
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import load_model, StreamingStep

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def export(name):
    m = load_model(name, 'last')  # common uses weights_only=True and strict=True
    s = StreamingStep(m)
    tensors = {n: t.detach().cpu().numpy().astype('<f4') for n,t in m.state_dict().items()}
    for n,t in list(tensors.items()):
        if ('weight_ih_' in n or 'weight_hh_' in n or n.endswith('_linear.weight')):
            tensors[n+'.T'] = t.T.copy()  # layout only; original also retained
    for n in ('dft_r','dft_i','idft_r','idft_i','window'):
        tensors[n] = getattr(s,n).numpy().astype('<f4')
    c=m.tfgridnet.latent_dim; h=m.tfgridnet.blocks[0].H
    cfg=json.loads((HERE.parent/'downloads'/name/'config.json').read_text())
    k=cfg['pl_module_args']['model_params']['block_model_params']['freq_compression']
    ns=sum(x.numel() for x in s.initial())
    offset=64+160*len(tensors); payload=bytearray(); records=[]; desc=[]
    for n,a in tensors.items():
        assert len(n.encode())<112 and a.ndim<=5
        records.append(struct.pack('<112sI5IQQ8x',n.encode(),a.ndim,*(list(a.shape)+[0]*(5-a.ndim)),len(payload)//4,a.size))
        desc.append(dict(name=n,shape=list(a.shape),float_offset=len(payload)//4,count=a.size))
        payload.extend(a.tobytes())
    header=struct.pack('<8s10I16x',b'EARC11\0\0',1,c,h,6,k,129,len(tensors),len(payload)//4,offset,ns)
    path=HERE/f'{name}.weights'
    path.write_bytes(header+b''.join(records)+payload)
    cp=HERE.parent/'downloads'/name/'checkpoints'/'last.pt'
    st=[]; off=0
    for n,t in zip(s.state_names,s.initial()):
        st.append(dict(name=n,shape=list(t.shape),offset=off,count=t.numel())); off+=t.numel()
    info=dict(format='EARC11 v1, little-endian IEEE754 f32',model=name,checkpoint=str(cp),checkpoint_sha256=sha(cp),blob_sha256=sha(path),bytes=path.stat().st_size,
              latent=c,hidden=h,layers=6,compression=k,label_index=17,state_floats=ns,state=st,tensors=desc,
              header='64 bytes: magic[8], u32 version,C,H,L,K,F,tensor_count,payload_floats,payload_byte_offset,state_floats; 16 reserved bytes',
              record='160 bytes: name[112] NUL padded, u32 rank, u32 dims[5], u64 float_offset, u64 count, 8 reserved bytes')
    (HERE/f'{name}.weights.json').write_text(json.dumps(info,indent=2)+'\n')
    print(name, path.stat().st_size, info['blob_sha256'], ns)
if __name__=='__main__':
    torch.set_num_threads(1)
    for name in sys.argv[1:] or ['big','small']: export(name)
