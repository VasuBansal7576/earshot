/* Six seconds at the device rate. The worklet has no playback signal. */
class TableRecorder extends AudioWorkletProcessor {
  constructor() {
    super();
    this.samples = new Float32Array(Math.round(sampleRate*6));
    this.used = 0;
    this.next = 0;
    this.port.onmessage = e => { if (e.data==='finish') this.finish() };
  }
  finish() {
    if (!this.samples) return;
    const result = this.samples.subarray(0,this.used);
    this.port.postMessage({samples:result,rate:sampleRate},[result.buffer]);
    this.samples = null;
  }
  process([input],outputs) {
    for(const output of outputs) for(const channel of output) channel.fill(0);
    if(!this.samples) return false;
    if(!input?.length) return true;
    const count = Math.min(input[0].length,this.samples.length-this.used);
    const a=input[0], b=input[1]||a;
    for(let i=0;i<count;i++) this.samples[this.used+i]=(a[i]+b[i])*.5;
    this.used+=count;
    if (this.used>=this.samples.length) this.finish();
    else if (this.used>=this.next) {
      this.port.postMessage({seconds:this.used/sampleRate});
      this.next=this.used+sampleRate/8;
    }
    return !!this.samples;
  }
}
registerProcessor('earshot-table-recorder',TableRecorder);
