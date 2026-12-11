#!/usr/bin/env python3
"""ctypes correctness driver; host CLI independently consumes same raw files."""
import argparse, ctypes as ct, hashlib, json, sys, time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import torch
from common import load_model, StreamingStep, embedding
P=ct.POINTER(ct.c_float)
def ptr(a): return a.ctypes.data_as(P)
def engine(name):
    lib=ct.CDLL(str(HERE/'build/libearshot.dylib'))
    lib.ear_model_bytes.restype=ct.c_size_t
    lib.ear_init.argtypes=[ct.c_void_p,ct.c_size_t,ct.c_void_p,ct.c_size_t]
    lib.ear_state_floats.argtypes=[ct.c_void_p];lib.ear_state_floats.restype=ct.c_size_t
    lib.ear_workspace_bytes.argtypes=[ct.c_void_p];lib.ear_workspace_bytes.restype=ct.c_size_t
    lib.ear_step.argtypes=[ct.c_void_p,P,P,P,P,ct.c_void_p]
    lib.ear_step.restype=ct.c_int
    blob=ct.create_string_buffer((HERE/f'{name}.weights').read_bytes()); model=ct.create_string_buffer(lib.ear_model_bytes())
    rc=lib.ear_init(model,len(model),blob,len(blob)-1)
    assert rc==0,rc
    state=np.zeros(lib.ear_state_floats(model),dtype=np.float32);work=ct.create_string_buffer(lib.ear_workspace_bytes(model));out=np.zeros(96,dtype=np.float32)
    def step(x):
        assert lib.ear_step(model,ptr(x),ptr(state),ptr(out),ptr(state),work)==0
        return out.copy()
    return step,state,(lib,blob,model,work)

def random_check(name,blocks,real=False):
    torch.set_num_threads(1)
    m=load_model(name,'last'); direct=StreamingStep(m,direct=True); dft=StreamingStep(m,direct=False)
    ds=direct.initial(); fs=dft.initial(); label=embedding(name)
    step,cs,hold=engine(name)
    rng=np.random.default_rng(42); worst={'direct_audio':0.,'direct_state':0.,'dft_audio':0.,'dft_state':0.};by={}
    real_input=np.fromfile(HERE.parent/'ref_vectors'/f'{name}-last'/'network_input.f32',dtype='<f4').reshape(-1,1,2,96) if real else None
    if real: assert blocks<=len(real_input)
    with torch.inference_mode():
      for i in range(blocks):
        x=real_input[i] if real else (rng.standard_normal((1,2,96))*.005).astype(np.float32)
        y=step(x); dr=direct(torch.from_numpy(x),label,*ds);fr=dft(torch.from_numpy(x),label,*fs);ds=dr[1:];fs=fr[1:]
        worst['direct_audio']=max(worst['direct_audio'],float(np.max(np.abs(y-dr[0].numpy().ravel()))))
        worst['dft_audio']=max(worst['dft_audio'],float(np.max(np.abs(y-fr[0].numpy().ravel()))))
        off=0
        for n,d,f in zip(dft.state_names,ds,fs):
          a=cs[off:off+d.numel()];da=float(np.max(np.abs(a-d.numpy().ravel())));fa=float(np.max(np.abs(a-f.numpy().ravel())))
          worst['direct_state']=max(worst['direct_state'],da);worst['dft_state']=max(worst['dft_state'],fa);by[n]=max(by.get(n,0),fa);off+=d.numel()
    report=dict(model=name,blocks=blocks,mode=('real AGC-normalized network_input' if real else 'seed42 carried random normal RMS .005')+' against direct FFT and fixed DFT PyTorch',maxabs=worst,per_state_dft_maxabs=by,threshold=1e-4,pass_all=all(v<=1e-4 for v in worst.values()))
    print(json.dumps(report,indent=2));(HERE/'logs'/f'{name}_{"real" if real else "random"}_parity.json').write_text(json.dumps(report,indent=2)+'\n')
    return report['pass_all']

def refs(name,path):
    manifest=json.loads((path/'manifest.json').read_text())
    wm=json.loads((HERE/f'{name}.weights.json').read_text())
    assert manifest['checkpoint_sha256']==wm['checkpoint_sha256']
    assert manifest['neural_state_floats']==wm['state_floats']
    for a,b in zip(manifest['neural_state_layout'],wm['state']):
        assert a['name']==b['name'] and a['shape']==b['shape'] and a['offset_floats']==b['offset'] and a['count']==b['count']
    assert len(manifest['neural_state_layout'])==len(wm['state'])
    for key,info in manifest['files'].items():
        p=path/info['file'];assert p.stat().st_size==info['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==info['sha256'],key
    assert np.array_equal(np.fromfile(path/'embedding.f32',dtype='<f4'),embedding(name).numpy().ravel())
    x=np.fromfile(path/'network_input.f32',dtype='<f4').reshape(-1,192)
    ref=np.fromfile(path/'neural_output.f32',dtype='<f4').reshape(-1,96)
    step,state,hold=engine(name); state[:]=np.fromfile(path/'initial_state.f32',dtype='<f4')
    output=np.empty_like(ref);mx=0.;rms=0.
    for i,a in enumerate(x):
        output[i]=step(a);d=output[i]-ref[i];mx=max(mx,float(np.max(np.abs(d))));rms+=float(np.sum(d.astype(np.float64)**2))
    final=np.fromfile(path/'final_state.f32',dtype='<f4');delta=np.abs(state-final)
    output.tofile(HERE/'logs'/f'{name}_c_output.f32');state.tofile(HERE/'logs'/f'{name}_c_final_state.f32')
    layout=manifest.get('neural_state_layout',[])
    by={}
    if isinstance(layout,list):
      for s in layout:
        off=s.get('offset_floats',s.get('offset',0));count=s.get('count',s.get('numel',0))
        if count:by[s['name']]=float(delta[off:off+count].max())
    gain=np.fromfile(path/'aligned_gain.f32',dtype='<f4').reshape(-1,96)
    restored=output/gain;rest_ref=np.fromfile(path/'output.f32',dtype='<f4').reshape(-1,96)
    restored_max=float(np.max(np.abs(restored-rest_ref)))
    report=dict(model=name,blocks=len(x),reference_manifest=str(path/'manifest.json'),reference_sha256_verified=True,checkpoint_sha256=wm['checkpoint_sha256'],audio_maxabs=mx,audio_rmse=(rms/ref.size)**.5,final_state_maxabs=float(delta.max()),per_state_maxabs=by,gain_restored_audio_maxabs=restored_max,gain_source='canonical aligned_gain.f32; AGC not implemented inside neural core',threshold=1e-4,pass_all=mx<=1e-4 and float(delta.max())<=1e-4 and restored_max<=1e-4)
    print(json.dumps(report,indent=2));(HERE/'logs'/f'{name}_ref_parity.json').write_text(json.dumps(report,indent=2)+'\n')
    return report['pass_all']
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('model',choices=['big','small']);a.add_argument('--random',type=int,default=50);a.add_argument('--real',type=int);a.add_argument('--refs',type=Path);args=a.parse_args()
    ok=refs(args.model,args.refs) if args.refs else random_check(args.model,args.real or args.random,args.real is not None)
    sys.exit(0 if ok else 1)
