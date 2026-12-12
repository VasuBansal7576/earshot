"""Train a causal frequency-domain spatial filter. No transcript or enrollment input."""
import argparse
import json
from pathlib import Path
import time

import numpy as np
import torch
from torch import nn
from filter import WIDTH
from scenes import OUT, digest

SEED=7311
BATCH=384


class Spatial(nn.Module):
    def __init__(self):
        super().__init__()
        self.first=nn.Conv1d(WIDTH,20,3,padding=1)
        self.second=nn.Conv1d(20,20,5,padding=2)
        self.third=nn.Conv1d(20,16,3,padding=1)
        self.head=nn.Conv1d(16,3,1)

    def forward(self,x):
        x=torch.relu(self.first(x.transpose(1,2)))
        y=torch.relu(self.second(x)+x)
        raw=self.head(torch.relu(self.third(y)))
        return torch.cat((1.05*torch.sigmoid(raw[:,:1]),.85*torch.tanh(raw[:,1:])),dim=1).transpose(1,2)


def error(model,values):
    controls=model(values[:,:,:WIDTH])
    a,b,c=controls.unbind(dim=2)
    m,n,s,t,l,r=values[:,:,WIDTH:].unbind(dim=2)
    re=m*a+s*b-t*c
    im=n*a+s*c+t*b
    diff=(re-l)**2+(im-r)**2
    return diff.mean()+.00012*(b*b+c*c).mean()


def batched(data,order,device):
    for i in range(0,len(order),BATCH):
        x=data[order[i:i+BATCH]]
        yield torch.from_numpy(x).to(device,dtype=torch.float32)


def export(model,path):
    d={name:value.detach().cpu().numpy() for name,value in model.named_parameters()}
    np.savez(path,**d)


def load(path):
    model=Spatial()
    with np.load(path) as weights:
        model.load_state_dict({k:torch.from_numpy(weights[k]) for k in weights.files})
    return model.eval()


def run(args):
    use=args.device
    torch.set_num_threads(args.threads)
    torch.manual_seed(SEED)
    rng=np.random.default_rng(SEED)
    train,valid=[np.load(OUT/s/'examples.npy',mmap_mode='r') for s in ('train','validation')]
    if args.quick:
        train=train[:BATCH*16]
        valid=valid[:BATCH*4]
    model=Spatial().to(use)
    optimizer=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.0005)
    count=sum(p.numel() for p in model.parameters())
    print('Parameters',count,'device',use,'train',train.shape,'validation',valid.shape,flush=True)
    base=OUT/args.name
    base.mkdir(exist_ok=False)
    report=dict(parameters=count,seed=SEED,torch=str(torch.__version__),settings=vars(args),
                training=digest(OUT/'train/manifest.json'),validation=digest(OUT/'validation/manifest.json'),curve=[])
    best=float('inf')
    for epoch in range(args.epochs):
        tic=time.monotonic()
        lr=.0002+.0018*np.cos(epoch/args.epochs*np.pi/2)**2
        for g in optimizer.param_groups:
            g['lr']=lr
        model.train()
        total=torch.zeros((),device=use)
        for i,values in enumerate(batched(train,rng.permutation(len(train)),use)):
            optimizer.zero_grad(set_to_none=True)
            loss=error(model,values)
            loss.backward()
            optimizer.step()
            total+=loss.detach()*len(values)
            if epoch==0 and i in (9,99,299):
                print('batch',i+1,'seconds',round(time.monotonic()-tic,2),flush=True)
        model.eval()
        with torch.no_grad():
            val=sum(error(model,values)*len(values) for values in batched(valid,np.arange(len(valid)),use))
        result=dict(epoch=epoch+1,train=float(total.cpu()/len(train)),validation=float(val.cpu()/len(valid)),
                    duration_s=time.monotonic()-tic,lr=float(lr))
        assert np.isfinite(result['validation'])
        report['curve'].append(result)
        export(model,base/'recent.npz')
        if result['validation']<best:
            best=result['validation']
            report['best']=epoch+1
            export(model,base/'best.npz')
        print(result,flush=True)
        (base/'report.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--device',choices=['cpu','mps'],default='cpu')
    p.add_argument('--threads',type=int,default=2)
    p.add_argument('--name',default='v1')
    p.add_argument('--epochs',type=int,default=10)
    p.add_argument('--quick',action='store_true')
    args=p.parse_args()
    if Path(args.name).name!=args.name or args.name in ('.','..',''):
        p.error('Expected a new folder name')
    run(args)
