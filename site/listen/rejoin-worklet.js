/* Monitor only. This sits after the 16 kHz playback queue. The guest,
 * recorded tracks, network packets and the queue clock are independent. */
'use strict';
const BACK=32000, HOP=320, EXTRA=64, CATCH=500*HOP;
const MASK=32767, FADE=80, MARGIN=112;
function cosine(n){
  return Float32Array.from({length:n},(_,i)=>.5-.5*Math.cos(Math.PI*i/(n-1)));
}
const enter=cosine(FADE), overlap=cosine(HOP);

class EarshotRejoin extends AudioWorkletProcessor {
  constructor(options){
    super();
    if(sampleRate!==16000||options.processorOptions?.recording!==true)
      throw Error('Only 16 kHz recording playback supports replay.');
    this.left=new Float32Array(MASK+1);
    this.right=new Float32Array(MASK+1);
    this.head=0;
    this.first=-1;
    this.ready=this.closed=false;
    this.position=-1;
    this.lag=this.skip=this.leave=0;
    this.port.onmessage=({data})=>{
      if(this.closed)return;
      if(data==='close'){
        this.closed=true;
        this.ready=false;
        this.left.fill(0); this.right.fill(0);
        this.first=this.position=-1;
        this.head=this.leave=this.lag=this.skip=0;
      }else if(data==='again'&&this.ready&&this.position<0){
        this.position=this.leave=this.skip=0;
        this.lag=BACK;
        this.report('repeat');
      }else if(data==='now'&&this.position>=0&&!this.leave){
        this.leave=FADE;
      }
    };
  }

  report(state){
    this.port.postMessage({state,at:this.head,delay:this.lag});
  }

  // Shift the join toward a similar stretch of BOTH channels. Center the
  // search on cumulative progress so even sustained notes stay on schedule.
  step(hopsLeft){
    const lag=this.lag;
    if(!hopsLeft)return lag;
    const want=lag-hopsLeft*EXTRA;
    const low=Math.max(0,want-MARGIN), high=Math.min(lag,want+MARGIN);
    // When close to the current position use more of the preceding segment.
    // Even the largest candidate ends before the input head.
    const a=Math.min(this.head-lag,this.head-high-HOP);
    const l=this.left,r=this.right;
    let energy=0;
    for(let j=a;j<a+HOP;j+=5){
      const i=j&MASK;
      energy+=l[i]*l[i]+r[i]*r[i];
    }
    let best=-Infinity, shift=low;
    for(let d=low;d<=high;d++){
      let dot=0, scale=energy;
      for(let j=a;j<a+HOP;j+=5){
        const i=j&MASK, k=(j+d)&MASK;
        dot+=l[i]*l[k]+r[i]*r[k];
        scale+=l[k]*l[k]+r[k]*r[k];
      }
      const distance=(d-want)/MARGIN;
      const score=(2*dot+1e-12)/(scale+1e-12)-.10*distance*distance;
      if(score>best){best=score;shift=d}
    }
    return shift;
  }

  process(inputs,outputs){
    if(this.closed)return false;
    const input=inputs[0], x=input[0], y=input[1]||x;
    const l=this.left,r=this.right,[L,R]=outputs[0];
    for(let i=0;i<L.length;i++){
      const a=x&&Number.isFinite(x[i])?x[i]:0;
      const b=y&&Number.isFinite(y[i])?y[i]:0;
      const at=this.head&MASK;
      l[at]=a; r[at]=b;
      if(!this.ready){
        if(this.first<0&&Math.max(Math.abs(a),Math.abs(b))>1e-6)this.first=this.head;
        if(this.first>=0&&this.head+1-this.first>=BACK){
          this.ready=true;
          this.report('ready');
        }
      }
      let p=a,q=b;
      if(this.position>=0){
        const t=this.position, past=(this.head-this.lag)&MASK;
        if(t<BACK){
          if(t<FADE){
            p=a+(l[past]-a)*enter[t];
            q=b+(r[past]-b)*enter[t];
          }else{
            p=l[past];q=r[past];
          }
        }else{
          const k=(t-BACK)%HOP;
          if(!k){
            this.skip=this.step((CATCH-(t-BACK))/HOP-1);
            if((t-BACK)%(HOP*10)===0)this.report('catch');
          }
          const next=(past+this.skip)&MASK;
          p=l[past]+(l[next]-l[past])*overlap[k];
          q=r[past]+(r[next]-r[past])*overlap[k];
          if(k===HOP-1)this.lag-=this.skip;
        }
        let returned=false;
        if(this.leave){
          const f=enter[FADE-this.leave];
          p+=(a-p)*f;q+=(b-q)*f;
          returned=--this.leave===0;
        }
        if(++this.position===BACK+CATCH||returned){
          this.position=-1;
          this.leave=this.lag=this.skip=0;
          this.report('current');
        }
      }
      L[i]=p;
      R[i]=q;
      this.head++;
    }
    return true;
  }
}
registerProcessor('earshot-rejoin',EarshotRejoin);
