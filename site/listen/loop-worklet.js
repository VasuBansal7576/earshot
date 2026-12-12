'use strict';

// Phone. Retain one bounded take in RAM. No microphone sample reaches output.
class MarkerRecorder extends AudioWorkletProcessor {
  constructor(){
    super();
    this.samples=new Float32Array(Math.ceil(13.3*sampleRate));
    this.i=0;
    this.port.onmessage=()=>{this.samples=null};
  }
  process(inputs){
    if(!this.samples)return false;
    const mono=inputs[0]?.[0];
    if(!mono)return true;
    const need=this.samples.length-this.i;
    this.samples.set(need<mono.length?mono.subarray(0,need):mono,this.i);
    this.i+=mono.length;
    if(this.i<this.samples.length)return true;
    this.port.postMessage(this.samples,[this.samples.buffer]);
    this.samples=null;
    return false;
  }
}

// Mac. Detect a DOWN sweep before admitting the UP sweep. Gates use input
// sample time, with no delay line or JS event needed for the live signal.
// The monitor remains a separate processor with the ordinary QNX timing.
class MarkerGate extends AudioWorkletProcessor {
  constructor({processorOptions}){
    super();
    this.pilot=processorOptions.pilot;
    if(sampleRate!==16000||this.pilot.length!==288)throw Error('Wrong marker rate');
    this.signal=this.pilot.reduce((v,x)=>v+x*x,0);
    this.ring=new Float32Array(512);
    this.ready=0;this.open=Infinity;this.count=this.t=this.power=0;
    this.port.onmessage=()=>{this.done=true;this.ring.fill(0)};
  }
  process(inputs,outputs){
    if(this.done)return false;
    const left=inputs[0]?.[0],right=inputs[0]?.[1]||left;
    const [a,b]=outputs[0];
    if(!left)return true;
    for(let j=0;j<left.length;j++,this.t++){
      const t=this.t;
      const old=this.ring[(t-288)&511];
      const value=Number.isFinite(left[j])?left[j]:0;
      this.power+=value*value-old*old;
      this.ring[t&511]=value;
      if(this.count<6&&t>=this.ready&&this.power>1e-6){
        let dot=0;
        for(let k=0;k<288;k++)dot+=this.ring[(t-287+k)&511]*this.pilot[k];
        if(dot*dot>.44*.44*this.signal*this.power){
          // The two sweep onsets are 2048 samples (128 ms) apart.
          this.open=t-287+2048-48;
          this.ready=t+24000;
          this.count++;
          this.gain=Math.min(10,Math.sqrt(this.signal/this.power));
          this.port.postMessage({window:this.count});
        }
      }
      if(t>=this.open&&t<this.open+384){
        const r=Number.isFinite(right[j])?right[j]:0;
        a[j]=Math.max(-.045,Math.min(.045,value*this.gain));
        b[j]=Math.max(-.045,Math.min(.045,r*this.gain));
      }else a[j]=b[j]=0;
    }
    return true;
  }
}
registerProcessor('earshot-marker-recorder',MarkerRecorder);
registerProcessor('earshot-marker-gate',MarkerGate);
