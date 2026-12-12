/* Listen to the same short phrase twice. A single WSOLA edit plan stretches
 * both stereo recordings together, keeping edits aligned between versions.
 * This is a playback effect only. It never changes a WAV or reaches QNX. */
'use strict';
(() => {
  const rate=16000,hop=320,radius=144,edge=80,pause=4000;
  const speeds=[1,.8,.65];

  // Compare both stereo pairs with equal weight per nonquiet pair. Very quiet
  // and muted sections add no preference. Favour the nominal clock on ties.
  function score(pairs,a,b,step) {
    let total=0;
    for(const x of pairs) {
      let xy=0,energy=0;
      for(let k=0;k<2*hop;k+=2*step) {
        const l=x[2*a+k],r=x[2*a+k+1],v=x[2*b+k],w=x[2*b+k+1];
        xy+=l*v+r*w;
        energy+=l*l+r*r+v*v+w*w;
      }
      if(energy>1e-9)total+=2*xy/energy;
    }
    return total;
  }
  function best(pairs,expected,center,count) {
    const lo=Math.max(0,center-radius),hi=Math.min(count-2*hop,center+radius);
    if(hi<=lo)return hi;
    function candidate(start,end,stride,decimation) {
      let choice=start,peak=-Infinity;
      for(let j=start;j<=end;j+=stride) {
        const s=score(pairs,expected,j,decimation)-.06*((j-center)/radius)**2;
        if(s>peak){peak=s;choice=j}
      }
      return choice;
    }
    const j=candidate(lo,hi,3,3);
    return candidate(Math.max(lo,j-3),Math.min(hi,j+3),1,1);
  }
  function stretch(pairs,speed) {
    const count=pairs[0].length/2;
    if(speed===1)return pairs.map(x=>x.slice());
    const length=Math.round(count/speed);
    const out=pairs.map(()=>new Float32Array(length*2));
    // Anchor both cut points. Distribute fractional hops across the phrase
    // so even a consonant at its end survives the last overlap.
    const steps=Math.ceil((length-2*hop)/hop);
    let last=0,previous=0;
    for(let step=0;step<=steps;step++) {
      const to=Math.round((length-2*hop)*step/steps);
      const center=Math.round((count-2*hop)*step/steps);
      const advance=to-previous,overlap=2*hop-advance;
      const from=step===0||step===steps?center:best(pairs,last+advance,center,count);
      for(let i=0;i<2*hop;i++){
        const wet=to && i<overlap ? .5-.5*Math.cos(Math.PI*i/overlap) : 1;
        for(let k=0;k<2;k++){
          const dst=out[k],src=pairs[k],a=(to+i)*2,b=(from+i)*2;
          dst[a]=dst[a]*(1-wet)+src[b]*wet;
          dst[a+1]=dst[a+1]*(1-wet)+src[b+1]*wet;
        }
      }
      last=from;previous=to;
    }
    return out;
  }
  function render(pairs,start,count,speed,again=false) {
    if(!speeds.includes(speed)||pairs.length!==2||
       !Number.isInteger(count)||count<2*hop||count>4*rate||
       !Number.isInteger(start)||start<0||pairs[0].length!==pairs[1].length||
       pairs.some(x=>x.length%2||x.length<2*(start+count)))
      throw Error('Select a short phrase in two stereo tracks.');
    const clips=pairs.map(x=>x.subarray(start*2,2*(start+count)));
    if(clips.some(x=>!x.every(Number.isFinite)))throw Error('Invalid audio sample.');
    const parts=stretch(clips,speed);
    const frames=parts[0].length/2;
    const data=new Float32Array(2*(2*frames+pause));
    // Fade the cuts for 5 ms. Do not amplify quiet or muted signals.
    for(let i=0;i<frames;i++){
      const gain=Math.min(1,i/edge,(frames-1-i)/edge);
      for(let ch=0;ch<2;ch++){
        const j=2*i+ch;
        data[j]=parts[again?1:0][j]*gain;
        data[2*(frames+pause)+j]=parts[1][j]*gain;
      }
    }
    parts.forEach(p=>p.fill(0));
    return {data,first:frames/rate,next:(frames+pause)/rate};
  }
  const api={render,rate};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else window.EarshotSlow=api;
})();
