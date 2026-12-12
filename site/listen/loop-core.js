'use strict';

// The same 18 ms linear chirp as bridge/loop_delay.py. Normalize on each
// window, then reject inaudibly small matches relative to the strongest peak.
const LoopExperiment=(()=>{
  const rate=16000, length=288, step=2*rate;
  const median=values=>{
    const a=values.slice().sort((x,y)=>x-y);
    return (a[Math.floor((a.length-1)/2)]+a[Math.floor(a.length/2)])/2;
  };
  function sweep(){
    const duration=(length-1)/rate;
    return Float32Array.from({length},(_,i)=>{
      const t=i/rate,edge=Math.min(t,duration-t)/duration;
      const taper=edge>=.2?1:.5-.5*Math.cos(Math.PI*edge/.2);
      return .045*taper*Math.cos(2*Math.PI*(550*t+3350*t*t/(2*duration)));
    });
  }
  const reference=sweep();
  const refPower=reference.reduce((s,v)=>s+v*v,0);
  function stimulus(coded=true){
    const a=new Float32Array(12*rate);
    for(let i=0;i<6;i++){
      a.set(reference,rate+i*step);
      if(coded)a.set(pilot(),rate+i*step-2048);
    }
    return a;
  }
  const pilot=()=>reference.slice().reverse();
  function demo(ms){
    const input=stimulus(),up=stimulus(false),lag=Math.round(ms*rate/1000);
    const audio=new Float32Array(input.length);
    // Deterministic low-level noise. These examples never open a speaker or mic.
    let word=41;
    for(let i=0;i<audio.length;i++){
      word=Math.imul(1664525,word)+1013904223|0;
      audio[i]=input[i]+(lag&&i>=lag ? .33*up[i-lag] : 0)+.00055*word/2147483648;
    }
    return audio;
  }
  function find(samples){
    if(!(samples instanceof Float32Array)||samples.length<7*rate||samples.length>32*rate)
      throw Error('Choose a 7–32 second recording with all six markers.');
    let clipped=0;
    for(const x of samples){
      if(!Number.isFinite(x))throw Error('The recording contains invalid samples.');
      if(Math.abs(x)>.995)clipped++;
    }
    if(clipped>=12)throw Error('The recording may have clipped. Lower the volume and repeat.');
    const count=samples.length-length+1;
    let energy=0;
    for(let j=0;j<length;j++)energy+=samples[j]*samples[j];
    let strongest=0;
    const points=[];
    for(let i=0;i<count;i++){
      if(i){
        const first=samples[i-1],next=samples[i+length-1];
        energy+=next*next-first*first;
      }
      if(energy<1e-7)continue;
      let dot=0;
      for(let j=0;j<length;j++)dot+=samples[i+j]*reference[j];
      const match=Math.abs(dot)/Math.sqrt(energy*refPower);
      if(match<.30)continue;
      strongest=Math.max(strongest,Math.abs(dot));
      points.push({i,match,level:Math.abs(dot)});
    }
    const peaks=[];
    for(const hit of points.sort((a,b)=>b.match-a.match)){
      if(hit.level<.04*strongest)continue;
      if(!peaks.some(p=>Math.abs(p.i-hit.i)<.018*rate))peaks.push(hit);
      if(peaks.length>90)throw Error('Too many matching sounds. Try a quieter room.');
    }
    return peaks.sort((a,b)=>a.i-b.i);
  }
  function analyze(samples,control=false){
    const peaks=find(samples);
    const groups=[];
    for(const hit of peaks){
      const prev=groups.at(-1);
      if(!prev||hit.i-prev[0].i>.65*rate)groups.push([hit]);
      else prev.push(hit);
    }
    // Require four distinct marker times in one six-beat sequence. A sound
    // with an unrelated rhythm must not be reported as a steady transport.
    let chain=[];
    for(let start=0;start<groups.length;start++){
      const seq=[];
      for(const group of groups.slice(start)){
        const delta=group[0].i-groups[start][0].i;
        const beat=Math.round(delta/step);
        if(beat>=6)break;
        if(Math.abs(delta-beat*step)<=rate*.05)seq.push({beat,group});
      }
      if(seq.length>chain.length)chain=seq;
    }
    if(chain.length<4)throw Error('Fewer than four matching markers. Check the recording or phone echo cancellation.');
    if(chain.length!==groups.length)
      throw Error('Unexpected sounds between markers. Record one complete sequence.');
    const echoes=chain.filter(({group})=>group.length>1);
    if(control&&echoes.length)
      throw Error('A second sound is already present. Mute the Mac and move the phone away from reflective surfaces.');
    if(!control&&chain.some(({group})=>group.length>2))
      throw Error('Found multiple returns. Stop playback and check for feedback or other echoes.');
    const pairs=echoes.map(({group})=>(group[1].i-group[0].i)/16);
    if(!control&&pairs.length<4)throw Error('Need four clear pairs. Check the output route and phone echo cancellation.');
    if(pairs.some(ms=>ms<25||ms>600))
      throw Error('A return fell outside the 25–600 ms measurement range.');
    const ms=control?null:median(pairs);
    if(!control&&Math.max(...pairs)-Math.min(...pairs)>30)
      throw Error('The returns differ by more than 30 ms. Let playback settle and try again.');
    return {kind:control?'control':'return',markers:chain.length,pairs:pairs.length,
      median_ms:ms,delay_ms:pairs,spread_ms:control?null:Math.max(...pairs)-Math.min(...pairs)};
  }
  return {analyze,stimulus,demo,pilot,rate};
})();
if(typeof module!=='undefined')module.exports=LoopExperiment;
if(typeof WorkerGlobalScope!=='undefined' && self instanceof WorkerGlobalScope){
  self.onmessage=event=>{
    try{self.postMessage({result:LoopExperiment.analyze(event.data.samples,event.data.control)})}
    catch(error){self.postMessage({error:error.message})}
  };
}
