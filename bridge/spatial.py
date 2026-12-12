"""Optional QNX spatial estimator for local, finite sources. No enrollment or persistent audio."""
import json
from pathlib import Path
import sys

import numpy as np
import soundfile as sf

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from direction.guest import digest,helper,infer
from direction.conversation import guest_pair

DEMOS={'front_near':771043,'front_crowd':771045,'front_side':771047}


class NeedsStereo(ValueError):
    pass


def example(name):
    seed=DEMOS[name]
    row=json.loads((ROOT/'site/listen/front-data.json').read_text())['rooms'][seed-771043]
    path=ROOT/f'site/audio/front/{seed}-room.flac'
    if row['seed']!=seed or digest(path.read_bytes())!=row['files']['room']['sha256']:
        raise ValueError('Rebuild the directional listening examples.')
    room,sr=sf.read(path,dtype='float32')
    if room.shape!=(96000,2) or sr!=16000 or not row['gain']>0:
        raise ValueError('Invalid directional example.')
    return (room/np.float32(row['gain'])).astype('<f4').tobytes()


def check_stereo(room):
    a=np.frombuffer(room,'<f4').reshape(-1,2)
    if not (80*96<=len(a)<=480000 and len(a)%96==0 and np.isfinite(a).all() and abs(a).max()<=1):
        raise ValueError('Invalid recording.')
    # Reject duplicated, gain-scaled and polarity-inverted mono, silence, and
    # one-sided captures. Stereo eligibility is not a microphone-spacing test.
    x=a.astype('d')
    x-=x.mean(axis=0)
    left,right=np.mean(x*x,axis=0)
    cross=np.mean(x[:,0]*x[:,1])
    if (min(left,right)<max(1e-10,.0005*max(left,right)) or
        cross*cross>.9998*left*right):
        raise NeedsStereo('Choose two different stereo channels or turn off Face forward.')
    return a


class Spatial:
    """Prepare the first and a continuous second pass under the AI policy.

    Each sample is already aligned by 64 frames in the model. Use the second
    pass at loop boundaries so speech doesn't drop out every time it repeats.
    """
    def __init__(self,room,combined=False,cancel=None):
        stereo=check_stereo(room)
        repeated=np.tile(stereo,(2,1))
        if combined:
            with guest_pair.helper() as program:
                _,result,_=guest_pair.infer(program,repeated,cancel)
        else:
            with helper() as program:
                result=infer(program,repeated)
        self.blocks=result.reshape(2,-1,96)
        self.periods=self.blocks.shape[1]

    def block(self,seq):
        return self.blocks[int(seq>=self.periods),seq%self.periods].tobytes()
