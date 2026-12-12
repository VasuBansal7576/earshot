/* Replay host transport stamps without inventing a speaker clock. The same
   number of output samples is shown for each simultaneous alternative. */
'use strict';
globalThis.EarshotPressure=(()=>{
  const frames=96,rate=16000;
  function place(input,ns,reserve) {
    if(!(input instanceof Float32Array)||ns.length*frames*2!==input.length)
      throw Error('Inconsistent packet count.');
    const pcm=new Float32Array(input.length),starts=new Int32Array(ns.length),gaps=[];
    let next=0,previous=0;
    for(let i=0;i<ns.length;i++){
      if(!Number.isSafeInteger(ns[i])||ns[i]<previous||ns[i]>60e9||(i===0&&ns[i]!==0))
        throw Error('Invalid packet time.');
      previous=ns[i];
      const available=reserve===null?0:Math.ceil(ns[i]/62500)-reserve*16;
      if(available>next){
        gaps.push([next,available,i]);
        next=available;
      }
      starts[i]=next;
      if(next<input.length/2){
        const count=Math.min(frames,input.length/2-next);
        pcm.set(input.subarray(i*2*frames,i*2*frames+count*2),next*2);
      }
      next+=frames;
    }
    return {pcm,starts,gaps,delay:next-input.length/2,
            largest:gaps.reduce((v,[a,b])=>Math.max(v,b-a),0)};
  }

  function blockAt(starts,t){
    let a=0,b=starts.length;
    while(a<b){
      const mid=(a+b)>>1;
      if(starts[mid]<=t)a=mid+1;
      else b=mid;
    }
    const i=a-1;
    return i>=0&&t<starts[i]+frames?i:~a;
  }

  async function recordings(){
    const root='listen/pressure/',response=await fetch(root+'index.json');
    if(!response.ok)throw Error('Missing trial data.');
    const info=await response.json();
    if(!crypto.subtle)throw Error('Use HTTPS or localhost to check the audio.');
    if(info.rate!==rate||info.frames_per_block!==frames||
       info.runs.map(r=>r.name).join()!=='quiet,contended,high,inverted')throw Error('Incomplete trials.');
    const audio=await Promise.all(info.runs.map(async r=>{
      const f=await fetch(root+r.name+'.pcm');
      if(!f.ok)throw Error('Missing recording.');
      const bytes=await f.arrayBuffer();
      const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
      if(Array.from(digest,h=>h.toString(16).padStart(2,'0')).join('')!==r.output_hash)
        throw Error('The recording differs from the guest output.');
      const pcm=new Float32Array(bytes);
      if(pcm.length!==1400*192||!pcm.every(Number.isFinite)||pcm.some(n=>Math.abs(n)>.501188))
        throw Error('Invalid sample data.');
      return pcm;
    }));
    return {info,audio};
  }
  return {rate,place,blockAt,recordings};
})();
