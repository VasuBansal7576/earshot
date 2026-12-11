"""Compare delivered block joins with both neighboring blocks. No psychoacoustic threshold."""
import numpy as np
import soundfile as sf


def metrics(pcm, steps, alarms, ticks):
    # Stereo frames. The edge under test is excluded from the local reference.
    n = len(steps)
    assert n == len(ticks) == len(alarms) and n > 2
    edge = np.empty(n - 1, dtype=np.float32)
    relative = np.empty_like(edge)
    pos = 0
    with sf.SoundFile(pcm) as source:
        assert source.channels == 2 and source.frames == n*96 and source.samplerate == 16000
        while pos < n - 1:
            count = min(8192, n - 1 - pos)
            source.seek(pos * 96)
            blocks = source.read((count+1)*96, dtype='float32').reshape(-1,96,2)
            # Use the larger of the two ears' absolute sample differences.
            slopes = np.abs(np.diff(blocks, axis=1)).max(axis=(1,2))
            boundary = np.abs(blocks[1:,0,:] - blocks[:-1,-1,:]).max(axis=1)
            edge[pos:pos+count] = boundary
            relative[pos:pos+count] = boundary / np.maximum(1e-6, np.maximum(slopes[1:], slopes[:-1]))
            pos += count

    def group(mask):
        index = np.flatnonzero(mask)
        if not len(index):
            return {'joins': 0}
        jump = edge[index]
        ratio = relative[index]
        return dict(joins=len(index), absolute_p50_p99_max=np.percentile(jump,[50,99,100]).tolist(),
                    relative_p50_p99_max=np.percentile(ratio,[50,99,100]).tolist(),
                    above_both_neighbors=int((ratio>1).sum()), above_double=int((ratio>2).sum()),
                    worst_absolute_seq=int(index[jump.argmax()]+1),
                    worst_relative_seq=int(index[ratio.argmax()]+1))

    switch = steps[1:] != steps[:-1]
    alarm = (alarms[1:]!=0) != (alarms[:-1]!=0)
    held = np.diff(ticks) != 1
    rows = dict(unchanged=group(~(held|switch|alarm)), switch=group(switch&~held),
                alarm_change=group(alarm&~held), across_hold=group(held))
    names = ['RAW','SMALL','BIG']
    for a in range(3):
        for b in range(3):
            if a!=b:
                rows[names[a]+'_to_'+names[b]] = group((steps[:-1]==a)&(steps[1:]==b)&~held)
    return rows
