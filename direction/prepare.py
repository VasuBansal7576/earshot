"""Create strided training examples with causal interaural features."""
import json
import numpy as np
from scenes import OUT,digest
from filter import prepare,WIDTH,BINS

def convert(split,stride):
    dest=OUT/split
    source=dest/'stereo.npy'
    assert digest(source)==json.loads((dest/'manifest.json').read_text())['sha256']
    raw=np.load(source,mmap_mode='r')
    count,t,_=raw.shape
    size=(t//32)//stride
    out=np.lib.format.open_memmap(dest/'examples.npy',mode='w+',dtype=np.float16,shape=(count*size,BINS,WIDTH+6))
    for i in range(0,count,8):
        ys=prepare(raw[i:i+8])
        values=np.concatenate(ys,axis=-1)
        for j,row in enumerate(values):
            index=i+j
            out[index*size:(index+1)*size]=row[index%stride::stride][:size]
        if i%400==0:print(split,i,flush=True)
    assert np.isfinite(out).all()
    out.flush()
    print(out.shape, digest(dest/'examples.npy'),flush=True)

if __name__=='__main__':
    convert('validation',8)
    convert('train',4)
