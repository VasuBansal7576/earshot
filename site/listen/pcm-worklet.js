/* The physical device and the guest do not share an oscillator. The optional
 * adaptive monitor adjusts only what reaches Web Audio. QNX output, history,
 * downloads, trace stamps and all reported failures stay unmodified. */
'use strict';
const TAPS=16, PHASES=128;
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
    // A file can afford extra startup latency. A microphone must never inherit
    // this option from a previous source, even if a client makes a bad request.
    this.reserve=args.reserve===true && this.adaptive && !this.mic;
    this.capacity=this.reserve?16384:4096;
    this.mask=this.capacity-1;
    this.packet=new Float32Array(192);
    this.written=0;
    this.fifo=new Float32Array(this.capacity*2);
    this.tail=this.head=this.under=this.over=0;
    const packets=args.reserveMs===120?20:args.reserveMs===720?120:80;
    this.target=(this.reserve?packets:5)*96;
    this.firstPacket=this.startupFrames=null;
    this.lastLow=-4*sampleRate-1;
    this.fadeIn=false;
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
      if(data==='snapshot'&&!this.done){
        this.report(true);
        return;
      }
      if(!(data instanceof Float32Array)||data.length!==192||this.done)return;
      if(this.firstPacket===null)this.firstPacket=currentFrame;
      if(this.head-this.tail+96>this.capacity-TAPS){
        this.discarded+=this.head-this.tail-this.target;
        this.tail=this.head-this.target;
        this.over++;
        this.error=this.phase=0;
      }
      // The ring wraps independently of the 96-frame network packet.
      const offset=(this.head&this.mask)*2;
      if(offset+192<=this.fifo.length)this.fifo.set(data,offset);
      else{
        for(let j=0;j<192;j++)this.fifo[(offset+j)&(this.fifo.length-1)]=data[j];
      }
      this.head+=96;
    };
  }

  tune(queued) {
    // Half a packet short of the startup reserve is an early warning.
    // Add at most one block per 4 s of pressure and give it back slowly.
    // A real underrun earns an additional block. The target tops out at 48 ms.
    if(!this.reserve&&queued<432&&currentFrame-this.lastLow>4*sampleRate){
      this.target=Math.min(96*8,this.target+96);
      this.stable=this.lastLow=currentFrame;
    }
    if(!this.reserve&&this.target>480&&currentFrame-this.stable>30*sampleRate){
      this.target-=96;this.stable=currentFrame;
    }
    // Center on half of a 128-frame device callback. The low-pass filter
    // rejects the 96/128 packet rhythm and both channels take the same step.
    this.error+=.03*(queued-this.target-64-this.error);
    this.speed=1+Math.max(-.0025,Math.min(.0025,this.error*.000018));
  }
  dry() {
    if(!this.reserve)this.target=Math.min(96*8,this.target+96);
  }
  taper(left,right,n) {
    // Limit abrupt edges when the next period cannot be played. Leave all
    // missing frames empty and counted. Never repeat speech or alter the WAV.
    const count=Math.min(16,n);
    if(this.fadeIn){
      for(let j=0;j<count;j++){
        const gain=(j+1)/count;
        left[j]*=gain;right[j]*=gain;
      }
      this.fadeIn=false;
    }
    if(n<left.length){
      for(let j=0;j<count;j++){
        const gain=j/count;
        left[n-1-j]*=gain;right[n-1-j]*=gain;
      }
    }
  }
  report(snapshot=false) {
    this.port.postMessage({under:this.under,over:this.over,queued:(this.head-this.tail)*2,
      speed:this.speed,gapFrames:this.gapFrames,discarded:this.discarded,
      startup:this.startupFrames,clock:currentFrame,accepted:this.head,snapshot});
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
      if(this.startupFrames===null)this.startupFrames=currentFrame-this.firstPacket;
      this.playing=true;
      this.fadeIn=this.adaptive&&this.under>0;
      this.speed=1;this.error=this.phase=0;
      this.stable=currentFrame;
    }
    if(this.playing){
      const ring=this.fifo,mask=this.mask;
      let tail=this.tail,phase=this.phase;
      if(this.adaptive)this.tune(queued);
      let i=0;
      const end=this.head-(this.adaptive?8:0);
      for(;i<left.length&&tail<end;i++){
        const phaseIndex=Math.floor(phase*PHASES);
        if(!phaseIndex){
          left[i]=ring[(tail&mask)*2];
          right[i]=ring[(tail&mask)*2+1];
        }else{
          const ptr=phaseIndex*TAPS;
          let l=0,r=0;
          for(let k=0;k<TAPS;k++){
            const j=((tail-7+k)&mask)*2,c=sinc[ptr+k];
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
      if(this.adaptive&&(this.fadeIn||i<left.length))this.taper(left,right,i);
      if(i<left.length){
        this.under++;
        this.playing=false;
        this.gapFrames+=left.length-i;
        if(this.adaptive)this.dry();
      }
    }else if(this.under)this.gapFrames+=left.length;
    if(currentFrame>=this.nextReport){
      this.nextReport=currentFrame+4000;
      this.report();
    }
    return true;
  }
}
registerProcessor('earshot-monitor',EarshotMonitor);
