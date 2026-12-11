"""Local checkpoint loader and fixed 96-sample streaming adapter; upstream stays untouched."""
from pathlib import Path
import json, sys
import numpy as np
import torch
from torch import nn
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'upstream'))
from src.tse.net import Net
CLASSES = ['alarm_clock','baby_cry','birds_chirping','car_horn','cat','cock_a_doodle_doo','computer_typing','cricket','dog','door_knock','glass_breaking','gunshot','hammer','music','ocean','singing','siren','speech','thunderstorm','toilet_flush']

def load_model(name, checkpoint='best'):
    cfg=json.loads((ROOT/'downloads'/name/'config.json').read_text())
    p=cfg['pl_module_args']['model_params'].copy()
    p['model_name']='src.tse.multiflim_guided_tfnet.MultiFiLMGuidedTFNet'
    p['block_model_name']='src.tse.mlpnet_block.MLPBlock' if name=='mlp5' else 'src.tse.gridnet_block.GridNetBlock'
    m=Net(**p)
    ck=torch.load(ROOT/'downloads'/name/'checkpoints'/f'{checkpoint}.pt',map_location='cpu',weights_only=True)
    m.load_state_dict(ck.get('model',ck),strict=True)
    return m.eval()

def flatten(d, prefix=''):
    out=[]
    for k,v in d.items():
        key=f'{prefix}_{k}' if prefix else k
        out.extend(flatten(v,key) if isinstance(v,dict) else [(key,v)])
    return out

def rebuild(template, iterator):
    return {k:rebuild(v,iterator) if isinstance(v,dict) else next(iterator) for k,v in template.items()}

def embedding(name):
    e=torch.zeros(1,20)
    # 5-out channels follow sorted active classes; 20-out uses global class indices.
    for label in (['alarm_clock','birds_chirping','dog','siren','speech'] if name in ('big5','mlp5') else CLASSES if name=='big20' else ['speech']):
        e[0,CLASSES.index(label)]=1
    return e

class StreamingStep(nn.Module):
    """96 new samples + rolling 160-sample history -> 96 output samples.

    DFT matrices replace unsupported complex FFT ops without changing weights.
    Carries original convolution, per-layer LSTM, deconvolution, synthesis state.
    The extra 64 samples of delay are explicit in startup alignment.
    """
    def __init__(self, model, direct=False):
        super().__init__(); self.model=model; self.direct=direct
        self.template=model.init_buffers(1,'cpu')
        self.state_names=['audio_history']+[k for k,v in flatten(self.template)]
        n=np.arange(256,dtype=np.float64); f=np.arange(129,dtype=np.float64)
        phase=2*np.pi*f[:,None]*n[None,:]/256
        self.register_buffer('dft_r',torch.tensor(np.cos(phase).T,dtype=torch.float32))
        self.register_buffer('dft_i',torch.tensor(-np.sin(phase).T,dtype=torch.float32))
        weights=np.full(129,2.); weights[[0,-1]]=1
        self.register_buffer('idft_r',torch.tensor(np.cos(phase)*weights[:,None]/256,dtype=torch.float32))
        self.register_buffer('idft_i',torch.tensor(-np.sin(phase)*weights[:,None]/256,dtype=torch.float32))
        self.register_buffer('window',model.synthesis_window.clone())
    def initial(self):
        return (torch.zeros(1,2,160),)+tuple(v.clone() for k,v in flatten(self.template))
    def forward(self,audio,label,*state):
        frame=torch.cat((state[0],audio),dim=-1)
        buf=rebuild(self.template,iter(state[1:]))
        if self.direct:
            r=self.model({'mixture':frame,'embedding':label},buf,pad=False)
            y=r['output']; buf=r['next_state']
            # Upstream slices the time axis using the window length (160),
            # retaining up to 160 past frames instead of istft_lookback (2).
            # Only the last frame contributes to the next 96-sample output.
            # Bound the redundant history; parity.py also checks raw one-shot Net.
            buf['istft_buf']=buf['istft_buf'][:,:,-self.model.istft_lookback:]
        else:
            real=frame@self.dft_r; imag=frame@self.dft_i
            features=torch.cat((real,imag),dim=1).unsqueeze(2)
            z,buf['tfnet_bufs']=self.model.tfgridnet(features,label,buf['tfnet_bufs'])
            z=z.reshape(1,self.model.nO,2,129)
            wave=z[:,:,0]@self.idft_r+z[:,:,1]@self.idft_i
            wave=wave[:,:,-160:]*self.window
            prev=buf['istft_buf'][:,:,-1].reshape(1,self.model.nO,160)
            y=wave[:,:,:96]+torch.nn.functional.pad(prev[:,:,96:],(0,32))
            buf['istft_buf']=torch.cat((buf['istft_buf'][:,:,1:],wave.reshape(self.model.nO,160,1)),dim=-1)
        return (y,frame[:,:,-160:])+tuple(v for k,v in flatten(buf))

def ort_session(name,threads=1,checkpoint='best'):
    import onnxruntime as ort
    opt=ort.SessionOptions(); opt.intra_op_num_threads=threads; opt.inter_op_num_threads=1
    opt.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
    stem=name if checkpoint=='best' else f'{name}-{checkpoint}'
    return ort.InferenceSession(str(ROOT/'out'/f'{stem}.onnx'),opt,providers=['CPUExecutionProvider'])

def ort_feed(session,audio,label,state):
    return dict(zip([v.name for v in session.get_inputs()],[audio,label,*state]))
