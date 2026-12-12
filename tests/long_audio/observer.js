/* A passive observation point between the production worklet and zero gain.
 * Count stereo frames, even when a run of zero samples spans two callbacks. */
'use strict';
class OutputObserver extends AudioWorkletProcessor {
  constructor() {
    super();
    this.next = null;
    this.first = null;
    this.gaps = this.invalid = 0;
    this.peak = this.frames = this.leading = 0;
    this.zero = this.longest = this.groups = 0;
    this.callbacks = 0;
    this.port.onmessage = ({data}) => {
      if (data === 'snapshot') this.port.postMessage({
        clock:currentFrame, first:this.first, next:this.next, seen:this.frames,
        callbacks:this.callbacks, skipped:this.gaps, invalid:this.invalid,
        leading:this.leading, longest:this.longest, groups:this.groups, peak:this.peak
      });
    };
  }
  process(inputs,outputs) {
    const [left,right] = inputs[0];
    const n=outputs[0][0].length;
    if (this.next !== null && currentFrame !== this.next) this.gaps++;
    this.next = currentFrame+n;
    this.callbacks++;
    if (!left || !right || left.length !== n || right.length !== n) {
      this.invalid+=n;
      return true;
    }
    outputs[0][0].set(left);
    outputs[0][1].set(right);
    for(let i=0;i<n;i++) {
      const v=Math.max(Math.abs(left[i]),Math.abs(right[i]));
      if(!Number.isFinite(v)){this.invalid++;continue;}
      if(this.first === null) {
        if(v===0){ this.leading++;continue; }
        this.first=currentFrame+i;
      }
      this.peak=Math.max(this.peak,v);
      this.frames++;
      this.zero=v===0 ? this.zero+1 : 0;
      this.longest=Math.max(this.longest,this.zero);
      if(this.frames%96===0 && this.zero>=96)this.groups++;
    }
    return true;
  }
}
registerProcessor('earshot-observer',OutputObserver);
