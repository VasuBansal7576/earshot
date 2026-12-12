/* The physical device and the guest do not share an oscillator. The optional
 * adaptive monitor adjusts only what reaches Web Audio. QNX output, history,
 * downloads, trace stamps and all reported failures stay unmodified. */
'use strict';
const TAPS=16, PHASES=128, CAPACITY=4096, MASK=CAPACITY-1;
const sinc=new Float32Array(TAPS*PHASES);
for(let p=0;p<PHASES;p++){
  let sum=0;
  for(let k=0;k<TAPS;k++){
    const x=Math.PI*(k-7-p/PHASES);
    const win=.42+.5*Math.cos(x/8)+.08*Math.cos(x/4);
    const c=(x?Math.sin(x)/x:1)*win;
    sinc[p*TAPS+k]=c;sum+=c;
  }
  for(let k=0;k<TAPS;k++)sinc[p*TAPS+k]/=sum;
}

class EarshotMonitor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const args=options.processorOptions;
    if(sampleRate!==16000)throw Error('Earshot requires a 16 kHz audio context.');
    this.mic=args.mic;
    this.adaptive=args.adaptive!==false;
    this.packet=new Float32Array(192);
    this.written=0;
    this.fifo=new Float32Array(CAPACITY*2);
    this.tail=this.head=this.under=this.over=0;
    this.target=5*96;
    this.nextReport=this.stable=0;
    this.phase=this.error=this.gapFrames=this.discarded=0;
    this.speed=1;
    this.playing=this.done=false;
    this.port.onmessage=e=>{
      const data=e.data;
      if(data==='close'){
        this.fifo.fill(0);
        this.packet.fill(0);
        this.done=true;
        return;
      }
      if(!(data instanceof Float32Array)||data.length!==192||this.done)return;
      if(this.head-this.tail+96>CAPACITY-TAPS){
        this.discarded+=this.head-this.tail-this.target;
        this.tail=this.head-this.target;
        this.over++;
        this.error=this.phase=0;
      }
      // The ring wraps independently of the 96-frame network packet.
      const offset=(this.head&MASK)*2;
      if(offset+192<=this.fifo.length)this.fifo.set(data,offset);
      else{
        for(let j=0;j<192;j++)this.fifo[(offset+j)&(CAPACITY*2-1)]=data[j];
      }
      this.head+=96;
    };
  }

  process(inputs,outputs) {
    if(this.done)return false;
    const left=outputs[0][0],right=outputs[0][1];
    const a=inputs[0]?.[0],b=inputs[0]?.[1]??a;
    if(this.mic&&a){
      for(let i=0;i<a.length;i++){
        this.packet[this.written++]=Math.max(-1,Math.min(1,a[i]));
        this.packet[this.written++]=Math.max(-1,Math.min(1,b[i]));
        if(this.written===192){
          this.port.postMessage(this.packet);
          this.written=0;
        }
      }
    }
    const queued=this.head-this.tail;
    if(!this.playing&&queued>=this.target){
      this.playing=true;
      this.speed=1;this.error=this.phase=0;
      this.stable=currentFrame;
    }
    if(this.playing){
      const ring=this.fifo;
      let tail=this.tail,phase=this.phase;
      if(this.adaptive){
        // Reject individual packet jitter. At most 0.25% rate adjustment.
        // One missing callback increases the reserve by a single block.
        // Give it back slowly once the stream has been stable for 30 s.
        if(this.target>480&&currentFrame-this.stable>30*sampleRate){
          this.target-=96;this.stable=currentFrame;
        }
        const error=queued-this.target-32;
        this.error+=.008*(error-this.error);
        this.speed=1+Math.max(-.0025,Math.min(.0025,this.error*.000018));
      }
      let i=0;
      const end=this.head-(this.adaptive?8:0);
      for(;i<left.length&&tail<end;i++){
        const phaseIndex=Math.floor(phase*PHASES);
        if(!phaseIndex){
          left[i]=ring[(tail&MASK)*2];
          right[i]=ring[(tail&MASK)*2+1];
        }else{
          const ptr=phaseIndex*TAPS;
          let l=0,r=0;
          for(let k=0;k<TAPS;k++){
            const j=((tail-7+k)&MASK)*2,c=sinc[ptr+k];
            l+=ring[j]*c;r+=ring[j+1]*c;
          }
          // Interpolation can create new local peaks before monitor volume.
          left[i]=Math.min(.5011872,Math.max(-.5011872,l));
          right[i]=Math.min(.5011872,Math.max(-.5011872,r));
        }
        phase+=this.speed;
        const step=phase|0;
        tail+=step;phase-=step;
      }
      this.tail=tail;this.phase=phase;
      if(i<left.length){
        this.under++;
        this.playing=false;
        this.gapFrames+=left.length-i;
        if(this.adaptive)this.target=Math.min(96*10,this.target+96);
      }
    }else if(this.under)this.gapFrames+=left.length;
    if(currentFrame>=this.nextReport){
      this.nextReport=currentFrame+4000;
      this.port.postMessage({under:this.under,over:this.over,queued:(this.head-this.tail)*2,
        speed:this.speed,gapFrames:this.gapFrames,discarded:this.discarded});
    }
    return true;
  }
}
registerProcessor('earshot-monitor',EarshotMonitor);
